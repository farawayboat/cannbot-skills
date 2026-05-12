import * as fs from "fs";
import * as path from "path";
import * as https from "https";
import * as os from "os";
import { promisify } from "util";
import { createHash } from "crypto";
import * as vscode from "vscode";

const mkdir = promisify(fs.mkdir);
const writeFile = promisify(fs.writeFile);
const readFile = promisify(fs.readFile);
const stat = promisify(fs.stat);
const rmdir = promisify(fs.rm);
const execFileAsync = promisify(require("child_process").execFile);

const OBS_BASE = "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/ascendc";
const INDEX_URL = `${OBS_BASE}/index.json`;
const CANNBOT_DIR = path.join(os.homedir(), ".cannbot");
const INDEX_LOCAL = path.join(CANNBOT_DIR, "index.json");
const CACHE_DIR = path.join(CANNBOT_DIR, "cache");
const STABLE_DIR = path.join(CANNBOT_DIR, "stable");

// ===== Types =====

export interface CategoryDef {
  id: string;
  name: string;
  order?: number;
}

export interface PackageEntry {
  type: string;
  displayName: string;
  description?: string;
  category?: string;
  featured?: boolean;
  stableVersion?: string;
  latestVersion?: string;
  version?: string;
  url: string;
  manifest?: string;
  sha256?: string;
  size?: number;
  ascDevkitRepo?: string;
  form?: string;
}

export interface IndexData {
  version: string;
  categories: CategoryDef[];
  packages: Record<string, PackageEntry>;
}

export interface PackageInfo {
  name: string;
  type: string;
  displayName: string;
  description?: string;
  category?: string;
  featured?: boolean;
}

export interface ObsManifest {
  version: string;
  files: string[];
}

// ===== PackageManager =====

export class PackageManager {
  private static instance: PackageManager;
  private context: vscode.ExtensionContext;
  private downloadLock = new Map<string, Promise<string>>();
  private _indexCache: IndexData | null = null;

  private constructor(context: vscode.ExtensionContext) {
    this.context = context;
  }

  static getInstance(context: vscode.ExtensionContext): PackageManager {
    if (!PackageManager.instance) {
      PackageManager.instance = new PackageManager(context);
    }
    return PackageManager.instance;
  }

  // ===== Index =====

  async fetchIndex(): Promise<IndexData | null> {
    try {
      await mkdir(CANNBOT_DIR, { recursive: true });
      console.log(`[PackageManager] fetching index from ${INDEX_URL}`);
      await this.downloadFile(INDEX_URL, INDEX_LOCAL);
      const raw = await readFile(INDEX_LOCAL, "utf-8");
      this._indexCache = JSON.parse(raw) as IndexData;
      console.log(`[PackageManager] index fetched: ${Object.keys(this._indexCache.packages).length} packages`);
      return this._indexCache;
    } catch (err: any) {
      console.warn(`[PackageManager] fetch failed (${err?.message}), trying local cache`);
      return this.readLocalIndex();
    }
  }

  private async readLocalIndex(): Promise<IndexData | null> {
    try {
      const raw = await readFile(INDEX_LOCAL, "utf-8");
      this._indexCache = JSON.parse(raw) as IndexData;
      return this._indexCache;
    } catch {
      return null;
    }
  }

  async getIndex(): Promise<IndexData | null> {
    if (this._indexCache) return this._indexCache;
    return this.readLocalIndex();
  }

  // ===== Query =====

  async getAvailablePackages(type?: "team" | "skill"): Promise<PackageInfo[]> {
    const index = await this.getIndex();
    if (!index) return [];
    return Object.entries(index.packages)
      .filter(([, p]) => !type || p.type === type)
      .map(([name, p]) => ({
        name,
        type: p.type,
        displayName: p.displayName,
        description: p.description,
        category: p.category,
        featured: p.featured,
      }));
  }

  async getCategories(): Promise<CategoryDef[]> {
    const index = await this.getIndex();
    return index?.categories ?? [];
  }

  async getPackageEntry(name: string): Promise<PackageEntry | null> {
    const index = await this.getIndex();
    return index?.packages[name] ?? null;
  }

  // ===== Download & Cache =====

  async ensurePackage(name: string): Promise<string> {
    const cacheDir = path.join(CACHE_DIR, name);
    if (await this.isCached(name)) {
      console.log(`[PackageManager] cache HIT: ${name}`);
      return cacheDir;
    }

    const existing = this.downloadLock.get(name);
    if (existing) return existing;

    const promise = this.downloadPackage(name);
    this.downloadLock.set(name, promise);
    try {
      return await promise;
    } finally {
      this.downloadLock.delete(name);
    }
  }

  async isCached(name: string): Promise<boolean> {
    try {
      const s = await stat(path.join(CACHE_DIR, name));
      return s.isDirectory();
    } catch {
      return false;
    }
  }

  private async downloadPackage(name: string): Promise<string> {
    const index = await this.getIndex();
    const entry = index?.packages[name];
    if (!entry) throw new Error(`Package "${name}" not found in index`);

    const cacheDir = path.join(CACHE_DIR, name);
    const t0 = Date.now();

    await mkdir(CACHE_DIR, { recursive: true });

    if (entry.url && entry.url.endsWith(".zip")) {
      await vscode.window.withProgress(
        { location: vscode.ProgressLocation.Notification, title: `下载: ${entry.displayName}` },
        async () => { await this.downloadZip(entry.url, cacheDir, entry.sha256); },
      );

      // Write .version from cannbot.json if present
      try {
        const cannbotJson = await readFile(path.join(cacheDir, "cannbot.json"), "utf-8");
        const info = JSON.parse(cannbotJson);
        if (info.version) {
          await writeFile(path.join(cacheDir, ".version"), info.version);
        }
      } catch {
        // No cannbot.json, that's ok
      }
    } else if (entry.manifest) {
      const manifestUrl = `${OBS_BASE}/${entry.manifest}`;
      await vscode.window.withProgress(
        { location: vscode.ProgressLocation.Notification, title: `下载: ${entry.displayName}` },
        async () => { await this.downloadDir(manifestUrl, cacheDir); },
      );
    } else {
      throw new Error(`Package "${name}" has no url or manifest`);
    }

    console.log(`[PackageManager] downloaded ${name} in ${Date.now() - t0}ms`);
    return cacheDir;
  }

  /** 按 manifest 逐文件下载目录 */
  private async downloadDir(manifestUrl: string, localDir: string): Promise<void> {
    const manifest = await this.fetchJson<ObsManifest>(manifestUrl);
    const baseUrl = manifestUrl.replace(/manifest\.json$/, "");

    await mkdir(localDir, { recursive: true });

    await Promise.all(manifest.files.map(async (file) => {
      const dest = path.join(localDir, file);
      await mkdir(path.dirname(dest), { recursive: true });
      await this.downloadFile(`${baseUrl}${file}`, dest);
    }));

    // manifest.json 本身也要保存到缓存目录（白名单 _writeTeamPermissions 需要读取）
    await writeFile(
      path.join(localDir, "manifest.json"),
      JSON.stringify(manifest, null, 2),
    );
    await writeFile(path.join(localDir, ".version"), manifest.version);
  }

  /** 下载 zip 包并解压到目标目录 */
  private async downloadZip(url: string, destDir: string, expectedSha256?: string): Promise<void> {
    const fullUrl = url.startsWith("http") ? url : `${OBS_BASE}/${url}`;
    const tmpDir = path.join(os.tmpdir(), `cannbot-zip-${Date.now()}-${Math.random().toString(36).slice(2)}`);
    const tmpFile = path.join(tmpDir, "package.zip");

    try {
      await mkdir(tmpDir, { recursive: true });
      await this.downloadFile(fullUrl, tmpFile);

      // Enforce 100MB size limit
      const stats = await stat(tmpFile);
      if (stats.size > 100 * 1024 * 1024) {
        throw new Error(`Zip file too large: ${stats.size} bytes (max 100MB)`);
      }

      // SHA256 verification
      if (expectedSha256 && expectedSha256.length > 0) {
        const hash = await this.sha256File(tmpFile);
        if (hash !== expectedSha256.toLowerCase()) {
          throw new Error(`SHA256 mismatch for ${url}: expected ${expectedSha256}, got ${hash}`);
        }
      }

      // Check zip entries for path traversal
      const { stdout } = await execFileAsync("unzip", ["-l", tmpFile]);
      const filenames = stdout
        .split("\n")
        .filter((line: string) => /^\s+\d+/.test(line))
        .map((line: string) => {
          const match = line.match(/^\s+\d+\s+\S+\s+\S+\s+(.+)/);
          return match ? match[1] : "";
        })
        .filter((name: string) => name.length > 0);

      for (const name of filenames) {
        if (name.includes("..") || path.isAbsolute(name)) {
          throw new Error(`Path traversal detected in zip: ${name}`);
        }
      }

      // Extract to destination
      await mkdir(destDir, { recursive: true });
      await execFileAsync("unzip", ["-o", tmpFile, "-d", destDir]);

      // 自动扁平化：如果解压后只有一个子目录，把内容提出来
      try {
        const extractedEnts = await fs.promises.readdir(destDir, { withFileTypes: true });
        const dirs = extractedEnts.filter((e) => e.isDirectory());
        const files = extractedEnts.filter((e) => !e.isDirectory());
        if (dirs.length === 1 && files.length === 0) {
          const innerDir = path.join(destDir, dirs[0].name);
          const innerEnts = await fs.promises.readdir(innerDir, { withFileTypes: true });
          for (const ent of innerEnts) {
            await fs.promises.rename(path.join(innerDir, ent.name), path.join(destDir, ent.name));
          }
          await fs.promises.rmdir(innerDir);
          console.log(`[PackageManager] flattened nested dir "${dirs[0].name}"`);
        }
      } catch (flattenErr) {
        console.warn("[PackageManager] flatten failed (non-blocking):", flattenErr);
      }

      console.log(`[PackageManager] extracted zip to ${destDir} (${filenames.length} entries)`);
    } finally {
      await rmdir(tmpDir, { recursive: true, force: true }).catch(() => {});
    }
  }

  /** 计算文件的 SHA256 哈希 */
  private sha256File(filePath: string): Promise<string> {
    return new Promise((resolve, reject) => {
      const hash = createHash("sha256");
      const stream = fs.createReadStream(filePath);
      stream.on("data", (data) => hash.update(data));
      stream.on("end", () => resolve(hash.digest("hex")));
      stream.on("error", reject);
    });
  }

  /** 下载 JSON 并解析 */
  private async fetchJson<T>(url: string): Promise<T> {
    const tmpDir = path.join(os.tmpdir(), `cannbot-${Date.now()}`);
    const tmpFile = path.join(tmpDir, "manifest.json");
    await mkdir(tmpDir, { recursive: true });
    await this.downloadFile(url, tmpFile);
    const raw = await readFile(tmpFile, "utf-8");
    await rmdir(tmpDir, { recursive: true, force: true });
    return JSON.parse(raw) as T;
  }

  // ===== Stable Version =====

  async ensureStable(name: string): Promise<string> {
    const index = await this.getIndex();
    const entry = index?.packages[name];
    if (!entry) throw new Error(`Package "${name}" not found`);

    const stableDir = path.join(STABLE_DIR, name);
    if (await this.isStableCached(name)) return stableDir;

    await mkdir(STABLE_DIR, { recursive: true });

    if (entry.url && entry.url.endsWith(".zip")) {
      await this.downloadZip(entry.url, stableDir, entry.sha256);
    } else if (entry.manifest) {
      const manifestUrl = `${OBS_BASE}/${entry.manifest}`;
      await this.downloadDir(manifestUrl, stableDir);
    } else {
      throw new Error(`Package "${name}" has no url or manifest`);
    }

    return stableDir;
  }

  async isStableCached(name: string): Promise<boolean> {
    try {
      const s = await stat(path.join(STABLE_DIR, name));
      return s.isDirectory();
    } catch {
      return false;
    }
  }

  async resetToStable(name: string): Promise<string> {
    const stableDir = await this.ensureStable(name);
    const cacheDir = path.join(CACHE_DIR, name);

    await rmdir(cacheDir, { recursive: true, force: true }).catch(() => {});
    await fs.promises.cp(stableDir, cacheDir, { recursive: true });

    console.log(`[PackageManager] reset ${name} to stable version`);
    return cacheDir;
  }

  // ===== Version =====

  async checkUpdate(name: string): Promise<{ hasUpdate: boolean; current: string; latest: string }> {
    const index = await this.getIndex();
    const entry = index?.packages[name];
    let current = "0.0.0";

    // Try cannbot.json first (zip packages), then .version (manifest packages)
    try {
      const cannbotJson = await readFile(path.join(CACHE_DIR, name, "cannbot.json"), "utf-8");
      const info = JSON.parse(cannbotJson);
      current = info.version || "0.0.0";
    } catch {
      try { current = (await readFile(path.join(CACHE_DIR, name, ".version"), "utf-8")).trim(); } catch {}
    }

    const latest = entry?.latestVersion ?? entry?.version ?? "0.0.0";
    return { hasUpdate: current !== latest, current, latest };
  }

  async resetToLatest(name: string): Promise<string> {
    await rmdir(path.join(CACHE_DIR, name), { recursive: true, force: true }).catch(() => {});
    return this.ensurePackage(name);
  }

  // ===== Detail Readers =====

  async getTeamDetail(name: string): Promise<any | null> {
    const cacheDir = path.join(CACHE_DIR, name);
    try {
      // V2: cannbot.json, fallback plugin.json
      for (const f of ["cannbot.json", "plugin.json"]) {
        try {
          const raw = await readFile(path.join(cacheDir, f), "utf-8");
          return JSON.parse(raw);
        } catch {}
      }
      return null;
    } catch {
      return null;
    }
  }

  async getSkillForm(skillName: string): Promise<any | null> {
    const index = await this.getIndex();
    const entry = index?.packages[skillName];
    if (!entry?.form) return null;

    const metaDir = path.join(os.homedir(), ".cannbot", "metadata");
    const formPath = path.resolve(metaDir, entry.form);
    try {
      const raw = await readFile(formPath, "utf-8");
      return JSON.parse(raw);
    } catch {
      return null;
    }
  }

  // ===== asc-devkit =====

  async ensureAscDevkit(repoUrl: string): Promise<string> {
    const ascDir = path.join(CANNBOT_DIR, "asc-devkit");
    if (await stat(ascDir).then(() => true).catch(() => false)) return ascDir;
    await execFileAsync("git", ["clone", "--depth", "1", repoUrl, ascDir], { timeout: 300000 });
    console.log("[PackageManager] asc-devkit clone done");
    return ascDir;
  }

  // ===== Internals =====

  private downloadFile(url: string, outputPath: string): Promise<void> {
    return new Promise((resolve, reject) => {
      mkdir(path.dirname(outputPath), { recursive: true }).then(() => {
        const file = fs.createWriteStream(outputPath);
        https.get(url, (response) => {
          if (response.statusCode === 301 || response.statusCode === 302) {
            const redirectUrl = response.headers.location;
            if (redirectUrl) {
              file.close();
              this.downloadFile(redirectUrl, outputPath).then(resolve).catch(reject);
              return;
            }
          }
          if (response.statusCode !== 200) {
            file.close();
            reject(new Error(`HTTP ${response.statusCode}`));
            return;
          }
          response.pipe(file);
          file.on("finish", () => { file.close(); resolve(); });
          file.on("error", (err) => { unlink(outputPath).catch(() => {}); reject(err); });
        }).on("error", (err) => { unlink(outputPath).catch(() => {}); reject(err); });
      });
    });
  }
}

const unlink = promisify(fs.unlink);

export function getPackageManager(context: vscode.ExtensionContext): PackageManager {
  return PackageManager.getInstance(context);
}
