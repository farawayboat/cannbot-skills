import { exec } from "child_process";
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
const execAsync = promisify(exec);

const SKILLS_DOWNLOAD_URL = "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/skills/cannbot/skills.zip";
const SKILLS_VERSION_KEY = "cann-assist:skills-version";
const CURRENT_SKILLS_VERSION = "1.0.0";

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
      const workspaceFolders = vscode.workspace.workspaceFolders;
      if (!workspaceFolders || workspaceFolders.length === 0) {
        console.log("[SkillsManager] No workspace folder found, skipping skills download");
        return;
      }

      const workspacePath = workspaceFolders[0].uri.fsPath;
      const skillsDir = path.join(workspacePath, ".claude");
      const zipFilePath = path.join(workspacePath, ".claude", "skills.zip");

      console.log(`[SkillsManager] Workspace path: ${workspacePath}`);
      console.log(`[SkillsManager] Skills directory: ${skillsDir}`);

      const installedVersion = this.context.globalState.get<string>(SKILLS_VERSION_KEY, "0.0.0");
      console.log(`[SkillsManager] Installed version: ${installedVersion}, Current version: ${CURRENT_SKILLS_VERSION}`);

      if (installedVersion === CURRENT_SKILLS_VERSION && await this.skillsExist(skillsDir)) {
        console.log("[SkillsManager] Skills already up to date, skipping download");
        return;
      }

      console.log("[SkillsManager] Starting skills download...");

      await vscode.window.withProgress(
        {
          location: vscode.ProgressLocation.Notification,
          title: "正在下载 CANNBot Skills...",
          cancellable: false,
        },
        async (progress) => {
          progress.report({ increment: 0, message: "准备下载..." });

          await this.downloadFile(SKILLS_DOWNLOAD_URL, zipFilePath, (percent) => {
            progress.report({ increment: percent, message: `下载中... ${percent}%` });
          });

          progress.report({ increment: 80, message: "解压中..." });

          await this.extractZip(zipFilePath, skillsDir);

          progress.report({ increment: 100, message: "完成" });

          await this.context.globalState.update(SKILLS_VERSION_KEY, CURRENT_SKILLS_VERSION);
          console.log("[SkillsManager] Skills downloaded and extracted successfully");
        }
      );

      vscode.window.showInformationMessage("CANNBot Skills 下载成功！");
    } catch (error) {
      console.error("[SkillsManager] Failed to download skills:", error);
      vscode.window.showErrorMessage(`下载 CANNBot Skills 失败: ${error instanceof Error ? error.message : String(error)}`);
    } finally {
      this.isDownloading = false;
    }
  }

  private async skillsExist(skillsDir: string): Promise<boolean> {
    try {
      const stats = await stat(skillsDir);
      if (!stats.isDirectory()) {
        return false;
      }
      const files = await readdir(skillsDir);
      return files.length > 0;
    } catch (error) {
      return false;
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
        await execAsync(`powershell -Command "Expand-Archive -Path '${zipPath}' -DestinationPath '${extractTo}' -Force"`);
      } else if (process.platform === "darwin") {
        await execAsync(`unzip -o "${zipPath}" -d "${extractTo}"`);
      } else {
        await execAsync(`unzip -o "${zipPath}" -d "${extractTo}"`);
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
}

export function getSkillsManager(context: vscode.ExtensionContext): SkillsManager {
  return SkillsManager.getInstance(context);
}