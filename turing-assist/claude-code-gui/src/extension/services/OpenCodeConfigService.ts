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
 * OpenCode 配置文件结构
 */
export interface OpenCodeConfig {
    mcp?: Record<string, OpenCodeMCPServerConfig>;
    model?: string;
    small_model?: string;
    default_agent?: string;
    instructions?: string[];
    autoupdate?: boolean;
    provider?: Record<string, unknown>;
    permission?: Record<string, unknown>;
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
 * 合并两个配置（项目配置覆盖全局配置）
 */
function mergeConfigs(
    global: OpenCodeConfig | undefined,
    project: OpenCodeConfig | undefined,
): OpenCodeConfig {
    const merged: OpenCodeConfig = { ...global };

    if (!project) {
        return merged;
    }

    // 合并 MCP 配置
    if (project.mcp) {
        merged.mcp = {
            ...merged.mcp,
            ...project.mcp,
        };
    }

    // 项目级配置覆盖全局配置
    if (project.model !== undefined) merged.model = project.model;
    if (project.small_model !== undefined) merged.small_model = project.small_model;
    if (project.default_agent !== undefined) merged.default_agent = project.default_agent;
    if (project.instructions !== undefined) merged.instructions = project.instructions;
    if (project.autoupdate !== undefined) merged.autoupdate = project.autoupdate;
    if (project.provider !== undefined) merged.provider = project.provider;
    if (project.permission !== undefined) merged.permission = project.permission;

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
    private _watchers: FSWatcher[] = [];
    private _onDidChangeConfig = new vscode.EventEmitter<MCPConfigChangeEvent>();

    /**
     * 配置变更事件
     */
    public readonly onDidChangeConfig = this._onDidChangeConfig.event;

    constructor(
        private readonly _context: vscode.ExtensionContext,
        private readonly _projectRoot?: string,
    ) {
        this._globalConfigPath = getGlobalConfigPath();
        this._projectConfigPath = _projectRoot
            ? getProjectConfigPath(_projectRoot)
            : undefined;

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
        console.log("[OpenCodeConfigService] 更新项目配置路径:", this._projectConfigPath);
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
