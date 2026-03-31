/**
 * OpenCode 内置 Skills 服务
 *
 * 负责从 OBS 下载内置 skills，存储到 OpenCode 全局配置目录。
 * 与 Claude Code 模式（.claude/skills/）完全隔离。
 *
 * 存储位置: ~/.config/opencode/skills/
 *
 * @module services/OpenCodeBuiltInSkillsService
 */

import AdmZip from "adm-zip";
import * as fs from "fs/promises";
import * as path from "path";
import * as os from "os";
import { existsSync } from "fs";
import * as yaml from "js-yaml";
import type { Skill } from "../../shared/types/slash-commands";

// ============================================================================
// Constants
// ============================================================================

/**
 * 内置 Skills 的 OBS 下载 URL
 */
const BUILT_IN_SKILLS_URL =
    "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/skills/opencode/skills.zip";

/**
 * 内置 Skills 存储目录名
 */
const BUILT_IN_SKILLS_DIR = "skills";

/**
 * SKILL.md 文件名
 */
const SKILL_MD_FILE = "SKILL.md";

/**
 * 内置 Skills 状态文件名
 */
const BUILT_IN_SKILLS_STATE_FILE = "built-in-skills-state.json";

/**
 * 内置 skill 标记文件名
 */
const BUILTIN_MARKER_FILE = ".builtin";

/**
 * 最大文件大小限制 (25MB)
 */
const MAX_FILE_SIZE = 25 * 1024 * 1024;

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 获取全局配置目录
 * 遵循 XDG Base Directory 规范
 */
function getGlobalConfigDir(): string {
    // 优先使用环境变量
    if (process.env.OPENCODE_CONFIG_DIR) {
        return process.env.OPENCODE_CONFIG_DIR;
    }

    // 遵循 XDG Base Directory 规范
    // 所有平台（包括 Windows）都使用 ~/.config/opencode/
    const xdgConfig = process.env.XDG_CONFIG_HOME || path.join(os.homedir(), ".config");
    return path.join(xdgConfig, "opencode");
}

// ============================================================================
// Types
// ============================================================================

/**
 * 内置 Skill 元数据
 */
export interface BuiltInSkillMetadata {
    id: string;
    name: string;
    description?: string;
    lastSyncTime: number;
}

/**
 * 内置 Skills 状态配置
 */
export interface BuiltInSkillsState {
    skills: BuiltInSkillMetadata[];
    lastSyncTime: number;
}

/**
 * 同步结果
 */
export interface SyncResult {
    skills: Skill[];
    usedCache: boolean;
    error?: string;
}

// ============================================================================
// OpenCodeBuiltInSkillsService Class
// ============================================================================

/**
 * OpenCode 内置 Skills 服务
 */
export class OpenCodeBuiltInSkillsService {
    private skillsDir: string;
    private stateFile: string;

    constructor() {
        const globalConfigDir = getGlobalConfigDir();
        this.skillsDir = path.join(globalConfigDir, BUILT_IN_SKILLS_DIR);
        this.stateFile = path.join(globalConfigDir, BUILT_IN_SKILLS_STATE_FILE);
        console.log("[OpenCodeBuiltInSkillsService] skills 目录:", this.skillsDir);
    }

    /**
     * 获取内置 skills 目录
     */
    getSkillsDir(): string {
        return this.skillsDir;
    }

    /**
     * 初始化目录结构
     */
    private async initialize(): Promise<void> {
        if (!existsSync(this.skillsDir)) {
            await fs.mkdir(this.skillsDir, { recursive: true });
            console.log("[OpenCodeBuiltInSkillsService] 创建 skills 目录:", this.skillsDir);
        }
    }

    /**
     * 同步内置 skills（下载、解压、返回列表）
     */
    async syncBuiltInSkills(): Promise<SyncResult> {
        console.log("[OpenCodeBuiltInSkillsService] 开始同步内置 skills...");

        try {
            await this.initialize();

            // 尝试从 OBS 下载
            let buffer: Buffer;
            let usedCache = false;
            let downloadError: string | undefined;

            try {
                console.log("[OpenCodeBuiltInSkillsService] 从 OBS 下载 skills.zip...");
                buffer = await this.downloadFile(BUILT_IN_SKILLS_URL);
                console.log("[OpenCodeBuiltInSkillsService] 下载完成，大小:", buffer.length, "bytes");
            } catch (error) {
                downloadError = error instanceof Error ? error.message : String(error);
                console.warn("[OpenCodeBuiltInSkillsService] 下载失败:", downloadError);

                // 尝试使用本地缓存
                const cachedSkills = await this.loadCachedSkills();
                if (cachedSkills.length > 0) {
                    console.log("[OpenCodeBuiltInSkillsService] 使用本地缓存，共", cachedSkills.length, "个 skills");
                    return {
                        skills: cachedSkills,
                        usedCache: true,
                        error: `无法获取最新 skills（${downloadError}），已使用本地缓存`,
                    };
                }

                // 无缓存，返回错误
                return {
                    skills: [],
                    usedCache: false,
                    error: `下载内置 skills 失败且无本地缓存: ${downloadError}`,
                };
            }

            // 验证文件大小
            if (buffer.length > MAX_FILE_SIZE) {
                throw new Error(`文件大小超过限制: ${buffer.length} > ${MAX_FILE_SIZE}`);
            }

            // 解压到目标目录
            await this.extractZip(buffer, this.skillsDir);

            // 加载解压后的 skills
            const skills = await this.loadSkillsFromDirectory();

            // 更新状态文件
            await this.saveState({
                skills: skills.map((s) => ({
                    id: s.name.toLowerCase().replace(/[^a-z0-9]+/g, "-"),
                    name: s.name,
                    description: s.description,
                    lastSyncTime: Date.now(),
                })),
                lastSyncTime: Date.now(),
            });

            console.log("[OpenCodeBuiltInSkillsService] 同步完成，共", skills.length, "个 skills");

            return {
                skills,
                usedCache: false,
            };
        } catch (error) {
            const errorMsg = error instanceof Error ? error.message : String(error);
            console.error("[OpenCodeBuiltInSkillsService] 同步失败:", errorMsg);

            // 尝试使用缓存
            const cachedSkills = await this.loadCachedSkills();
            if (cachedSkills.length > 0) {
                return {
                    skills: cachedSkills,
                    usedCache: true,
                    error: `同步失败（${errorMsg}），已使用本地缓存`,
                };
            }

            return {
                skills: [],
                usedCache: false,
                error: errorMsg,
            };
        }
    }

    /**
     * 获取已缓存的内置 skills 列表
     */
    async getBuiltInSkills(): Promise<Skill[]> {
        try {
            await this.initialize();
            return await this.loadSkillsFromDirectory();
        } catch (error) {
            console.error("[OpenCodeBuiltInSkillsService] 获取内置 skills 失败:", error);
            return [];
        }
    }

    /**
     * 从目录加载 skills
     */
    private async loadSkillsFromDirectory(): Promise<Skill[]> {
        const skills: Skill[] = [];

        if (!existsSync(this.skillsDir)) {
            return skills;
        }

        const entries = await fs.readdir(this.skillsDir, { withFileTypes: true });

        for (const entry of entries) {
            if (!entry.isDirectory()) continue;

            const skillPath = path.join(this.skillsDir, entry.name);
            const skillMdPath = path.join(skillPath, SKILL_MD_FILE);

            if (!existsSync(skillMdPath)) {
                console.warn(`[OpenCodeBuiltInSkillsService] 跳过无效 skill 目录: ${entry.name}（缺少 SKILL.md）`);
                continue;
            }

            try {
                const metadata = await this.parseSkillMarkdown(skillMdPath);
                skills.push({
                    name: metadata.name || entry.name,
                    description: metadata.description || "",
                    location: skillPath,
                    isBuiltIn: true,
                });
            } catch (error) {
                console.warn(`[OpenCodeBuiltInSkillsService] 解析 skill 失败: ${entry.name}`, error);
            }
        }

        return skills;
    }

    /**
     * 加载缓存的 skills（从已解压的目录）
     */
    private async loadCachedSkills(): Promise<Skill[]> {
        return await this.loadSkillsFromDirectory();
    }

    /**
     * 下载文件（支持 file:// 和 https://）
     */
    private async downloadFile(url: string): Promise<Buffer> {
        // 支持 file:// 协议用于本地测试
        if (url.startsWith("file://")) {
            const filePath = url.replace(/^file:\/\//, "").replace(/^\/+/, "");
            console.log("[OpenCodeBuiltInSkillsService] 从本地文件加载:", filePath);
            return await fs.readFile(filePath);
        }

        // HTTPS 下载
        const https = await import("https");
        return new Promise((resolve, reject) => {
            const request = https.get(url, (res) => {
                // 处理重定向
                if (res.statusCode === 301 || res.statusCode === 302) {
                    const redirectUrl = res.headers.location;
                    if (redirectUrl) {
                        console.log("[OpenCodeBuiltInSkillsService] 重定向到:", redirectUrl);
                        this.downloadFile(redirectUrl).then(resolve).catch(reject);
                        return;
                    }
                }

                if (res.statusCode !== 200) {
                    reject(new Error(`HTTP ${res.statusCode}: ${res.statusMessage}`));
                    return;
                }

                const chunks: Buffer[] = [];
                res.on("data", (chunk: Buffer) => chunks.push(chunk));
                res.on("end", () => resolve(Buffer.concat(chunks)));
                res.on("error", reject);
            });

            request.on("error", reject);
            request.setTimeout(30000, () => {
                request.destroy();
                reject(new Error("下载超时"));
            });
        });
    }

    /**
     * 解压 zip 文件到目标目录
     */
    private async extractZip(buffer: Buffer, targetDir: string): Promise<void> {
        console.log("[OpenCodeBuiltInSkillsService] 解压 zip 到:", targetDir);

        const zip = new AdmZip(buffer);
        const entries = zip.getEntries();

        // 先解压到临时目录
        const tempDir = path.join(targetDir, `.temp-${Date.now()}`);
        await fs.mkdir(tempDir, { recursive: true });

        try {
            zip.extractAllTo(tempDir, true);

            // 检查解压后的结构
            const tempEntries = await fs.readdir(tempDir, { withFileTypes: true });
            let actualContentDir = tempDir;

            // 如果 zip 包含单个根目录，进入该目录
            if (tempEntries.length === 1 && tempEntries[0].isDirectory()) {
                actualContentDir = path.join(tempDir, tempEntries[0].name);
            }

            // 只删除内置 skills（有 .builtin 标记的目录），保留用户手动添加的 skills
            await this.clearBuiltInSkillsOnly(targetDir, [path.basename(tempDir)]);

            // 移动内容到目标目录
            const contentEntries = await fs.readdir(actualContentDir, { withFileTypes: true });
            for (const entry of contentEntries) {
                const srcPath = path.join(actualContentDir, entry.name);
                const dstPath = path.join(targetDir, entry.name);

                // 检查目标是否已存在
                if (existsSync(dstPath)) {
                    // 目标已存在，先删除再移动
                    // 注意：这里可能是用户手动创建的同名 skill，但为了保证内置 skills 的完整性，需要覆盖
                    console.log("[OpenCodeBuiltInSkillsService] 目标已存在，先删除:", dstPath);
                    try {
                        await fs.rm(dstPath, { recursive: true, force: true });
                    } catch (rmError) {
                        console.warn("[OpenCodeBuiltInSkillsService] 删除已存在目录失败:", dstPath, rmError);
                        // 如果删除失败，跳过这个 skill
                        continue;
                    }
                }

                await fs.rename(srcPath, dstPath);

                // 为每个 skill 目录创建 .builtin 标记文件
                if (entry.isDirectory()) {
                    const markerFile = path.join(dstPath, BUILTIN_MARKER_FILE);
                    await fs.writeFile(markerFile, `# 此文件标记此 skill 为内置 skill\n# 由 OpenCode 自动生成\n`, "utf-8");
                    console.log("[OpenCodeBuiltInSkillsService] 创建内置标记:", markerFile);
                }
            }

            console.log("[OpenCodeBuiltInSkillsService] 解压完成，共", contentEntries.length, "个条目");
        } finally {
            // 清理临时目录
            try {
                await fs.rm(tempDir, { recursive: true, force: true });
            } catch (error) {
                console.warn("[OpenCodeBuiltInSkillsService] 清理临时目录失败:", error);
            }
        }
    }

    /**
     * 清空目录（保留指定的条目）
     */
    private async clearDirectory(dir: string, keep: string[] = []): Promise<void> {
        if (!existsSync(dir)) return;

        const entries = await fs.readdir(dir, { withFileTypes: true });
        for (const entry of entries) {
            if (keep.includes(entry.name)) continue;

            const entryPath = path.join(dir, entry.name);
            try {
                await fs.rm(entryPath, { recursive: true, force: true });
            } catch (error) {
                console.warn("[OpenCodeBuiltInSkillsService] 删除失败:", entryPath, error);
            }
        }
    }

    /**
     * 只删除内置 skills（有 .builtin 标记文件的目录）
     * 保留用户手动添加的 skills
     */
    private async clearBuiltInSkillsOnly(dir: string, keep: string[] = []): Promise<void> {
        if (!existsSync(dir)) return;

        const entries = await fs.readdir(dir, { withFileTypes: true });
        for (const entry of entries) {
            if (keep.includes(entry.name)) continue;

            // 只处理目录
            if (!entry.isDirectory()) continue;

            const entryPath = path.join(dir, entry.name);
            const markerFile = path.join(entryPath, BUILTIN_MARKER_FILE);

            // 只有存在 .builtin 标记文件的目录才删除
            if (existsSync(markerFile)) {
                try {
                    await fs.rm(entryPath, { recursive: true, force: true });
                    console.log("[OpenCodeBuiltInSkillsService] 删除旧内置 skill:", entry.name);
                } catch (error) {
                    console.warn("[OpenCodeBuiltInSkillsService] 删除内置 skill 失败:", entryPath, error);
                }
            } else {
                console.log("[OpenCodeBuiltInSkillsService] 保留用户 skill:", entry.name);
            }
        }
    }

    /**
     * 解析 SKILL.md 文件元数据
     */
    private async parseSkillMarkdown(filePath: string): Promise<Partial<Skill>> {
        const content = await fs.readFile(filePath, "utf-8");

        // 解析 YAML frontmatter
        const frontmatterMatch = content.match(/^---\r?\n([\s\S]*?)\r?\n---/);
        let metadata: Partial<Skill> = {
            name: "Unknown Skill",
            description: "",
        };

        if (frontmatterMatch) {
            try {
                const yamlContent = yaml.load(frontmatterMatch[1]) as Record<string, unknown>;
                metadata = {
                    name: typeof yamlContent.name === "string" ? yamlContent.name : metadata.name,
                    description:
                        typeof yamlContent.description === "string"
                            ? yamlContent.description
                            : metadata.description,
                };
            } catch (error) {
                console.warn("[OpenCodeBuiltInSkillsService] 解析 YAML frontmatter 失败:", error);
            }
        }

        // 如果没有描述，从内容中提取第一段
        if (!metadata.description) {
            const contentWithoutFrontmatter = content.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n?/, "");
            const firstParagraph = contentWithoutFrontmatter.split(/\r?\n\r?\n/)[0];
            if (firstParagraph && firstParagraph.trim()) {
                metadata.description = firstParagraph.trim().substring(0, 200);
            }
        }

        return metadata;
    }

    /**
     * 加载状态文件
     */
    private async loadState(): Promise<BuiltInSkillsState> {
        try {
            if (!existsSync(this.stateFile)) {
                return { skills: [], lastSyncTime: 0 };
            }
            const content = await fs.readFile(this.stateFile, "utf-8");
            return JSON.parse(content) as BuiltInSkillsState;
        } catch (error) {
            console.warn("[OpenCodeBuiltInSkillsService] 加载状态文件失败:", error);
            return { skills: [], lastSyncTime: 0 };
        }
    }

    /**
     * 保存状态文件
     */
    private async saveState(state: BuiltInSkillsState): Promise<void> {
        try {
            await fs.writeFile(this.stateFile, JSON.stringify(state, null, 2), "utf-8");
            console.log("[OpenCodeBuiltInSkillsService] 状态已保存");
        } catch (error) {
            console.warn("[OpenCodeBuiltInSkillsService] 保存状态文件失败:", error);
        }
    }

    /**
     * 获取所有内置 skill 的 ID 列表
     * 用于判断某个 skill 是否为内置 skill
     */
    async getBuiltInSkillIds(): Promise<Set<string>> {
        const ids = new Set<string>();

        // 扫描 skills 目录，查找所有包含 .builtin 标记文件的 skill
        if (!existsSync(this.skillsDir)) {
            return ids;
        }

        try {
            const entries = await fs.readdir(this.skillsDir, { withFileTypes: true });
            for (const entry of entries) {
                if (!entry.isDirectory()) continue;

                const skillDir = path.join(this.skillsDir, entry.name);
                const markerFile = path.join(skillDir, BUILTIN_MARKER_FILE);

                if (existsSync(markerFile)) {
                    // 这是一个内置 skill
                    // 添加目录名作为 ID
                    ids.add(entry.name);

                    // 同时尝试读取 skill 名称（从 SKILL.md）
                    const skillMdPath = path.join(skillDir, SKILL_MD_FILE);
                    if (existsSync(skillMdPath)) {
                        try {
                            const metadata = await this.parseSkillMarkdown(skillMdPath);
                            if (metadata.name && metadata.name !== entry.name) {
                                ids.add(metadata.name);
                            }
                        } catch (error) {
                            console.warn(`[OpenCodeBuiltInSkillsService] 解析 skill 元数据失败: ${entry.name}`, error);
                        }
                    }
                }
            }
        } catch (error) {
            console.warn("[OpenCodeBuiltInSkillsService] 扫描内置 skills 失败:", error);
        }

        console.log("[OpenCodeBuiltInSkillsService] 内置 skill IDs:", Array.from(ids));
        return ids;
    }

    /**
     * 检查指定路径的 skill 是否为内置 skill
     * @param skillLocation skill 的位置路径
     */
    isBuiltInSkill(skillLocation: string): boolean {
        if (!skillLocation || !existsSync(skillLocation)) {
            return false;
        }

        const markerFile = path.join(skillLocation, BUILTIN_MARKER_FILE);
        return existsSync(markerFile);
    }
}
