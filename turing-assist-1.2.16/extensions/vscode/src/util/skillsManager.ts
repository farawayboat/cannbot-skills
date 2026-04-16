import { execFile } from "child_process";
import * as fs from "fs";
import * as https from "https";
import * as path from "path";
import { promisify } from "util";
import * as vscode from "vscode";

const mkdir = promisify(fs.mkdir);
const writeFile = promisify(fs.writeFile);
const readFile = promisify(fs.readFile);
const unlink = promisify(fs.unlink);
const stat = promisify(fs.stat);
const readdir = promisify(fs.readdir);
const execFileAsync = promisify(execFile);

// NOTE: TeamInfo is defined locally because cross-module imports from claude-code-gui
// are not feasible in the current build setup. This definition MUST match the one in
// claude-code-gui/src/shared/types/session.ts to maintain type consistency.
/**
 * Team information extracted from AGENTS.md frontmatter
 * This definition mirrors the TeamInfo interface in claude-code-gui/src/shared/types/session.ts
 */
export interface TeamInfo {
  /** Team directory name (e.g., "ops-direct-invoke") */
  name: string;
  /** Team display name (from AGENTS.md frontmatter) */
  displayName: string;
  /** Team description (from AGENTS.md frontmatter) */
  description: string;
}

const SKILLS_DOWNLOAD_URL = "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/skills/cannbot/skills.zip";
const SKILLS_VERSION_KEY = "cannbot:skills-version";
const CURRENT_SKILLS_VERSION = "1.0.0";

const SKILLS_REPO_URL = "https://gitcode.com/cann/skills.git";
const SKILLS_WORKSPACE_DIR = ".cannbot-skills";

export class SkillsManager {
  private static instance: SkillsManager;
  private context: vscode.ExtensionContext;
  private isDownloading: boolean = false;

  private constructor(context: vscode.ExtensionContext) {
    this.context = context;
  }

  public static getInstance(context: vscode.ExtensionContext): SkillsManager {
    if (!SkillsManager.instance) {
      SkillsManager.instance = new SkillsManager(context);
    }
    return SkillsManager.instance;
  }

  public async downloadAndExtractSkills(): Promise<void> {
    if (this.isDownloading) {
      console.log("[SkillsManager] Skills download already in progress");
      return;
    }

    this.isDownloading = true;

    try {
      const os = await import("os");
      const cannbotDir = path.join(os.homedir(), ".cannbot");
      const zipFilePath = path.join(cannbotDir, "skills.zip");

      console.log(`[SkillsManager] CANNBot directory: ${cannbotDir}`);

      const installedVersion = this.context.globalState.get<string>(SKILLS_VERSION_KEY, "0.0.0");
      console.log(`[SkillsManager] Installed version: ${installedVersion}, Current version: ${CURRENT_SKILLS_VERSION}`);

      console.log("[SkillsManager] Starting skills download...");

      await this.downloadFile(SKILLS_DOWNLOAD_URL, zipFilePath);
      await this.extractZip(zipFilePath, cannbotDir);
      await this.context.globalState.update(SKILLS_VERSION_KEY, CURRENT_SKILLS_VERSION);
      console.log("[SkillsManager] Skills downloaded and extracted successfully");

    } catch (error) {
      console.error("[SkillsManager] Failed to download skills:", error);
    } finally {
      this.isDownloading = false;
    }
  }

  private async downloadFile(url: string, outputPath: string, onProgress?: (percent: number) => void): Promise<void> {
    const outputDir = path.dirname(outputPath);
    await mkdir(outputDir, { recursive: true });

    return new Promise((resolve, reject) => {
      const file = fs.createWriteStream(outputPath);
      let downloadedBytes = 0;
      let totalBytes = 0;

      https.get(url, (response) => {
        if (response.statusCode !== 200) {
          reject(new Error(`HTTP ${response.statusCode}: ${response.statusMessage}`));
          return;
        }

        totalBytes = parseInt(response.headers["content-length"] || "0", 10);

        response.pipe(file);

        response.on("data", (chunk) => {
          downloadedBytes += chunk.length;
          if (onProgress && totalBytes > 0) {
            const percent = Math.round((downloadedBytes / totalBytes) * 80);
            onProgress(percent);
          }
        });

        file.on("finish", () => {
          file.close();
          resolve();
        });

        file.on("error", (err) => {
          fs.unlink(outputPath, () => {});
          reject(err);
        });
      }).on("error", (err) => {
        fs.unlink(outputPath, () => {});
        reject(err);
      });
    });
  }

  private async extractZip(zipPath: string, extractTo: string): Promise<void> {
    await mkdir(extractTo, { recursive: true });

    try {
      if (process.platform === "win32") {
        // Use execFile with powershell to avoid shell injection
        await execFileAsync("powershell", [
          "-Command",
          `Expand-Archive -Path '${zipPath}' -DestinationPath '${extractTo}' -Force`
        ]);
      } else if (process.platform === "darwin") {
        // Use execFile for security
        await execFileAsync("unzip", ["-o", zipPath, "-d", extractTo]);
      } else {
        await execFileAsync("unzip", ["-o", zipPath, "-d", extractTo]);
      }
      console.log(`[SkillsManager] Extracted ${zipPath} to ${extractTo}`);
    } catch (error) {
      console.error(`[SkillsManager] Failed to extract ${zipPath}:`, error);
      throw error;
    }
  }

  public async clearSkillsCache(): Promise<void> {
    await this.context.globalState.update(SKILLS_VERSION_KEY, undefined);
    console.log("[SkillsManager] Skills cache cleared");
  }

  /**
   * Clone or pull the skills repository to the workspace.
   * Uses execFile to avoid shell injection vulnerabilities.
   * @param workspaceDir - The workspace directory path
   * @returns The absolute path to the cloned skills directory
   * @throws Error if git is not available or clone/pull fails
   */
  public async cloneSkillsRepo(workspaceDir: string): Promise<string> {
    const targetDir = path.join(workspaceDir, SKILLS_WORKSPACE_DIR);

    try {
      // Check if git is available (using execFile for security)
      await execFileAsync("git", ["--version"]);

      // Check if directory already exists
      try {
        await stat(targetDir);
        // Directory exists, do git pull
        console.log(`[SkillsManager] Skills repo exists at ${targetDir}, pulling latest...`);
        await execFileAsync("git", ["pull"], { cwd: targetDir });
        console.log(`[SkillsManager] Git pull completed`);
      } catch (statError) {
        // Directory doesn't exist, do git clone
        console.log(`[SkillsManager] Cloning skills repo to ${targetDir}...`);
        await execFileAsync("git", ["clone", SKILLS_REPO_URL, targetDir]);
        console.log(`[SkillsManager] Git clone completed`);
      }

      return targetDir;
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : String(error);
      if (errorMessage.includes("git: not found") || errorMessage.includes("ENOENT")) {
        throw new Error("Git is not available. Please install git to use team features.");
      }
      throw new Error(`Failed to clone/pull skills repo: ${errorMessage}`);
    }
  }

  /**
   * Scan available teams from the skills repository.
   * @param workspaceDir - The workspace directory path
   * @returns Array of TeamInfo objects
   */
  public async getAvailableTeams(workspaceDir: string): Promise<TeamInfo[]> {
    console.log(`[SkillsManager] getAvailableTeams called, workspaceDir: ${workspaceDir}`);
    // Ensure the skills repo is cloned first
    console.log(`[SkillsManager] calling cloneSkillsRepo...`);
    await this.cloneSkillsRepo(workspaceDir);
    console.log(`[SkillsManager] cloneSkillsRepo done`);

    const teams: TeamInfo[] = [];
    const teamsDir = path.join(workspaceDir, SKILLS_WORKSPACE_DIR, "ops", "teams");
    console.log(`[SkillsManager] scanning teamsDir: ${teamsDir}`);

    try {
      // Ensure the teams directory exists
      await stat(teamsDir);
    } catch (error) {
      console.log(`[SkillsManager] Teams directory not found at ${teamsDir}`);
      return teams;
    }

    try {
      const entries = await readdir(teamsDir, { withFileTypes: true });
      console.log(`[SkillsManager] found ${entries.length} entries in teams dir`);

      for (const entry of entries) {
        if (!entry.isDirectory()) {
          continue;
        }

        const teamDir = path.join(teamsDir, entry.name);
        const initScriptPath = path.join(teamDir, "init.sh");
        const agentsMdPath = path.join(teamDir, "AGENTS.md");

        // Check if init.sh exists
        try {
          await stat(initScriptPath);
        } catch (error) {
          // No init.sh, skip this team
          continue;
        }

        // Default values
        let displayName = entry.name;
        let description = "";

        // Try to read AGENTS.md frontmatter
        try {
          const agentsMdContent = await readFile(agentsMdPath, "utf-8");
          const frontmatter = this.parseFrontmatter(agentsMdContent);

          if (frontmatter.name) {
            displayName = frontmatter.name;
          } else if (frontmatter.title) {
            displayName = frontmatter.title;
          }

          if (frontmatter.description) {
            description = frontmatter.description;
          }
        } catch (error) {
          // AGENTS.md not found or error reading, use defaults
          console.log(`[SkillsManager] No AGENTS.md found for team ${entry.name}, using directory name`);
        }

        teams.push({
          name: entry.name,
          displayName,
          description,
        });
      }
    } catch (error) {
      console.error(`[SkillsManager] Error scanning teams directory:`, error);
    }

    console.log(`[SkillsManager] returning ${teams.length} teams:`, JSON.stringify(teams));
    return teams;
  }

  /**
   * Get the absolute path to a specific team directory.
   * Validates teamName to prevent path traversal attacks.
   * @param workspaceDir - The workspace directory path
   * @param teamName - The team name (directory name)
   * @returns The absolute path to the team directory
   * @throws Error if teamName contains invalid characters
   */
  public getTeamDir(workspaceDir: string, teamName: string): string {
    // Validate teamName to prevent path traversal attacks
    // Only allow alphanumeric characters, hyphens, and underscores
    const teamNamePattern = /^[a-zA-Z0-9_-]+$/;
    if (!teamNamePattern.test(teamName)) {
      throw new Error(`Invalid team name: "${teamName}". Team names must contain only letters, numbers, hyphens, and underscores.`);
    }

    return path.join(workspaceDir, SKILLS_WORKSPACE_DIR, "ops", "teams", teamName);
  }

  /**
   * Parse YAML frontmatter from a markdown file.
   * @param content - The file content
   * @returns Parsed frontmatter as an object
   */
  private parseFrontmatter(content: string): Record<string, any> {
    const frontmatterRegex = /^---\s*\n([\s\S]*?)\n---/;
    const match = content.match(frontmatterRegex);

    if (!match) {
      return {};
    }

    const yamlContent = match[1];
    const result: Record<string, any> = {};

    // Simple YAML parser for key: value pairs
    // This handles basic YAML format like:
    // key: value
    // key: "quoted value"
    // array:
    //   - item1
    //   - item2
    const lines = yamlContent.split("\n");
    let currentArray: string[] | null = null;
    let currentArrayKey: string | null = null;

    for (const line of lines) {
      const trimmedLine = line.trim();

      // Skip empty lines and comments
      if (!trimmedLine || trimmedLine.startsWith("#")) {
        continue;
      }

      // Array item
      if (trimmedLine.startsWith("- ")) {
        if (currentArray) {
          currentArray.push(trimmedLine.substring(2).trim());
        }
        continue;
      }

      // Key: value pair
      const colonIndex = trimmedLine.indexOf(":");
      if (colonIndex > 0) {
        const key = trimmedLine.substring(0, colonIndex).trim();
        let value = trimmedLine.substring(colonIndex + 1).trim();

        // Remove quotes if present
        if ((value.startsWith('"') && value.endsWith('"')) ||
            (value.startsWith("'") && value.endsWith("'"))) {
          value = value.substring(1, value.length - 1);
        }

        // Check if next line starts an array
        if (value === "") {
          currentArray = [];
          currentArrayKey = key;
          result[key] = currentArray;
        } else {
          currentArray = null;
          currentArrayKey = null;
          result[key] = value;
        }
      }
    }

    return result;
  }
}

export function getSkillsManager(context: vscode.ExtensionContext): SkillsManager {
  return SkillsManager.getInstance(context);
}