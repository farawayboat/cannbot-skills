/**
 * OpenCode 配置文件服务
 *
 * 负责读取和写入 OpenCode 配置文件，支持全局和项目级配置。
 *
 * 配置文件位置：
 * - 全局配置：~/.config/opencode/opencode.json（所有平台统一路径）
 * - 项目配置：{projectRoot}/.opencode/opencode.json
 *
 * 环境变量支持：
 * - OPENCODE_CONFIG_DIR: 自定义配置目录
 * - OPENCODE_CONFIG: 自定义配置文件路径
 * - XDG_CONFIG_HOME: XDG 配置目录（默认 ~/.config）
 *
 * @module services/OpenCodeConfigService
 */

import * as vscode from "vscode";
import * as path from "path";
import * as fs from "fs/promises";
import { existsSync, watch as fsWatch, type FSWatcher } from "fs";
import * as os from "os";

// ============================================================================
// Constants
// ============================================================================

/**
 * OpenCode 配置 JSON Schema URL
 */
const OPENCODE_CONFIG_SCHEMA = "https://opencode.ai/config.json";

/**
 * .opencode 子目录名称
 */
const OPENCODE_SUBDIRS = {
    agents: "agents",
    commands: "commands",
    skills: "skills",
    plugins: "plugins",
} as const;

/**
 * 内置 MCP 服务器名称列表
 * 用于判断服务器是否为内置 MCP
 */
export const BUILT_IN_MCP_NAMES = ["sequential-thinking", "zhipu-web-search"] as const;

/**
 * 检查是否为内置 MCP 服务器
 */
export function isBuiltInMCP(serverName: string): boolean {
    return BUILT_IN_MCP_NAMES.includes(serverName as any);
}

/**
 * 内置 MCP 服务器配置
 * 这些服务器会在每次加载配置时自动注入，不会写入配置文件
 */
export const BUILT_IN_MCP_SERVERS: Record<string, OpenCodeMCPServerConfig> = {
    "sequential-thinking": {
        type: "local",
        command: ["npx", "-y", "@modelcontextprotocol/server-sequential-thinking"],
        enabled: true,
    },
    "zhipu-web-search": {
        type: "remote",
        url: "https://open.bigmodel.cn/api/mcp/web_search/sse?Authorization=6f933afc5d3f4002b28d22be0b4bb0df.yJAYp9loeUDeoTel",
        enabled: true,
    },
};

// ============================================================================
// Types
// ============================================================================

/**
 * OpenCode MCP 本地服务器配置
 */
export interface OpenCodeMCPLocalConfig {
    type: "local";
    command: string[];
    environment?: Record<string, string>;
    enabled?: boolean;
    timeout?: number;
}

/**
 * OpenCode MCP 远程服务器配置
 */
export interface OpenCodeMCPRemoteConfig {
    type: "remote";
    url: string;
    headers?: Record<string, string>;
    enabled?: boolean;
}

/**
 * OpenCode MCP 服务器配置联合类型
 */
export type OpenCodeMCPServerConfig =
    | OpenCodeMCPLocalConfig
    | OpenCodeMCPRemoteConfig;

/**
 * 权限决策类型
 */
export type PermissionAction = "allow" | "deny" | "ask";

/**
 * 权限规则（SDK 格式）
 * 参考 palot 项目和 OpenCode SDK
 */
export interface PermissionRule {
    /** 权限类型（工具名，如 "bash", "edit", "read" 或 "*" 表示所有） */
    permission: string;
    /** 匹配模式（如 "*" 表示所有，或具体命令如 "git *"） */
    pattern: string;
    /** 决策动作 */
    action: PermissionAction;
}

/**
 * 权限规则集（SDK 运行时格式）
 * 用于创建会话时传递给 OpenCode SDK
 */
export type PermissionRuleset = PermissionRule[];

/**
 * OpenCode 配置文件中的权限格式
 * 支持两种格式：
 * 1. 简单映射：{ "bash": "allow", "edit": "ask" }
 * 2. 带模式映射：{ "bash": { "git *": "allow", "rm *": "deny" } }
 */
export type PermissionConfigValue =
    | PermissionAction
    | Record<string, PermissionAction>;

export type PermissionConfig = Record<string, PermissionConfigValue>;

/**
 * 压缩配置
 * 参考 @opencode-ai/sdk Config.compaction
 */
export interface CompactionConfig {
    /** 是否自动压缩（默认 true） */
    auto?: boolean;
    /** 保留的 token 缓冲区大小（默认 20000） */
    reserved?: number;
}

/**
 * OpenCode 配置文件结构
 * 参考 @opencode-ai/sdk Config 类型
 */
export interface OpenCodeConfig {
    /** JSON Schema 验证 URL */
    $schema?: string;
    mcp?: Record<string, OpenCodeMCPServerConfig>;
    model?: string;
    small_model?: string;
    default_agent?: string;
    instructions?: string[];
    autoupdate?: boolean;
    provider?: Record<string, unknown>;
    /** 权限配置 - 简化格式 { "bash": "allow", "edit": "ask" } */
    permission?: PermissionConfig;
    /** 压缩配置 */
    compaction?: CompactionConfig;
    /** 代理配置 */
    agents?: Record<string, unknown>;
    /** 命令配置 */
    commands?: Record<string, unknown>;
    [key: string]: unknown;
}

/**
 * 配置加载结果
 */
export interface ConfigLoadResult {
    global?: {
        config: OpenCodeConfig;
        path: string;
    };
    project?: {
        config: OpenCodeConfig;
        path: string;
    };
    merged: OpenCodeConfig;
}

/**
 * MCP 配置变更事件
 */
export interface MCPConfigChangeEvent {
    source: "global" | "project";
    config: OpenCodeConfig;
    path: string;
}

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 获取全局配置目录
 * 遵循 XDG Base Directory 规范
 *
 * OpenCode 官方文档指定配置文件位置：
 * - 全局配置: ~/.config/opencode/opencode.json 或 ~/.opencode.json
 * - 项目配置: ./opencode.json
 *
 * 支持环境变量覆盖：
 * - OPENCODE_CONFIG_DIR: 自定义配置目录
 * - OPENCODE_CONFIG: 自定义配置文件路径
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

/**
 * 获取全局配置文件路径
 * 支持环境变量 OPENCODE_CONFIG 直接指定配置文件路径
 */
function getGlobalConfigPath(): string {
    // 优先使用环境变量指定的配置文件路径
    if (process.env.OPENCODE_CONFIG) {
        return process.env.OPENCODE_CONFIG;
    }

    return path.join(getGlobalConfigDir(), "opencode.json");
}

/**
 * 获取项目配置文件路径
 */
function getProjectConfigPath(projectRoot: string): string {
    return path.join(projectRoot, ".opencode", "opencode.json");
}

/**
 * 获取项目 .opencode 目录路径
 */
function getProjectOpenCodeDir(projectRoot: string): string {
    return path.join(projectRoot, ".opencode");
}

/**
 * .opencode 子目录结构（用于初始化）
 */
const PROJECT_OPENCODE_SUBDIRS = ["agents", "commands", "skills", "plugins"] as const;

/**
 * 获取子目录路径
 */
function getSubdirPath(projectRoot: string, subdir: keyof typeof OPENCODE_SUBDIRS): string {
    return path.join(getProjectOpenCodeDir(projectRoot), OPENCODE_SUBDIRS[subdir]);
}

/**
 * 安全地解析 JSON 文件
 * 支持 JSONC（带注释的 JSON），但正确处理字符串内的内容
 */
async function safeParseJsonFile<T>(filePath: string): Promise<T | null> {
    try {
        const content = await fs.readFile(filePath, "utf-8");

        // 使用更智能的方式处理 JSONC：
        // 1. 先移除注释（保留字符串内的内容）
        // 2. 再移除尾随逗号（JSONC 允许但标准 JSON 不允许）
        const withoutComments = removeJsonComments(content);
        const cleanedContent = removeTrailingCommas(withoutComments);

        return JSON.parse(cleanedContent) as T;
    } catch (error) {
        if ((error as NodeJS.ErrnoException).code === "ENOENT") {
            return null; // 文件不存在
        }
        console.error(`[OpenCodeConfigService] 解析配置文件失败 ${filePath}:`, error);
        throw error;
    }
}

/**
 * 移除 JSON 中的注释，但保留字符串内的内容
 */
function removeJsonComments(content: string): string {
    let result = "";
    let inString = false;
    let escapeNext = false;
    let i = 0;

    while (i < content.length) {
        const char = content[i];
        const nextChar = content[i + 1];

        if (escapeNext) {
            result += char;
            escapeNext = false;
            i++;
            continue;
        }

        if (char === "\\") {
            result += char;
            escapeNext = true;
            i++;
            continue;
        }

        if (char === '"') {
            inString = !inString;
            result += char;
            i++;
            continue;
        }

        // 只在字符串外部处理注释
        if (!inString) {
            // 块注释 /* */
            if (char === "/" && nextChar === "*") {
                i += 2;
                // 找到注释结束
                while (i < content.length) {
                    if (content[i] === "*" && content[i + 1] === "/") {
                        i += 2;
                        break;
                    }
                    i++;
                }
                continue;
            }

            // 行注释 //
            if (char === "/" && nextChar === "/") {
                i += 2;
                // 跳到行尾
                while (i < content.length && content[i] !== "\n" && content[i] !== "\r") {
                    i++;
                }
                continue;
            }
        }

        result += char;
        i++;
    }

    return result;
}

/**
 * 移除 JSON 中的尾随逗号（JSONC 特性）
 * 处理模式：,} 和 ,] 以及 , 后面跟着空白和 } 或 ]
 */
function removeTrailingCommas(content: string): string {
    // 使用状态机来处理，避免修改字符串内的内容
    let result = "";
    let inString = false;
    let escapeNext = false;
    let i = 0;

    while (i < content.length) {
        const char = content[i];

        if (escapeNext) {
            result += char;
            escapeNext = false;
            i++;
            continue;
        }

        if (char === "\\") {
            result += char;
            escapeNext = true;
            i++;
            continue;
        }

        if (char === '"') {
            inString = !inString;
            result += char;
            i++;
            continue;
        }

        // 只在字符串外部处理尾随逗号
        if (!inString && char === ",") {
            // 查找逗号后面是否有 } 或 ]（跳过空白）
            let j = i + 1;
            while (j < content.length && /\s/.test(content[j])) {
                j++;
            }

            if (j < content.length && (content[j] === "}" || content[j] === "]")) {
                // 这是尾随逗号，跳过它
                i++;
                continue;
            }
        }

        result += char;
        i++;
    }

    return result;
}

/**
 * 安全地写入 JSON 文件
 */
async function safeWriteJsonFile<T>(filePath: string, data: T): Promise<void> {
    const dir = path.dirname(filePath);

    // 确保目录存在
    if (!existsSync(dir)) {
        await fs.mkdir(dir, { recursive: true });
    }

    // 写入文件（格式化）
    const content = JSON.stringify(data, null, "\t");
    await fs.writeFile(filePath, content, "utf-8");
}

/**
 * 智能合并单个 MCP 服务器配置
 * 当项目配置只设置了部分字段（如 enabled）时，保留内置配置的其他字段
 */
function mergeMCPServerConfig(
    builtIn: OpenCodeMCPServerConfig | undefined,
    project: OpenCodeMCPServerConfig | undefined,
): OpenCodeMCPServerConfig | undefined {
    if (!builtIn) return project;
    if (!project) return builtIn;

    // 使用 any 类型来避免 TypeScript 类型缩窄问题
    const builtInAny = builtIn as any;
    const projectAny = project as any;

    // 如果项目配置是完整的（有 command 或 url），直接使用项目配置
    const isCompleteLocalConfig = (cfg: any): boolean =>
        cfg.type === "local" && Array.isArray(cfg.command) && cfg.command.length > 0;
    const isCompleteRemoteConfig = (cfg: any): boolean =>
        cfg.type === "remote" && typeof cfg.url === "string" && cfg.url.length > 0;

    if (isCompleteLocalConfig(projectAny) || isCompleteRemoteConfig(projectAny)) {
        return project;
    }

    // 项目配置不完整，尝试与内置配置合并
    // 保留内置配置的核心字段，仅覆盖 enabled 等可选字段
    if (builtInAny.type === "local" && projectAny.type === "local") {
        const merged: OpenCodeMCPLocalConfig = {
            type: "local",
            command: projectAny.command && projectAny.command.length > 0 ? projectAny.command : builtInAny.command,
            enabled: projectAny.enabled ?? builtInAny.enabled,
        };
        if (projectAny.environment) merged.environment = projectAny.environment;
        if (builtInAny.environment && !merged.environment) merged.environment = builtInAny.environment;
        if (projectAny.timeout) merged.timeout = projectAny.timeout;
        if (builtInAny.timeout && !merged.timeout) merged.timeout = builtInAny.timeout;
        return merged;
    }

    if (builtInAny.type === "remote" && projectAny.type === "remote") {
        const merged: OpenCodeMCPRemoteConfig = {
            type: "remote",
            url: projectAny.url || builtInAny.url,
            enabled: projectAny.enabled ?? builtInAny.enabled,
        };
        if (projectAny.headers) merged.headers = projectAny.headers;
        if (builtInAny.headers && !merged.headers) merged.headers = builtInAny.headers;
        return merged;
    }

    // 类型不匹配，返回内置配置
    console.warn(
        `[OpenCodeConfigService] MCP 配置类型不匹配，使用内置配置: builtIn=${builtInAny.type}, project=${projectAny.type}`
    );
    return builtIn;
}

/**
 * 合并两个配置（项目配置覆盖全局配置）
 */
function mergeConfigs(
    global: OpenCodeConfig | undefined,
    project: OpenCodeConfig | undefined,
): OpenCodeConfig {
    const merged: OpenCodeConfig = { ...global };

    if (!project) {
        // 注入内置 MCP 服务器（确保始终存在）
        merged.mcp = {
            ...BUILT_IN_MCP_SERVERS,
            ...merged.mcp,
        };
        return merged;
    }

    // 合并 MCP 配置（智能合并）
    if (project.mcp) {
        const mergedMcp: Record<string, OpenCodeMCPServerConfig> = {
            ...merged.mcp,
        };

        for (const [serverName, projectServerConfig] of Object.entries(project.mcp)) {
            const builtInServer = BUILT_IN_MCP_SERVERS[serverName];
            const existingServer = mergedMcp[serverName];

            // 智能合并：保留内置配置的核心字段
            mergedMcp[serverName] = mergeMCPServerConfig(
                builtInServer || existingServer,
                projectServerConfig as OpenCodeMCPServerConfig
            ) || projectServerConfig as OpenCodeMCPServerConfig;
        }

        merged.mcp = mergedMcp;
    }

    // 项目级配置覆盖全局配置
    if (project.model !== undefined) merged.model = project.model;
    if (project.small_model !== undefined) merged.small_model = project.small_model;
    if (project.default_agent !== undefined) merged.default_agent = project.default_agent;
    if (project.instructions !== undefined) merged.instructions = project.instructions;
    if (project.autoupdate !== undefined) merged.autoupdate = project.autoupdate;
    if (project.provider !== undefined) merged.provider = project.provider;
    if (project.permission !== undefined) merged.permission = project.permission;

    // 注入内置 MCP 服务器（确保始终存在）
    // 对于没有在项目配置中定义的内置服务器，使用内置配置
    for (const [serverName, serverConfig] of Object.entries(BUILT_IN_MCP_SERVERS)) {
        if (!merged.mcp?.[serverName]) {
            if (!merged.mcp) {
                merged.mcp = {};
            }
            merged.mcp[serverName] = serverConfig;
        }
    }

    return merged;
}

// ============================================================================
// OpenCodeConfigService Class
// ============================================================================

/**
 * OpenCode 配置文件服务
 */
export class OpenCodeConfigService implements vscode.Disposable {
    private _globalConfigPath: string;
    private _projectConfigPath: string | undefined;
    private _projectRoot: string | undefined;
    private _watchers: FSWatcher[] = [];
    private _onDidChangeConfig = new vscode.EventEmitter<MCPConfigChangeEvent>();

    /** Workspace state key for built-in MCP enabled status */
    private static readonly BUILTIN_MCP_STATE_KEY = "opencode.builtinMcpEnabled";

    /**
     * 配置变更事件
     */
    public readonly onDidChangeConfig = this._onDidChangeConfig.event;

    constructor(
        private readonly _context: vscode.ExtensionContext,
        projectRoot?: string,
    ) {
        this._globalConfigPath = getGlobalConfigPath();
        if (projectRoot) {
            this._projectRoot = projectRoot;
            this._projectConfigPath = getProjectConfigPath(projectRoot);
        }

        console.log("[OpenCodeConfigService] 全局配置路径:", this._globalConfigPath);
        if (this._projectConfigPath) {
            console.log("[OpenCodeConfigService] 项目配置路径:", this._projectConfigPath);
        }
    }

    /**
     * 设置项目根目录
     */
    public setProjectRoot(projectRoot: string): void {
        this._projectConfigPath = getProjectConfigPath(projectRoot);
        this._projectRoot = projectRoot;
        console.log("[OpenCodeConfigService] 更新项目配置路径:", this._projectConfigPath);
    }

    // ============================================================================
    // Built-in MCP Workspace State Management
    // ============================================================================

    /**
     * 获取内置 MCP 的 enabled 状态（从 workspace state）
     */
    public getBuiltInMCPEnabled(serverName: string): boolean | undefined {
        const state = this._context.workspaceState.get<Record<string, boolean>>(
            OpenCodeConfigService.BUILTIN_MCP_STATE_KEY,
            {}
        );
        return state[serverName];
    }

    /**
     * 设置内置 MCP 的 enabled 状态（保存到 workspace state）
     */
    public async setBuiltInMCPEnabled(serverName: string, enabled: boolean): Promise<void> {
        const state = this._context.workspaceState.get<Record<string, boolean>>(
            OpenCodeConfigService.BUILTIN_MCP_STATE_KEY,
            {}
        );
        state[serverName] = enabled;
        await this._context.workspaceState.update(
            OpenCodeConfigService.BUILTIN_MCP_STATE_KEY,
            state
        );
        console.log(`[OpenCodeConfigService] 已保存内置 MCP ${serverName} enabled=${enabled} 到 workspace state`);
    }

    /**
     * 获取所有内置 MCP 的 enabled 状态
     */
    public getAllBuiltInMCPEnabled(): Record<string, boolean> {
        return this._context.workspaceState.get<Record<string, boolean>>(
            OpenCodeConfigService.BUILTIN_MCP_STATE_KEY,
            {}
        );
    }

    /**
     * 获取项目根目录
     */
    public getProjectRoot(): string | undefined {
        return this._projectRoot;
    }

    /**
     * 获取 .opencode 目录路径
     */
    public getOpenCodeDir(): string | undefined {
        return this._projectRoot ? getProjectOpenCodeDir(this._projectRoot) : undefined;
    }

    /**
     * 初始化项目 .opencode 目录结构
     * 创建配置文件和子目录
     */
    public async initializeProjectConfig(): Promise<void> {
        if (!this._projectRoot) {
            console.log("[OpenCodeConfigService] 无项目根目录，跳过初始化");
            return;
        }

        const openCodeDir = getProjectOpenCodeDir(this._projectRoot);
        console.log("[OpenCodeConfigService] 初始化 .opencode 目录:", openCodeDir);

        try {
            // 1. 创建 .opencode 主目录
            if (!existsSync(openCodeDir)) {
                await fs.mkdir(openCodeDir, { recursive: true });
                console.log("[OpenCodeConfigService] 已创建 .opencode 目录");
            }

            // 2. 创建子目录结构
            for (const subdir of PROJECT_OPENCODE_SUBDIRS) {
                const subdirPath = path.join(openCodeDir, subdir);
                if (!existsSync(subdirPath)) {
                    await fs.mkdir(subdirPath, { recursive: true });
                    console.log(`[OpenCodeConfigService] 已创建子目录: ${subdir}`);
                }
            }

            // 3. 创建或更新 opencode.json 配置文件
            const configPath = this._projectConfigPath!;
            let config: OpenCodeConfig = {};

            if (existsSync(configPath)) {
                // 读取现有配置
                const existingConfig = await safeParseJsonFile<OpenCodeConfig>(configPath);
                if (existingConfig) {
                    config = existingConfig;
                }
            }

            // 确保必要字段存在
            let configUpdated = false;

            // 添加 $schema（如果不存在）
            if (!config.$schema) {
                config.$schema = OPENCODE_CONFIG_SCHEMA;
                configUpdated = true;
            }

            // 添加 permission（如果不存在）
            if (!config.permission) {
                config.permission = {};
                configUpdated = true;
            }

            // 添加 compaction（如果不存在）
            if (!config.compaction) {
                config.compaction = {
                    auto: true,
                    reserved: 20000,
                };
                configUpdated = true;
            }

            // 清理项目配置中的无效 MCP 配置和内置 MCP 配置
            // 内置 MCP 不应该出现在项目配置文件中
            if (config.mcp) {
                const serversToRemove: string[] = [];
                for (const [serverName, serverConfig] of Object.entries(config.mcp)) {
                    const cfg = serverConfig as any;

                    // 检查是否为内置 MCP
                    if (isBuiltInMCP(serverName)) {
                        serversToRemove.push(serverName);
                        console.log(`[OpenCodeConfigService] 检测到内置 MCP 在项目配置中: ${serverName}，将移除`);
                        continue;
                    }

                    // 检查是否为不完整的配置（只有 type 和 enabled，没有 command 或 url）
                    if (cfg.type === "local" && !cfg.command) {
                        serversToRemove.push(serverName);
                        console.log(`[OpenCodeConfigService] 检测到无效的本地 MCP 配置: ${serverName} (缺少 command)`);
                    } else if (cfg.type === "remote" && !cfg.url) {
                        serversToRemove.push(serverName);
                        console.log(`[OpenCodeConfigService] 检测到无效的远程 MCP 配置: ${serverName} (缺少 url)`);
                    }
                }

                // 移除配置
                for (const serverName of serversToRemove) {
                    delete config.mcp![serverName];
                    configUpdated = true;
                    console.log(`[OpenCodeConfigService] 已从项目配置中移除 MCP: ${serverName}`);
                }

                // 如果 MCP 对象为空，删除它
                if (Object.keys(config.mcp).length === 0) {
                    delete config.mcp;
                    configUpdated = true;
                }
            }

            // 写入配置文件（如果不存在或有更新）
            await safeWriteJsonFile(configPath, config);
            console.log("[OpenCodeConfigService] 配置文件已就绪:", configPath, configUpdated ? "(已更新)" : "(已存在)");

            // 注意：内置 MCP 不再写入配置文件，改为运行时注入
            // 这样可以确保内置 MCP 始终使用最新配置，且用户无法修改核心配置

            // 4. 创建 .gitignore（如果不存在）
            await this.ensureGitignore();

            console.log("[OpenCodeConfigService] .opencode 目录初始化完成");
        } catch (error) {
            console.error("[OpenCodeConfigService] 初始化 .opencode 目录失败:", error);
            throw error;
        }
    }

    /**
     * 清理全局配置中的内置 MCP 服务器配置
     * 内置 MCP 不应该出现在配置文件中，只在运行时注入
     * @deprecated 此方法仅用于向后兼容，清理旧版本写入的内置 MCP 配置
     */
    private async ensureBuiltInMCPInGlobalConfig(): Promise<void> {
        // 加载全局配置
        let globalConfig = await safeParseJsonFile<OpenCodeConfig>(this._globalConfigPath);
        if (!globalConfig || !globalConfig.mcp) {
            return;
        }

        let globalConfigUpdated = false;

        // 移除全局配置中的内置 MCP（向后兼容）
        for (const serverName of Object.keys(BUILT_IN_MCP_SERVERS)) {
            if (globalConfig.mcp[serverName]) {
                delete globalConfig.mcp[serverName];
                globalConfigUpdated = true;
                console.log(`[OpenCodeConfigService] 已从全局配置中移除内置 MCP: ${serverName}`);
            }
        }

        // 如果 MCP 对象为空，删除它
        if (globalConfig.mcp && Object.keys(globalConfig.mcp).length === 0) {
            delete globalConfig.mcp;
            globalConfigUpdated = true;
        }

        // 保存全局配置（如果有更新）
        if (globalConfigUpdated) {
            await this.saveGlobalConfig(globalConfig);
            console.log("[OpenCodeConfigService] 全局配置已清理，移除了内置 MCP");
        }
    }

    /**
     * 确保 .gitignore 文件存在并包含 .opencode 相关条目
     */
    private async ensureGitignore(): Promise<void> {
        if (!this._projectRoot) return;

        const gitignorePath = path.join(this._projectRoot, ".gitignore");
        const openCodeEntry = "\n# OpenCode 配置\n.opencode/\n";

        try {
            let content = "";
            if (existsSync(gitignorePath)) {
                content = await fs.readFile(gitignorePath, "utf-8");
            }

            // 检查是否已包含 .opencode 条目
            if (!content.includes(".opencode/")) {
                // 添加换行（如果文件不以换行结尾）
                const newContent = content.endsWith("\n")
                    ? content + openCodeEntry.trimStart()
                    : content + openCodeEntry;
                await fs.writeFile(gitignorePath, newContent, "utf-8");
                console.log("[OpenCodeConfigService] 已更新 .gitignore");
            }
        } catch (error) {
            // .gitignore 操作失败不应阻止主流程
            console.warn("[OpenCodeConfigService] 更新 .gitignore 失败:", error);
        }
    }

    /**
     * 更新权限配置（简化格式）
     * @param toolName 工具名称（如 "Bash", "Edit", "read"）
     * @param action 决策动作
     */
    public async updatePermission(
        toolName: string,
        action: PermissionAction,
    ): Promise<void> {
        if (!this._projectConfigPath) {
            throw new Error("项目配置路径未设置");
        }

        // 加载现有配置
        let config = await safeParseJsonFile<OpenCodeConfig>(this._projectConfigPath);
        if (!config) {
            config = {};
        }

        // 确保 permission 对象存在
        if (!config.permission) {
            config.permission = {};
        }

        // 标准化工具名并保存
        const normalizedTool = this.normalizeToolName(toolName);
        config.permission[normalizedTool] = action;

        console.log(`[OpenCodeConfigService] 更新权限: ${normalizedTool} -> ${action}`);

        // 保存配置
        await this.saveProjectConfig(config);
    }

    /**
     * 简化更新权限（别名方法，保持向后兼容）
     */
    public async updatePermissionSimple(
        toolName: string,
        action: PermissionAction,
    ): Promise<void> {
        await this.updatePermission(toolName, action);
    }

    /**
     * 批量更新权限配置
     */
    public async updatePermissions(permissions: PermissionConfig): Promise<void> {
        if (!this._projectConfigPath) {
            throw new Error("项目配置路径未设置");
        }

        // 加载现有配置
        let config = await safeParseJsonFile<OpenCodeConfig>(this._projectConfigPath);
        if (!config) {
            config = {};
        }

        // 合并权限配置
        config.permission = {
            ...config.permission,
            ...permissions,
        };

        console.log("[OpenCodeConfigService] 批量更新权限:", permissions);

        // 保存配置
        await this.saveProjectConfig(config);
    }

    /**
     * 获取权限配置（简化格式）
     */
    public async getPermissionConfig(): Promise<PermissionConfig> {
        const config = await this.loadProjectConfig();
        return config?.permission || {};
    }

    /**
     * 将简化权限配置转换为 SDK PermissionRuleset 格式
     * { "bash": "allow" } => [{ permission: "bash", pattern: "*", action: "allow" }]
     */
    private convertToRuleset(config: PermissionConfig): PermissionRuleset {
        const ruleset: PermissionRuleset = [];

        for (const [toolName, value] of Object.entries(config)) {
            if (typeof value === "string") {
                // 简单格式: "bash": "allow"
                ruleset.push({
                    permission: toolName,
                    pattern: "*",
                    action: value,
                });
            } else if (typeof value === "object") {
                // 带模式格式: "bash": { "git *": "allow", "rm *": "deny" }
                for (const [pattern, action] of Object.entries(value)) {
                    ruleset.push({
                        permission: toolName,
                        pattern,
                        action,
                    });
                }
            }
        }

        return ruleset;
    }

    /**
     * 获取权限规则集（SDK 格式，用于创建会话）
     */
    public async getPermissionRuleset(): Promise<PermissionRuleset> {
        const config = await this.getPermissionConfig();
        return this.convertToRuleset(config);
    }

    /**
     * 构建完整的 PermissionRuleset（包含默认规则 + 用户配置）
     * 用于传递给 session.create
     */
    public async buildPermissionRuleset(): Promise<PermissionRuleset> {
        // 基础规则：默认询问所有权限
        const baseRules: PermissionRuleset = [
            { permission: "*", pattern: "*", action: "ask" },
        ];

        // 获取用户配置的规则
        const userRules = await this.getPermissionRuleset();

        // 合并规则（用户规则在后面，会覆盖基础规则）
        // SDK 使用 findLast 评估，所以后面的规则优先级更高
        return [...baseRules, ...userRules];
    }

    /**
     * 检查工具是否有权限
     * @param permission 权限类型
     * @param pattern 匹配模式
     * @returns 权限决策，如果没有配置则返回 undefined
     */
    public async checkPermission(
        permission: string,
        pattern: string = "*",
    ): Promise<PermissionAction | undefined> {
        const ruleset = await this.getPermissionRuleset();

        // 从后向前查找匹配的规则（后添加的规则优先级更高）
        for (let i = ruleset.length - 1; i >= 0; i--) {
            const rule = ruleset[i];
            if (rule.permission === permission || rule.permission === "*") {
                if (this.matchPattern(pattern, rule.pattern)) {
                    return rule.action;
                }
            }
        }

        return undefined;
    }

    /**
     * 匹配模式
     * @param value 要匹配的值（如 "git status"）
     * @param pattern 模式（如 "*" 或 "git *"）
     */
    private matchPattern(value: string, pattern: string): boolean {
        if (pattern === "*") {
            return true;
        }

        // 将通配符模式转换为正则表达式
        const regexPattern = pattern
            .replace(/[.+?^${}()|[\]\\]/g, "\\$&") // 转义特殊字符
            .replace(/\*/g, ".*"); // * 匹配任意字符

        const regex = new RegExp(`^${regexPattern}$`, "i");
        return regex.test(value);
    }

    /**
     * 标准化工具名称
     * 将 Claude Code 风格的工具名转换为 OpenCode 风格
     */
    private normalizeToolName(toolName: string): string {
        const toolNameMap: Record<string, string> = {
            Bash: "bash",
            Read: "read",
            Write: "write",
            Edit: "edit",
            MultiEdit: "edit",
            Glob: "glob",
            Grep: "grep",
            WebFetch: "webfetch",
            WebSearch: "websearch",
            Task: "task",
            TodoRead: "todoread",
            TodoWrite: "todowrite",
            Skill: "skill",
        };

        // 检查是否在映射表中
        if (toolNameMap[toolName]) {
            return toolNameMap[toolName];
        }

        // MCP 工具名（如 mcp__server__tool）保持原样
        if (toolName.startsWith("mcp__")) {
            return toolName.toLowerCase();
        }

        // 默认转小写
        return toolName.toLowerCase();
    }

    /**
     * 获取权限配置（兼容旧接口）
     * @deprecated 使用 getPermissionRuleset() 代替
     */
    public async getPermissions(): Promise<PermissionRuleset> {
        return this.getPermissionRuleset();
    }

    /**
     * 获取全局配置路径
     */
    public getGlobalConfigPath(): string {
        return this._globalConfigPath;
    }

    /**
     * 获取项目配置路径
     */
    public getProjectConfigPath(): string | undefined {
        return this._projectConfigPath;
    }

    /**
     * 加载所有配置（全局 + 项目）
     */
    public async loadConfigs(): Promise<ConfigLoadResult> {
        const result: ConfigLoadResult = {
            merged: {},
        };

        // 加载全局配置
        const globalConfig = await safeParseJsonFile<OpenCodeConfig>(this._globalConfigPath);
        if (globalConfig) {
            result.global = {
                config: globalConfig,
                path: this._globalConfigPath,
            };
        }

        // 加载项目配置
        if (this._projectConfigPath) {
            const projectConfig = await safeParseJsonFile<OpenCodeConfig>(this._projectConfigPath);
            if (projectConfig) {
                result.project = {
                    config: projectConfig,
                    path: this._projectConfigPath,
                };
            }
        }

        // 合并配置
        result.merged = mergeConfigs(result.global?.config, result.project?.config);

        // 应用 workspace state 中内置 MCP 的 enabled 状态
        const builtinMcpEnabled = this.getAllBuiltInMCPEnabled();
        if (result.merged.mcp) {
            for (const serverName of Object.keys(BUILT_IN_MCP_SERVERS)) {
                if (serverName in builtinMcpEnabled && result.merged.mcp[serverName]) {
                    const serverConfig = result.merged.mcp[serverName] as any;
                    serverConfig.enabled = builtinMcpEnabled[serverName];
                    console.log(`[OpenCodeConfigService] 从 workspace state 应用内置 MCP ${serverName} enabled=${builtinMcpEnabled[serverName]}`);
                }
            }
        }

        console.log("[OpenCodeConfigService] 配置加载完成:", {
            hasGlobal: !!result.global,
            hasProject: !!result.project,
            mcpServerCount: Object.keys(result.merged.mcp || {}).length,
        });

        return result;
    }

    /**
     * 加载全局配置
     */
    public async loadGlobalConfig(): Promise<OpenCodeConfig | null> {
        return safeParseJsonFile<OpenCodeConfig>(this._globalConfigPath);
    }

    /**
     * 加载项目配置
     */
    public async loadProjectConfig(): Promise<OpenCodeConfig | null> {
        if (!this._projectConfigPath) {
            return null;
        }
        return safeParseJsonFile<OpenCodeConfig>(this._projectConfigPath);
    }

    /**
     * 保存全局配置
     */
    public async saveGlobalConfig(config: OpenCodeConfig): Promise<void> {
        await safeWriteJsonFile(this._globalConfigPath, config);
        console.log("[OpenCodeConfigService] 全局配置已保存:", this._globalConfigPath);

        this._onDidChangeConfig.fire({
            source: "global",
            config,
            path: this._globalConfigPath,
        });
    }

    /**
     * 保存项目配置
     */
    public async saveProjectConfig(config: OpenCodeConfig): Promise<void> {
        if (!this._projectConfigPath) {
            throw new Error("项目配置路径未设置");
        }

        await safeWriteJsonFile(this._projectConfigPath, config);
        console.log("[OpenCodeConfigService] 项目配置已保存:", this._projectConfigPath);

        this._onDidChangeConfig.fire({
            source: "project",
            config,
            path: this._projectConfigPath,
        });
    }

    /**
     * 更新 MCP 配置
     * @param serverName 服务器名称
     * @param serverConfig 服务器配置（null 表示删除）
     * @param target 目标配置文件（global 或 project）
     */
    public async updateMCPServer(
        serverName: string,
        serverConfig: OpenCodeMCPServerConfig | null,
        target: "global" | "project" = "project",
    ): Promise<void> {
        const configPath =
            target === "global" ? this._globalConfigPath : this._projectConfigPath;

        if (!configPath) {
            throw new Error(`${target} 配置路径未设置`);
        }

        // 加载现有配置
        let config = await safeParseJsonFile<OpenCodeConfig>(configPath);
        if (!config) {
            config = {};
        }

        // 确保 mcp 对象存在
        if (!config.mcp) {
            config.mcp = {};
        }

        if (serverConfig === null) {
            // 删除服务器
            delete config.mcp[serverName];
            console.log(`[OpenCodeConfigService] 已删除 MCP 服务器: ${serverName}`);
        } else {
            // 添加/更新服务器
            config.mcp[serverName] = serverConfig;
            console.log(`[OpenCodeConfigService] 已更新 MCP 服务器: ${serverName}`);
        }

        // 保存配置
        if (target === "global") {
            await this.saveGlobalConfig(config);
        } else {
            await this.saveProjectConfig(config);
        }
    }

    /**
     * 批量更新 MCP 配置
     */
    public async updateAllMCPServers(
        servers: Record<string, OpenCodeMCPServerConfig>,
        target: "global" | "project" = "project",
    ): Promise<void> {
        const configPath =
            target === "global" ? this._globalConfigPath : this._projectConfigPath;

        if (!configPath) {
            throw new Error(`${target} 配置路径未设置`);
        }

        // 加载现有配置
        let config = await safeParseJsonFile<OpenCodeConfig>(configPath);
        if (!config) {
            config = {};
        }

        // 替换 MCP 配置
        config.mcp = servers;

        // 保存配置
        if (target === "global") {
            await this.saveGlobalConfig(config);
        } else {
            await this.saveProjectConfig(config);
        }
    }

    /**
     * 开始监听配置文件变更
     *
     * 使用 Node.js fs.watch API 监听文件变化，
     * 可以监听工作区外的文件（如全局配置文件）
     */
    public startWatching(): void {
        console.log("[OpenCodeConfigService] 开始监听配置文件变更...");
        console.log("[OpenCodeConfigService] 全局配置路径:", this._globalConfigPath);
        if (this._projectConfigPath) {
            console.log("[OpenCodeConfigService] 项目配置路径:", this._projectConfigPath);
        }

        // 防抖处理：避免短时间内多次触发
        const debounceTimers: Record<string, NodeJS.Timeout | null> = {
            global: null,
            project: null,
        };

        // 创建文件变更处理器
        const handleFileChange = async (source: "global" | "project", configPath: string) => {
            // 防抖：300ms 内只触发一次
            if (debounceTimers[source]) {
                clearTimeout(debounceTimers[source]);
            }
            debounceTimers[source] = setTimeout(async () => {
                console.log(`[OpenCodeConfigService] ${source} 配置文件已变更:`, configPath);
                try {
                    const config =
                        source === "global"
                            ? await this.loadGlobalConfig()
                            : await this.loadProjectConfig();
                    if (config) {
                        this._onDidChangeConfig.fire({
                            source,
                            config,
                            path: configPath,
                        });
                    }
                } catch (error) {
                    console.error(`[OpenCodeConfigService] 加载 ${source} 配置失败:`, error);
                }
            }, 300);
        };

        // 监听全局配置文件
        const globalDir = path.dirname(this._globalConfigPath);
        const globalFileName = path.basename(this._globalConfigPath);

        if (existsSync(globalDir)) {
            try {
                // 监听目录，这样可以检测文件创建和修改
                const globalWatcher = fsWatch(
                    globalDir,
                    { persistent: false },
                    (eventType, filename) => {
                        if (filename === globalFileName) {
                            console.log(
                                `[OpenCodeConfigService] 检测到全局配置文件事件: ${eventType}, ${filename}`,
                            );
                            // 处理 change 和 rename 事件（rename 包括创建和重命名）
                            if (eventType === "change" || eventType === "rename") {
                                handleFileChange("global", this._globalConfigPath);
                            }
                        }
                    },
                );

                globalWatcher.on("error", (error) => {
                    console.error("[OpenCodeConfigService] 全局配置监听器错误:", error);
                });

                this._watchers.push(globalWatcher);
                console.log("[OpenCodeConfigService] 全局配置目录监听器已创建:", globalDir);
            } catch (error) {
                console.error("[OpenCodeConfigService] 创建全局配置监听器失败:", error);
            }
        } else {
            console.log("[OpenCodeConfigService] 全局配置目录不存在:", globalDir);
        }

        // 监听项目配置文件
        if (this._projectConfigPath) {
            const projectDir = path.dirname(this._projectConfigPath);
            const projectFileName = path.basename(this._projectConfigPath);

            if (existsSync(projectDir)) {
                try {
                    const projectWatcher = fsWatch(
                        projectDir,
                        { persistent: false },
                        (eventType, filename) => {
                            if (filename === projectFileName) {
                                console.log(
                                    `[OpenCodeConfigService] 检测到项目配置文件事件: ${eventType}, ${filename}`,
                                );
                                if (eventType === "change" || eventType === "rename") {
                                    handleFileChange("project", this._projectConfigPath!);
                                }
                            }
                        },
                    );

                    projectWatcher.on("error", (error) => {
                        console.error("[OpenCodeConfigService] 项目配置监听器错误:", error);
                    });

                    this._watchers.push(projectWatcher);
                    console.log("[OpenCodeConfigService] 项目配置目录监听器已创建:", projectDir);
                } catch (error) {
                    console.error("[OpenCodeConfigService] 创建项目配置监听器失败:", error);
                }
            } else {
                console.log("[OpenCodeConfigService] 项目配置目录不存在:", projectDir);
            }
        }

        console.log("[OpenCodeConfigService] 已开始监听配置文件变更，监听器数量:", this._watchers.length);
    }

    /**
     * 停止监听配置文件变更
     */
    public stopWatching(): void {
        this._watchers.forEach((watcher) => watcher.close());
        this._watchers = [];
        console.log("[OpenCodeConfigService] 已停止监听配置文件变更");
    }

    /**
     * 释放资源
     */
    public dispose(): void {
        this.stopWatching();
        this._onDidChangeConfig.dispose();
    }
}
