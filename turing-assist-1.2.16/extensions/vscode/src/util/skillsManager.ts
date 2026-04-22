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

const SKILLS_REPO_URL = "https://gitcode.com/w1694521740/skills_3193";
const SKILLS_WORKSPACE_DIR = ".cannbot-skills";

const META_BASE_URL = "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/skills/cannbot/metadata";
const META_LOCAL_DIR = path.join(require("os").homedir(), ".cannbot", "metadata");
const META_FILE_LIST = [
  "marketplace.json",
  "ops/teams/ops-direct-invoke/plugin.json",
  "ops/teams/ops-code-reviewer/plugin.json",
  "model/teams/infer-model-optimize-team/plugin.json",
  "ops/skills/ops-profiling/FORM.json",
  "ops/skills/ascendc-code-review/FORM.json",
  "ops/skills/ascendc-env-check/FORM.json",
  "ops/skills/ascendc-precision-debug/FORM.json",
  "ops/skills/ascendc-tiling-design/FORM.json",
  "ops/skills/ascendc-docs-search/FORM.json",
  "ops/skills/ops-simulator/FORM.json",
  "ops/skills/ascendc-docs-gen/FORM.json",
  "ops/skills/ascendc-npu-arch/FORM.json",
  "ops/skills/ascendc-api-best-practices/FORM.json",
  "ops/skills/ascendc-st-design/FORM.json",
  "ops/skills/ascendc-ut-develop/FORM.json",
  "ops/skills/ascendc-task-focus/FORM.json",
  "ops/skills/ascendc-whitebox-design/FORM.json",
  "ops/skills/ascendc-runtime-debug/FORM.json",
  "model/skills/model-infer-kvcache/FORM.json",
  "model/skills/model-infer-fusion/FORM.json",
  "model/skills/model-infer-graph-mode/FORM.json",
  "model/skills/model-infer-parallel-analysis/FORM.json",
  "model/skills/model-infer-parallel-impl/FORM.json",
  "model/skills/model-infer-precision-debug/FORM.json",
  "model/skills/model-infer-runtime-debug/FORM.json",
  "model/skills/model-infer-multi-stream/FORM.json",
  "model/skills/model-infer-prefetch/FORM.json",
  "model/skills/model-infer-superkernel/FORM.json",
  "model/skills/model-infer-migrator/FORM.json",
];

export class SkillsManager {
  private static instance: SkillsManager;
  private context: vscode.ExtensionContext;
  private isDownloading: boolean = false;

  /** 缓存 cloneSkillsRepo 返回的 skillsDir，避免重复 git pull */
  private _skillsDirCache = new Map<string, string>();
  /** 缓存 getTeamDir 结果，避免重复解析 marketplace.json */
  private _teamDirCache = new Map<string, string>();
  /** 记录已预执行 init.sh 的 team，避免重复执行 */
  private _initShDone = new Set<string>();
  /** 预执行是否正在进行 */
  private _prefetching = false;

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

  public async downloadMetadata(): Promise<void> {
    console.log(`[SkillsManager] downloadMetadata: ${META_FILE_LIST.length} files from OBS`);
    for (const rel of META_FILE_LIST) {
      const url = `${META_BASE_URL}/${rel}`;
      const dest = path.join(META_LOCAL_DIR, rel);
      try {
        await mkdir(path.dirname(dest), { recursive: true });
        await this.downloadFile(url, dest);
      } catch (err) {
        console.warn(`[SkillsManager] downloadMetadata: failed ${rel}:`, (err as Error).message);
      }
    }
    console.log("[SkillsManager] downloadMetadata: done");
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
    // 如果缓存命中且目录存在，跳过 clone/pull
    const cached = this._skillsDirCache.get(workspaceDir);
    if (cached && await stat(cached).then(() => true).catch(() => false)) {
      console.log(`[SkillsManager] 使用缓存 skillsDir: ${cached}`);
      return cached;
    }

    const targetDir = path.join(workspaceDir, SKILLS_WORKSPACE_DIR);

    try {
      // Check if git is available (using execFile for security)
      await execFileAsync("git", ["--version"]);

      // Check if directory already exists
      try {
        await stat(targetDir);
        // Directory exists — ensure remote matches current URL before pulling
        // (guards against stale clones pointing at the old repo URL)
        await execFileAsync("git", ["remote", "set-url", "origin", SKILLS_REPO_URL], { cwd: targetDir });
        console.log(`[SkillsManager] Skills repo exists at ${targetDir}, pulling latest...`);
        await execFileAsync("git", ["pull"], { cwd: targetDir });
        console.log(`[SkillsManager] Git pull completed`);
      } catch (statError) {
        // Directory doesn't exist, do git clone
        console.log(`[SkillsManager] Cloning skills repo to ${targetDir}...`);
        await execFileAsync("git", ["clone", SKILLS_REPO_URL, targetDir]);
        console.log(`[SkillsManager] Git clone completed`);
      }

      this._skillsDirCache.set(workspaceDir, targetDir);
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
    await this.cloneSkillsRepo(workspaceDir);
    console.log(`[SkillsManager] cloneSkillsRepo done`);

    const skillsRoot = path.join(workspaceDir, SKILLS_WORKSPACE_DIR);

    // Merge plugins from three sources:
    // 1. OBS-pulled metadata (highest priority — latest, independently updatable)
    // 2. Bundled plan/skills marketplace (plugin-owned, authoritative fallback)
    // 3. Cloned skills repo marketplace (third-party, read-only content source)
    type PluginEntry = { name: string; source: string; description?: string };
    const pluginMap = new Map<string, PluginEntry>();

    // OBS-pulled marketplace (highest priority — independently updatable)
    const obsMpPath = path.join(META_LOCAL_DIR, "marketplace.json");
    try {
      const raw = await readFile(obsMpPath, "utf-8");
      const index = JSON.parse(raw) as { plugins?: PluginEntry[] };
      for (const p of index.plugins ?? []) {
        if (p.name && p.source) pluginMap.set(p.name, p);
      }
    } catch { /* OBS metadata not yet downloaded — continue */ }

    // Cloned marketplace (lower priority — read-only, can't add new teams to it)
    const clonedMpPath = path.join(skillsRoot, ".claude-plugin", "marketplace.json");
    try {
      const raw = await readFile(clonedMpPath, "utf-8");
      const index = JSON.parse(raw) as { plugins?: PluginEntry[] };
      for (const p of index.plugins ?? []) {
        if (p.name && p.source) pluginMap.set(p.name, p);
      }
    } catch { /* cloned marketplace missing or malformed — continue */ }

    // Bundled marketplace (higher priority — plugin team maintains this)
    const bundledMpPath = path.join(this.context.extensionPath, "plan", "skills", ".claude-plugin", "marketplace.json");
    try {
      const raw = await readFile(bundledMpPath, "utf-8");
      const index = JSON.parse(raw) as { plugins?: PluginEntry[] };
      for (const p of index.plugins ?? []) {
        if (p.name && p.source) pluginMap.set(p.name, p); // overrides cloned entry
      }
    } catch { /* bundled marketplace missing — continue */ }

    if (pluginMap.size > 0) {
      const teams: TeamInfo[] = [];
      for (const plugin of pluginMap.values()) {
        const teamDir = path.resolve(skillsRoot, plugin.source);
        // Path traversal guard
        if (!teamDir.startsWith(skillsRoot + path.sep) && teamDir !== skillsRoot) continue;
        // Team must have init.sh (= activatable) in cloned repo
        const hasInitSh = await stat(path.join(teamDir, "init.sh")).then(() => true).catch(() => false);
        if (!hasInitSh) continue;
        teams.push(await this._readTeamMeta(teamDir, plugin.name, plugin.description));
      }
      if (teams.length > 0) {
        console.log(`[SkillsManager] marketplace-driven: ${teams.length} teams`, JSON.stringify(teams));
        // 后台预执行 init.sh（不阻塞返回）
        this._prefetchTeamInitScripts(teams, workspaceDir, skillsRoot).catch(err =>
          console.warn("[SkillsManager] 预执行 init.sh 失败（忽略）:", err)
        );
        return teams;
      }
    }

    // Fallback: scan ops/teams/ for repos that predate marketplace.json
    const legacyTeams = await this._scanLegacyOpsTeams(workspaceDir);
    if (legacyTeams.length > 0) {
      const skillsRoot = path.join(workspaceDir, SKILLS_WORKSPACE_DIR);
      this._prefetchTeamInitScripts(legacyTeams, workspaceDir, skillsRoot).catch(err =>
        console.warn("[SkillsManager] 预执行 init.sh 失败（忽略）:", err)
      );
    }
    return legacyTeams;
  }

  /**
   * Read display metadata for a team from its AGENTS.md frontmatter.
   * Tries teamDir/AGENTS.md first, then teamDir/.opencode/AGENTS.md.
   */
  private async _readTeamMeta(teamDir: string, name: string, fallbackDescription?: string): Promise<TeamInfo> {
    let displayName = name;
    let description = fallbackDescription ?? "";
    const candidates = [
      path.join(teamDir, "AGENTS.md"),
      path.join(teamDir, ".opencode", "AGENTS.md"),
    ];
    for (const p of candidates) {
      try {
        const content = await readFile(p, "utf-8");
        const fm = this.parseFrontmatter(content);
        if (fm.name) displayName = fm.name;
        else if (fm.title) displayName = fm.title;
        if (fm.description) description = fm.description;
        break;
      } catch { /* try next candidate */ }
    }
    return { name, displayName, description };
  }

  /**
   * Legacy team discovery: scan ops/teams/ for repos without marketplace.json.
   */
  private async _scanLegacyOpsTeams(workspaceDir: string): Promise<TeamInfo[]> {
    const teams: TeamInfo[] = [];
    const teamsDir = path.join(workspaceDir, SKILLS_WORKSPACE_DIR, "ops", "teams");
    console.log(`[SkillsManager] legacy scan: ${teamsDir}`);
    try {
      const entries = await readdir(teamsDir, { withFileTypes: true });
      for (const entry of entries) {
        if (!entry.isDirectory()) continue;
        const teamDir = path.join(teamsDir, entry.name);
        const hasInitSh = await stat(path.join(teamDir, "init.sh")).then(() => true).catch(() => false);
        if (!hasInitSh) continue;
        teams.push(await this._readTeamMeta(teamDir, entry.name));
      }
    } catch (e) {
      console.error(`[SkillsManager] legacy scan failed:`, e);
    }
    console.log(`[SkillsManager] legacy scan: ${teams.length} teams`, JSON.stringify(teams));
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
  public async getTeamDir(workspaceDir: string, teamName: string): Promise<string> {
    if (!/^[a-zA-Z0-9_-]+$/.test(teamName)) {
      throw new Error(`Invalid team name: "${teamName}". Team names must contain only letters, numbers, hyphens, and underscores.`);
    }

    const skillsRoot = path.join(workspaceDir, SKILLS_WORKSPACE_DIR);

    // Look up source path from marketplace: OBS first (latest), bundled, then cloned
    const marketplacePaths = [
      path.join(META_LOCAL_DIR, "marketplace.json"),
      path.join(this.context.extensionPath, "plan", "skills", ".claude-plugin", "marketplace.json"),
      path.join(skillsRoot, ".claude-plugin", "marketplace.json"),
    ];

    for (const mpPath of marketplacePaths) {
      try {
        const raw = await readFile(mpPath, "utf-8");
        const index = JSON.parse(raw) as { plugins?: Array<{ name: string; source: string }> };
        const plugin = (index.plugins ?? []).find((p) => p.name === teamName);
        if (plugin?.source) {
          const resolved = path.resolve(skillsRoot, plugin.source);
          // 路径遍历防护：确保解析后路径仍在 skillsRoot 内
          if (!resolved.startsWith(skillsRoot + path.sep) && resolved !== skillsRoot) {
            throw new Error(`Invalid source path in marketplace.json for team "${teamName}"`);
          }
          return resolved;
        }
      } catch (e: any) {
        if (e.message?.startsWith("Invalid source path")) throw e;
        // try next marketplace source
      }
    }

    throw new Error(
      `Team "${teamName}" not found. ` +
      `Add it to the bundled "plan/skills/.claude-plugin/marketplace.json" or ` +
      `"${SKILLS_WORKSPACE_DIR}/.claude-plugin/marketplace.json".`
    );
  }

  /**
   * 后台预执行所有 team 的 init.sh，创建 teamDir/.opencode/ 目录结构。
   * init.sh 在各自 teamDir 内运行，互不冲突。
   * 同时缓存 teamDir 路径供 enterTeamMode 使用。
   */
  private async _prefetchTeamInitScripts(teams: TeamInfo[], workspaceDir: string, skillsRoot: string): Promise<void> {
    if (this._prefetching || teams.length === 0) return;
    this._prefetching = true;
    try {
      // 缓存 skillsRoot（即 cloneSkillsRepo 的返回值）
      this._skillsDirCache.set(workspaceDir, skillsRoot);

      const batchSize = 3;
      for (let i = 0; i < teams.length; i += batchSize) {
        const batch = teams.slice(i, i + batchSize);
        await Promise.allSettled(batch.map(async team => {
          const cacheKey = `${workspaceDir}:${team.name}`;
          try {
            const teamDir = await this.getTeamDir(workspaceDir, team.name);
            this._teamDirCache.set(cacheKey, teamDir);

            const initShPath = path.join(teamDir, "init.sh");
            const openCodeDir = path.join(teamDir, ".opencode");
            // 跳过已预执行的 team
            if (this._initShDone.has(cacheKey)) return;
            // 跳过 .opencode/ 已存在的 team（init.sh 已执行过）
            if (await stat(openCodeDir).then(() => true).catch(() => false)) {
              this._initShDone.add(cacheKey);
              return;
            }
            if (await stat(initShPath).then(() => true).catch(() => false)) {
              await execFileAsync("bash", [initShPath, "project", "opencode"], {
                cwd: teamDir,
                timeout: 30000,
              });
              this._initShDone.add(cacheKey);
              console.log(`[SkillsManager] 预执行 init.sh 完成: ${team.name}`);
            }
          } catch (err) {
            console.warn(`[SkillsManager] 预执行 init.sh 失败 (${team.name}):`, (err as Error).message);
          }
        }));
      }
      console.log(`[SkillsManager] 预执行完成，已处理 ${this._initShDone.size}/${teams.length} 个 team`);
    } finally {
      this._prefetching = false;
    }
  }

  /**
   * 从缓存获取 skillsDir。如果缓存命中，enterTeamMode 可跳过 cloneSkillsRepo。
   */
  public getSkillsDirCached(workspaceDir: string): string | undefined {
    return this._skillsDirCache.get(workspaceDir);
  }

  /**
   * 从缓存获取 teamDir。如果缓存命中，enterTeamMode 可跳过 getTeamDir。
   */
  public getTeamDirCached(workspaceDir: string, teamName: string): string | undefined {
    return this._teamDirCache.get(`${workspaceDir}:${teamName}`);
  }

  /**
   * 检查某个 team 的 init.sh 是否已预执行（teamDir/.opencode/ 存在）。
   */
  public isInitShDone(workspaceDir: string, teamName: string): boolean {
    return this._initShDone.has(`${workspaceDir}:${teamName}`);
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