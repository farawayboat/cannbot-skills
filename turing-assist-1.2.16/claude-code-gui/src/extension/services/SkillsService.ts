import AdmZip from "adm-zip";
import * as cp from "child_process";
import * as crypto from "crypto";
import * as fs from "fs/promises";
import * as yaml from "js-yaml";
import * as path from "path";
import * as vscode from "vscode";
import { DEFAULT_WSL_CONFIG } from "../../shared/constants";

export interface SkillMetadata {
    id: string;
    name: string;
    description?: string;
    author?: string;
    version?: string;
    category?: string;
    requires?: string[];
    keywords?: string[];
}

export interface BuiltInSkillMetadata {
    id: string;
    originalHash: string;
    userModified: boolean;
    userDeleted: boolean;
    lastSyncTime: number;
}

export interface BuiltInSkillsConfig {
    skills: BuiltInSkillMetadata[];
}

export interface SkillConfig {
    metadata: SkillMetadata;
    enabled: boolean;
    error?: string;
    fileSize?: number;
    uploadedAt?: number;
    isBuiltIn?: boolean;
}

export interface SkillContent {
    id: string;
    name: string;
    description: string;
    content: string;
}

const CLAUDE_DIR = ".claude";
const SKILLS_DIR = path.join(CLAUDE_DIR, "skills");
const SKILLS_DISABLED_DIR = path.join(CLAUDE_DIR, "skills-disabled");
const SKILL_MD_FILE = "SKILL.md";
const SKILLS_METADATA_FILE = path.join(CLAUDE_DIR, "built-in-skills-state.json");

const MAX_FILE_SIZE = 25 * 1024 * 1024; // 25MB

const BUILT_IN_SKILLS_URLS: Record<string, string> = {
    "ascend-docs-search":
        "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/skills/ascend-docs-search.zip",
    "ascendc-operator-dev":
        "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/skills/ascendc-operator-dev.zip",
    "operator-test":
        "https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/skills/operator-test.zip",
};

export class SkillsService {
    private workspaceRoot: string;
    private skillsDir: string;
    private skillsDisabledDir: string;
    private skillsMetadataFile: string;

    // Claude CLI skills cache
    private cliSkillsCache: Array<{ name: string; description: string }> | null = null;
    private cliSkillsCacheTime: number = 0;
    private readonly CLI_SKILLS_CACHE_TTL = 5 * 60 * 1000; // 5 minutes TTL

    constructor(workspaceRoot: string) {
        this.workspaceRoot = workspaceRoot;
        this.skillsDir = path.join(workspaceRoot, SKILLS_DIR);
        this.skillsDisabledDir = path.join(workspaceRoot, SKILLS_DISABLED_DIR);
        this.skillsMetadataFile = path.join(workspaceRoot, SKILLS_METADATA_FILE);
    }

    /**
     * Clear the CLI skills cache (call when skills are updated)
     */
    public clearCliSkillsCache(): void {
        this.cliSkillsCache = null;
        this.cliSkillsCacheTime = 0;
        console.log("[SkillsService] CLI skills cache cleared");
    }

    private async loadBuiltInSkillsConfig(): Promise<BuiltInSkillsConfig> {
        try {
            const content = await fs.readFile(this.skillsMetadataFile, "utf-8");
            return JSON.parse(content) as BuiltInSkillsConfig;
        } catch (error) {
            if ((error as NodeJS.ErrnoException).code === "ENOENT") {
                return { skills: [] };
            }
            throw error;
        }
    }

    private async saveBuiltInSkillsConfig(config: BuiltInSkillsConfig): Promise<void> {
        await fs.writeFile(this.skillsMetadataFile, JSON.stringify(config, null, 2), "utf-8");
    }

    private async downloadFile(url: string): Promise<Buffer> {
        if (url.startsWith("file://")) {
            const filePath = url.replace(/^file:\/\//, "").replace(/^\/+/, "");
            return await fs.readFile(filePath);
        }

        const https = await import("https");
        return new Promise((resolve, reject) => {
            https
                .get(url, (res: any) => {
                    if (res.statusCode !== 200) {
                        reject(new Error(`HTTP ${res.statusCode}: ${res.statusMessage}`));
                        return;
                    }
                    const chunks: Buffer[] = [];
                    res.on("data", (chunk: Buffer) => chunks.push(chunk));
                    res.on("end", () => resolve(Buffer.concat(chunks)));
                    res.on("error", reject);
                })
                .on("error", reject);
        });
    }

    private calculateBufferHash(buffer: Buffer): string {
        return crypto.createHash("sha256").update(buffer).digest("hex");
    }

    private async calculateSkillHash(skillMdPath: string): Promise<string> {
        const content = await fs.readFile(skillMdPath, "utf-8");
        return crypto.createHash("sha256").update(content).digest("hex");
    }

    private async pathExists(filePath: string): Promise<boolean> {
        try {
            await fs.access(filePath);
            return true;
        } catch {
            return false;
        }
    }

    private async removeSkillDirectory(skillId: string): Promise<void> {
        const enabledPath = path.join(this.skillsDir, skillId);
        const disabledPath = path.join(this.skillsDisabledDir, skillId);

        try {
            await fs.rm(enabledPath, { recursive: true, force: true });
        } catch (error) {
            console.log(error);
        }

        try {
            await fs.rm(disabledPath, { recursive: true, force: true });
        } catch (error) {
            console.log(error);
        }
    }

    private async extractSkill(zip: AdmZip, skillId: string): Promise<void> {
        const tempDir = path.join(this.skillsDir, `.temp-${skillId}-${Date.now()}`);
        await fs.mkdir(tempDir, { recursive: true });
        zip.extractAllTo(tempDir, true);

        const tempEntries = await fs.readdir(tempDir, { withFileTypes: true });
        let actualContentDir = tempDir;

        if (tempEntries.length === 1 && tempEntries[0].isDirectory()) {
            actualContentDir = path.join(tempDir, tempEntries[0].name);
        }

        const targetPath = path.join(this.skillsDir, skillId);

        if (actualContentDir !== tempDir) {
            await fs.mkdir(targetPath, { recursive: true });
            const contentEntries = await fs.readdir(actualContentDir, { withFileTypes: true });
            for (const entry of contentEntries) {
                const srcPath = path.join(actualContentDir, entry.name);
                const dstPath = path.join(targetPath, entry.name);
                await fs.rename(srcPath, dstPath);
            }
            await fs.rm(tempDir, { recursive: true, force: true });
        } else {
            await fs.rename(tempDir, targetPath);
        }
    }

    async downloadRemoteSkill(url: string, force: boolean = false): Promise<SkillConfig | null> {
        try {
            const buffer = await this.downloadFile(url);

            if (buffer.length > MAX_FILE_SIZE) {
                throw new Error(`File size exceeds ${MAX_FILE_SIZE / 1024 / 1024}MB limit`);
            }

            const zip = new AdmZip(buffer);
            const skillMdEntry = zip
                .getEntries()
                .find(
                    (e: AdmZip.IZipEntry) =>
                        e.entryName === SKILL_MD_FILE || e.entryName.endsWith(`/${SKILL_MD_FILE}`),
                );

            if (!skillMdEntry) {
                console.warn(`[SkillsService] SKILL.md not found in package from ${url}`);
                return null;
            }

            const metadata = this.parseSkillMarkdownFromContentSync(
                skillMdEntry.getData().toString("utf-8"),
            );
            const skillId = this.sanitizeSkillId(metadata.name);
            const config = await this.loadBuiltInSkillsConfig();
            const existingConfig = config.skills.find((s) => s.id === skillId);

            if (existingConfig?.userDeleted && !force) {
                console.log(`[SkillsService] Skill ${skillId} was deleted by user, skipping`);
                return null;
            }

            const remoteHash = this.calculateBufferHash(skillMdEntry.getData());

            if (existingConfig?.userModified && !force) {
                const localPath = path.join(this.skillsDir, skillId);
                const disabledPath = path.join(this.skillsDisabledDir, skillId);

                const localExists = await this.pathExists(localPath);
                const disabledExists = await this.pathExists(disabledPath);

                if (localExists || disabledExists) {
                    console.log(`[SkillsService] Skill ${skillId} was modified by user, skipping`);
                    return null;
                }
            }

            await this.removeSkillDirectory(skillId);
            await this.extractSkill(zip, skillId);

            const enabled = await this.pathExists(path.join(this.skillsDir, skillId));
            const skillMdPath = path.join(
                enabled ? this.skillsDir : this.skillsDisabledDir,
                skillId,
                SKILL_MD_FILE,
            );
            const actualHash = await this.calculateSkillHash(skillMdPath);
            const updatedSkills = config.skills.filter((s) => s.id !== skillId);
            updatedSkills.push({
                id: skillId,
                originalHash: remoteHash,
                userModified: actualHash !== remoteHash,
                userDeleted: false,
                lastSyncTime: Date.now(),
            });

            await this.saveBuiltInSkillsConfig({ skills: updatedSkills });

            const stats = await fs.stat(
                enabled
                    ? path.join(this.skillsDir, skillId)
                    : path.join(this.skillsDisabledDir, skillId),
            );

            return {
                metadata: { ...metadata, id: skillId },
                enabled,
                uploadedAt: stats.mtimeMs,
            };
        } catch (error) {
            console.error(`[SkillsService] Failed to download skill from ${url}:`, error);
            return null;
        }
    }

    async syncBuiltInSkills(): Promise<SkillConfig[]> {
        const results: SkillConfig[] = [];

        for (const [skillId, url] of Object.entries(BUILT_IN_SKILLS_URLS)) {
            console.log(`[SkillsService] Syncing built-in skill: ${skillId} from ${url}`);
            const skill = await this.downloadRemoteSkill(url);
            if (skill) {
                results.push(skill);
            }
        }

        return results;
    }

    async resetBuiltInSkills(): Promise<SkillConfig[]> {
        const config = await this.loadBuiltInSkillsConfig();

        for (const skill of config.skills) {
            skill.userModified = false;
            skill.userDeleted = false;
        }

        await this.saveBuiltInSkillsConfig(config);

        return await this.syncBuiltInSkills();
    }

    async getBuiltInSkillsConfig(): Promise<BuiltInSkillsConfig> {
        return await this.loadBuiltInSkillsConfig();
    }

    async initialize(): Promise<void> {
        try {
            await fs.mkdir(this.skillsDir, { recursive: true });
            await fs.mkdir(this.skillsDisabledDir, { recursive: true });
        } catch (error) {
            console.error("Failed to initialize SkillsService:", error);
            throw error;
        }
    }

    async loadSkills(): Promise<SkillConfig[]> {
        try {
            await this.initialize();
            const skills: SkillConfig[] = [];
            const builtInSkillIds = new Set(Object.keys(BUILT_IN_SKILLS_URLS));
            console.log(
                "[SkillsService] loadSkills - builtInSkillIds:",
                Array.from(builtInSkillIds),
            );

            const scanDirectory = async (dirPath: string, enabled: boolean): Promise<void> => {
                try {
                    const entries = await fs.readdir(dirPath, { withFileTypes: true });
                    console.log(
                        `[SkillsService] scanDirectory ${dirPath} - found ${entries.length} entries`,
                    );

                    for (const entry of entries) {
                        if (!entry.isDirectory()) continue;

                        const skillPath = path.join(dirPath, entry.name);
                        const skillMdPath = path.join(skillPath, SKILL_MD_FILE);

                        try {
                            await fs.access(skillMdPath);
                            const metadata = await this.parseSkillMarkdown(skillMdPath);
                            metadata.id = entry.name;
                            const stats = await fs.stat(skillPath);
                            const isBuiltIn = builtInSkillIds.has(entry.name);
                            console.log(
                                `[SkillsService] Loading skill: ${entry.name}, isBuiltIn: ${isBuiltIn}`,
                            );

                            skills.push({
                                metadata,
                                enabled,
                                uploadedAt: stats.mtimeMs,
                                isBuiltIn,
                            });
                        } catch {
                            console.warn(`Invalid skill directory: ${entry.name}`);
                        }
                    }
                } catch (error) {
                    console.log(error);
                }
            };

            await scanDirectory(this.skillsDir, true);
            await scanDirectory(this.skillsDisabledDir, false);

            // Filter out built-in skills that were deleted by user
            const config = await this.loadBuiltInSkillsConfig();
            const deletedBuiltInSkillIds = new Set(
                config.skills.filter((s) => s.userDeleted).map((s) => s.id),
            );
            console.log(
                "[SkillsService] Deleted built-in skill IDs:",
                Array.from(deletedBuiltInSkillIds),
            );

            const filteredSkills = skills.filter(
                (skill) => !deletedBuiltInSkillIds.has(skill.metadata.id),
            );

            console.log(
                "[SkillsService] loadSkills completed - total:",
                skills.length,
                "filtered:",
                filteredSkills.length,
                "built-in:",
                filteredSkills.filter((s) => s.isBuiltIn).length,
            );
            return filteredSkills;
        } catch (error) {
            console.error("Failed to load skills:", error);
            return [];
        }
    }

    private async parseSkillMarkdown(filePath: string): Promise<SkillMetadata> {
        const content = await fs.readFile(filePath, "utf-8");
        const frontmatterMatch = content.match(/^---\r?\n([\s\S]*?)\r?\n---/);
        let metadata: Partial<SkillMetadata> = {
            name: "Unknown Skill",
            description: "No description available",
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
                    author: typeof yamlContent.author === "string" ? yamlContent.author : undefined,
                    version:
                        typeof yamlContent.version === "string" ? yamlContent.version : undefined,
                    category:
                        typeof yamlContent.category === "string" ? yamlContent.category : undefined,
                    requires: Array.isArray(yamlContent.requires)
                        ? (yamlContent.requires as string[])
                        : undefined,
                    keywords: Array.isArray(yamlContent.keywords)
                        ? (yamlContent.keywords as string[])
                        : undefined,
                };
            } catch (error) {
                console.warn("Failed to parse YAML frontmatter:", error);
            }
        }

        if (!metadata.description) {
            const contentWithoutFrontmatter = content.replace(
                /^---\r?\n[\s\S]*?\r?\n---\r?\n?/,
                "",
            );
            const firstParagraph = contentWithoutFrontmatter.split(/\r?\n\r?\n/)[0];
            if (firstParagraph && firstParagraph.trim()) {
                metadata.description = firstParagraph.trim();
            }
        }

        return metadata as SkillMetadata;
    }

    async uploadSkill(fileName: string, fileData: string): Promise<SkillConfig> {
        try {
            await this.initialize();

            const buffer = Buffer.from(fileData, "base64");

            if (buffer.length > MAX_FILE_SIZE) {
                throw new Error(`File size exceeds ${MAX_FILE_SIZE / 1024 / 1024}MB limit`);
            }

            const zip = new AdmZip(buffer);
            const entries = zip.getEntries();
            const skillMdEntry = entries.find(
                (e: AdmZip.IZipEntry) =>
                    e.entryName === SKILL_MD_FILE || e.entryName.endsWith(`/${SKILL_MD_FILE}`),
            );

            if (!skillMdEntry) {
                throw new Error("SKILL.md not found in package");
            }

            let metadata: SkillMetadata;
            try {
                const content = skillMdEntry.getData().toString("utf-8");
                metadata = await this.parseSkillMarkdownFromContent(content);
            } catch {
                throw new Error("Failed to parse SKILL.md");
            }

            const skillId = this.sanitizeSkillId(metadata.name);
            const existingEnabledPath = path.join(this.skillsDir, skillId);
            const existingDisabledPath = path.join(this.skillsDisabledDir, skillId);

            try {
                await fs.access(existingEnabledPath);
                throw new Error(`Skill "${metadata.name}" already exists`);
            } catch (error: unknown) {
                if ((error as NodeJS.ErrnoException).code !== "ENOENT") {
                    throw error;
                }
            }

            try {
                await fs.access(existingDisabledPath);
                throw new Error(`Skill "${metadata.name}" already exists (disabled)`);
            } catch (error: unknown) {
                if ((error as NodeJS.ErrnoException).code !== "ENOENT") {
                    throw error;
                }
            }

            const tempDir = path.join(this.skillsDir, `.temp-${skillId}-${Date.now()}`);
            await fs.mkdir(tempDir, { recursive: true });
            zip.extractAllTo(tempDir, true);

            const tempEntries = await fs.readdir(tempDir, { withFileTypes: true });
            let actualContentDir = tempDir;

            if (tempEntries.length === 1 && tempEntries[0].isDirectory()) {
                actualContentDir = path.join(tempDir, tempEntries[0].name);
            }

            const skillMdPath = path.join(actualContentDir, SKILL_MD_FILE);
            try {
                await fs.access(skillMdPath);
            } catch {
                await fs.rm(tempDir, { recursive: true, force: true });
                throw new Error("SKILL.md not found in extracted package");
            }

            const targetPath = path.join(this.skillsDir, skillId);

            if (actualContentDir !== tempDir) {
                await fs.mkdir(targetPath, { recursive: true });
                const contentEntries = await fs.readdir(actualContentDir, { withFileTypes: true });
                for (const entry of contentEntries) {
                    const srcPath = path.join(actualContentDir, entry.name);
                    const dstPath = path.join(targetPath, entry.name);
                    await fs.rename(srcPath, dstPath);
                }
                await fs.rm(tempDir, { recursive: true, force: true });
            } else {
                await fs.rename(tempDir, targetPath);
            }

            metadata.id = skillId;

            const skill: SkillConfig = {
                metadata,
                enabled: true,
                fileSize: buffer.length,
                uploadedAt: Date.now(),
            };

            return skill;
        } catch (error) {
            console.error("Failed to upload skill:", error);
            throw error;
        }
    }

    private async parseSkillMarkdownFromContent(content: string): Promise<SkillMetadata> {
        return this.parseSkillMarkdownFromContentSync(content);
    }

    private parseSkillMarkdownFromContentSync(content: string): SkillMetadata {
        let metadata: Partial<SkillMetadata> = {
            name: "Unknown Skill",
            description: "No description available",
        };

        const frontmatterMatch = content.match(/^---\r?\n([\s\S]*?)\r?\n---/);
        if (frontmatterMatch) {
            try {
                const yamlContent = yaml.load(frontmatterMatch[1]) as Record<string, unknown>;
                metadata = {
                    name: typeof yamlContent.name === "string" ? yamlContent.name : metadata.name,
                    description:
                        typeof yamlContent.description === "string"
                            ? yamlContent.description
                            : metadata.description,
                    author: typeof yamlContent.author === "string" ? yamlContent.author : undefined,
                    version:
                        typeof yamlContent.version === "string" ? yamlContent.version : undefined,
                    category:
                        typeof yamlContent.category === "string" ? yamlContent.category : undefined,
                    requires: Array.isArray(yamlContent.requires)
                        ? (yamlContent.requires as string[])
                        : undefined,
                    keywords: Array.isArray(yamlContent.keywords)
                        ? (yamlContent.keywords as string[])
                        : undefined,
                };
            } catch (error) {
                console.warn("Failed to parse YAML frontmatter:", error);
            }
        }

        if (!metadata.description) {
            const contentWithoutFrontmatter = content.replace(
                /^---\r?\n[\s\S]*?\r?\n---\r?\n?/,
                "",
            );
            const firstParagraph = contentWithoutFrontmatter.split(/\r?\n\r?\n/)[0];
            if (firstParagraph && firstParagraph.trim()) {
                metadata.description = firstParagraph.trim();
            }
        }

        return metadata as SkillMetadata;
    }

    private sanitizeSkillId(name: string): string {
        return name
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "-")
            .replace(/^-|-$/g, "")
            .substring(0, 50);
    }

    async toggleSkill(id: string, enabled: boolean): Promise<SkillConfig> {
        try {
            await this.initialize();

            const enabledPath = path.join(this.skillsDir, id);
            const disabledPath = path.join(this.skillsDisabledDir, id);
            let skill: SkillConfig | null = null;

            try {
                await fs.access(enabledPath);
                const skillMdPath = path.join(enabledPath, SKILL_MD_FILE);
                const metadata = await this.parseSkillMarkdown(skillMdPath);
                metadata.id = id;
                const stats = await fs.stat(enabledPath);
                skill = {
                    metadata,
                    enabled: true,
                    uploadedAt: stats.mtimeMs,
                };
            } catch (error) {
                console.log(error);
            }

            if (!skill) {
                try {
                    await fs.access(disabledPath);
                    const skillMdPath = path.join(disabledPath, SKILL_MD_FILE);
                    const metadata = await this.parseSkillMarkdown(skillMdPath);
                    metadata.id = id;
                    const stats = await fs.stat(disabledPath);
                    skill = {
                        metadata,
                        enabled: false,
                        uploadedAt: stats.mtimeMs,
                    };
                } catch (error) {
                    console.log(error);
                }
            }

            if (!skill) {
                throw new Error(`Skill "${id}" not found`);
            }

            if (enabled && !skill.enabled) {
                await fs.rename(disabledPath, enabledPath);
            } else if (!enabled && skill.enabled) {
                await fs.rename(enabledPath, disabledPath);
            }

            return {
                ...skill,
                enabled,
            };
        } catch (error) {
            console.error("Failed to toggle skill:", error);
            throw error;
        }
    }

    async deleteSkill(id: string): Promise<void> {
        try {
            await this.initialize();

            const enabledPath = path.join(this.skillsDir, id);
            const disabledPath = path.join(this.skillsDisabledDir, id);

            let deleted = false;

            try {
                await fs.access(enabledPath);
                await fs.rm(enabledPath, { recursive: true, force: true });
                try {
                    await fs.access(enabledPath);
                    throw new Error(`Failed to delete ${enabledPath}, directory still exists`);
                } catch (error) {
                    console.log(error);
                }
                deleted = true;
            } catch (error) {
                if ((error as NodeJS.ErrnoException).code !== "ENOENT") {
                    throw error;
                }
            }

            if (!deleted) {
                try {
                    await fs.access(disabledPath);
                    await fs.rm(disabledPath, { recursive: true, force: true });
                    try {
                        await fs.access(disabledPath);
                        throw new Error(`Failed to delete ${disabledPath}, directory still exists`);
                    } catch {}
                    deleted = true;
                } catch (error) {
                    if ((error as NodeJS.ErrnoException).code !== "ENOENT") {
                        throw error;
                    }
                }
            }

            if (!deleted) {
                throw new Error(`Skill "${id}" not found`);
            }

            const config = await this.loadBuiltInSkillsConfig();
            const skillConfig = config.skills.find((s) => s.id === id);

            if (skillConfig) {
                skillConfig.userDeleted = true;
                await this.saveBuiltInSkillsConfig(config);
                console.log(`[SkillsService] Marked built-in skill ${id} as deleted`);
            }
        } catch (error) {
            console.error("Failed to delete skill:", error);
            throw error;
        }
    }

    async getSkillContent(id: string): Promise<SkillContent> {
        await this.initialize();

        const enabledPath = path.join(this.skillsDir, id);
        const disabledPath = path.join(this.skillsDisabledDir, id);

        let skillPath: string;
        try {
            await fs.access(enabledPath);
            skillPath = enabledPath;
        } catch {
            try {
                await fs.access(disabledPath);
                skillPath = disabledPath;
            } catch {
                throw new Error(`Skill "${id}" not found`);
            }
        }

        const skillMdPath = path.join(skillPath, SKILL_MD_FILE);
        try {
            await fs.access(skillMdPath);
        } catch {
            throw new Error(`SKILL.md not found for skill "${id}"`);
        }

        const fullContent = await fs.readFile(skillMdPath, "utf-8");
        const frontmatterRegex = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?([\s\S]*)$/;
        const match = fullContent.match(frontmatterRegex);

        let name = "";
        let description = "";
        let content = fullContent;

        if (match) {
            const yamlContent = match[1];
            content = match[2] || "";

            const lines = yamlContent.split(/\r?\n/);
            for (const line of lines) {
                const colonIndex = line.indexOf(":");
                if (colonIndex > 0) {
                    const key = line.slice(0, colonIndex).trim();
                    const value = line.slice(colonIndex + 1).trim();

                    if (key === "name") {
                        name = value;
                    } else if (key === "description") {
                        description = value;
                    }
                }
            }
        }

        return {
            id,
            name,
            description,
            content,
        };
    }

    async updateSkill(
        id: string,
        name: string,
        description: string,
        content: string,
    ): Promise<SkillConfig> {
        await this.initialize();

        const enabledPath = path.join(this.skillsDir, id);
        const disabledPath = path.join(this.skillsDisabledDir, id);
        let skillPath: string;
        let enabled: boolean;
        try {
            await fs.access(enabledPath);
            skillPath = enabledPath;
            enabled = true;
        } catch {
            try {
                await fs.access(disabledPath);
                skillPath = disabledPath;
                enabled = false;
            } catch {
                throw new Error(`Skill "${id}" not found`);
            }
        }

        const config = await this.loadBuiltInSkillsConfig();
        const builtInSkillIndex = config.skills.findIndex((s) => s.id === id);
        const isBuiltIn = builtInSkillIndex !== -1;
        const newId = isBuiltIn ? id : this.sanitizeSkillId(name);
        const idChanged = newId !== id;

        if (idChanged) {
            const newSkillPath = enabled
                ? path.join(this.skillsDir, newId)
                : path.join(this.skillsDisabledDir, newId);

            try {
                await fs.access(newSkillPath);
                throw new Error(`A skill with ID "${newId}" already exists`);
            } catch (error) {
                if ((error as NodeJS.ErrnoException).code !== "ENOENT") {
                    throw error;
                }
            }

            await fs.rename(skillPath, newSkillPath);
            skillPath = newSkillPath;
        }

        const skillMdPath = path.join(skillPath, SKILL_MD_FILE);

        const fullContent = `---
name: ${name}
description: ${description}
---

${content}`;

        await fs.writeFile(skillMdPath, fullContent, "utf-8");
        const stats = await fs.stat(skillPath);
        const metadata = await this.parseSkillMarkdown(skillMdPath);
        metadata.id = newId;

        if (isBuiltIn) {
            const builtInSkill = config.skills[builtInSkillIndex];
            builtInSkill.userModified = true;
            builtInSkill.lastSyncTime = Date.now();
            await this.saveBuiltInSkillsConfig(config);
        }

        return {
            metadata,
            enabled,
            uploadedAt: stats.mtimeMs,
        };
    }

    getSkillsDir(): string {
        return this.skillsDir;
    }

    async fetchClaudeCliSkills(): Promise<Array<{ name: string; description: string }>> {
        console.log("[SkillsService] fetchClaudeCliSkills called");

        // Check cache first
        const now = Date.now();
        if (this.cliSkillsCache && now - this.cliSkillsCacheTime < this.CLI_SKILLS_CACHE_TTL) {
            console.log(
                "[SkillsService] Returning cached CLI skills, age:",
                Math.round((now - this.cliSkillsCacheTime) / 1000),
                "seconds",
            );
            return this.cliSkillsCache;
        }

        console.log("[SkillsService] Cache miss or expired, fetching from CLI...");

        const prompt = `List all available slash commands as a JSON array of strings.

Example output:
["update-config", "debug", "simplify", "loop"]

Output ONLY the JSON array, no markdown code blocks, no explanation.`;

        const config = vscode.workspace.getConfiguration("claudeCodeGui");
        const wslEnabled = config.get<boolean>("wsl.enabled", DEFAULT_WSL_CONFIG.ENABLED);
        const wslDistro = config.get<string>("wsl.distro", DEFAULT_WSL_CONFIG.DISTRO);
        const nodePath = config.get<string>("wsl.nodePath", DEFAULT_WSL_CONFIG.NODE_PATH);
        const claudePath = config.get<string>("wsl.claudePath", DEFAULT_WSL_CONFIG.CLAUDE_PATH);

        console.log("[SkillsService] WSL config:", { wslEnabled, wslDistro, nodePath, claudePath });

        return new Promise((resolve, reject) => {
            let claudeProcess: cp.ChildProcess;
            const timeout = 60000; // 60 seconds timeout

            // Start CLI with stream-json output
            const args = [
                "--output-format",
                "stream-json",
                "--input-format",
                "stream-json",
                "--verbose",
                "--dangerously-skip-permissions",
            ];

            console.log("[SkillsService] Claude CLI args:", args.join(" "));

            if (wslEnabled) {
                const wslCommand = `"${nodePath}" --no-warnings --enable-source-maps "${claudePath}" ${args.join(" ")}`;
                console.log("[SkillsService] WSL command:", wslCommand);
                claudeProcess = cp.spawn("wsl", ["-d", wslDistro, "bash", "-ic", wslCommand], {
                    cwd: this.workspaceRoot,
                    stdio: ["pipe", "pipe", "pipe"],
                    env: {
                        ...process.env,
                        FORCE_COLOR: "0",
                        NO_COLOR: "1",
                    },
                });
            } else {
                console.log("[SkillsService] Spawning claude directly (non-WSL)");
                claudeProcess = cp.spawn("claude", args, {
                    shell: process.platform === "win32",
                    cwd: this.workspaceRoot,
                    stdio: ["pipe", "pipe", "pipe"],
                    env: {
                        ...process.env,
                        FORCE_COLOR: "0",
                        NO_COLOR: "1",
                    },
                });
            }

            let stdout = "";
            let stderr = "";

            const timeoutId = setTimeout(() => {
                console.error("[SkillsService] Claude CLI timeout after", timeout, "ms");
                claudeProcess.kill();
                reject(new Error("Claude CLI timeout"));
            }, timeout);

            // Send the prompt to get slash commands
            if (claudeProcess.stdin) {
                const userMessage = {
                    type: "user",
                    session_id: "",
                    message: {
                        role: "user",
                        content: [{ type: "text", text: prompt }],
                    },
                    parent_tool_use_id: null,
                };
                const messageStr = JSON.stringify(userMessage) + "\n";
                console.log("[SkillsService] Sending prompt to CLI...");
                claudeProcess.stdin.write(messageStr);
                claudeProcess.stdin.end();
            } else {
                console.error("[SkillsService] stdin is not available!");
            }

            if (claudeProcess.stdout) {
                claudeProcess.stdout.on("data", (data: Buffer) => {
                    const chunk = data.toString();
                    console.log("[SkillsService] stdout chunk:", chunk.substring(0, 200));
                    stdout += chunk;
                });
            } else {
                console.error("[SkillsService] stdout is not available!");
            }

            if (claudeProcess.stderr) {
                claudeProcess.stderr.on("data", (data: Buffer) => {
                    const chunk = data.toString();
                    console.log("[SkillsService] stderr chunk:", chunk.substring(0, 200));
                    stderr += chunk;
                });
            } else {
                console.error("[SkillsService] stderr is not available!");
            }

            claudeProcess.on("close", (code: number) => {
                console.log("[SkillsService] Process closed with code:", code);
                console.log("[SkillsService] Total stdout length:", stdout.length);
                clearTimeout(timeoutId);

                try {
                    // Parse stream-json format
                    const lines = stdout.split("\n");
                    console.log("[SkillsService] Total lines from stdout:", lines.length);

                    // Log all message types for debugging
                    const messageTypes = new Set<string>();
                    for (const line of lines) {
                        const trimmed = line.trim();
                        if (!trimmed) continue;
                        try {
                            const parsed = JSON.parse(trimmed);
                            if (parsed.type) {
                                messageTypes.add(parsed.type);
                            }
                        } catch {}
                    }
                    console.log("[SkillsService] Found message types:", Array.from(messageTypes));

                    // Collect content from result and assistant messages
                    let resultContent = "";

                    for (const line of lines) {
                        const trimmed = line.trim();
                        if (!trimmed) continue;

                        try {
                            const parsed = JSON.parse(trimmed);

                            // Get result content
                            if (parsed.type === "result" && parsed.result !== undefined) {
                                resultContent = parsed.result;
                                console.log(
                                    "[SkillsService] Found result, length:",
                                    parsed.result.length,
                                );
                            }

                            // Get assistant text content
                            if (parsed.type === "assistant" && parsed.message?.content) {
                                for (const block of parsed.message.content) {
                                    if (block.type === "text" && block.text) {
                                        resultContent = block.text;
                                        console.log(
                                            "[SkillsService] Found assistant text, length:",
                                            block.text.length,
                                        );
                                    }
                                }
                            }
                        } catch {
                            // Skip invalid JSON lines
                        }
                    }

                    if (!resultContent) {
                        console.warn("[SkillsService] No content found in CLI output");
                        console.warn(
                            "[SkillsService] Raw output preview:",
                            stdout.substring(0, 1000),
                        );
                        resolve([]);
                        return;
                    }

                    console.log(
                        "[SkillsService] Content preview:",
                        resultContent.substring(0, 500),
                    );

                    // Try to parse as JSON array directly
                    let slashCommands: string[] = [];
                    try {
                        const parsed = JSON.parse(resultContent);
                        if (Array.isArray(parsed)) {
                            slashCommands = parsed.filter(
                                (item): item is string => typeof item === "string",
                            );
                        }
                    } catch {
                        // Try to extract JSON array from content
                        const arrayMatch = resultContent.match(/\[[\s\S]*?\]/);
                        if (arrayMatch) {
                            try {
                                const parsed = JSON.parse(arrayMatch[0]);
                                if (Array.isArray(parsed)) {
                                    slashCommands = parsed.filter(
                                        (item): item is string => typeof item === "string",
                                    );
                                }
                            } catch (e) {
                                console.warn("[SkillsService] Failed to parse extracted array:", e);
                            }
                        }
                    }

                    if (slashCommands.length === 0) {
                        console.warn("[SkillsService] No slash commands found in response");
                        console.warn("[SkillsService] Content:", resultContent);
                        resolve([]);
                        return;
                    }

                    console.log("[SkillsService] Found slash commands:", slashCommands.length);

                    // Convert to skills format
                    const skills = slashCommands.map((name: string) => ({
                        name,
                        description: "",
                    }));

                    // Update cache
                    this.cliSkillsCache = skills;
                    this.cliSkillsCacheTime = Date.now();
                    console.log(
                        "[SkillsService] CLI skills cache updated with",
                        skills.length,
                        "skills",
                    );

                    resolve(skills);
                } catch (parseError) {
                    console.error("[SkillsService] Failed to parse CLI output:", parseError);
                    console.error("[SkillsService] Raw output preview:", stdout.substring(0, 2000));
                    reject(new Error("Failed to parse CLI response"));
                }
            });

            claudeProcess.on("error", (error: Error) => {
                clearTimeout(timeoutId);
                console.error("[SkillsService] Failed to spawn Claude CLI:", error);
                reject(error);
            });
        });
    }

    // Note: No resources to dispose for this service
}
