/**
 * OpenCode MCP Store
 *
 * OpenCode 模式专用的 MCP Store，与 Claude Code 模式完全隔离。
 * 支持从 OpenCode 配置文件读取配置，并实现双向同步。
 *
 * 配置来源：
 * - 全局配置：~/.config/opencode/opencode.json
 * - 项目配置：{projectRoot}/opencode.json
 * - 合并策略：项目配置覆盖全局配置
 *
 * @module stores/opencodeMcpStore
 */

import { create } from "zustand";
import type { ToolDefinition } from "../types";

// ============================================================================
// Types
// ============================================================================

/**
 * OpenCode MCP 服务器状态
 */
export type OpenCodeMCPServerStatus =
    | "disconnected"
    | "connecting"
    | "connected"
    | "error"
    | "disabled";

/**
 * OpenCode MCP 服务器类型
 * - local: 本地进程（stdio）
 * - remote: 远程服务器（HTTP/SSE）
 */
export type OpenCodeMCPServerType = "local" | "remote";

/**
 * OpenCode MCP 本地服务器配置
 */
export interface OpenCodeMCPLocalConfig {
    type: "local";
    /** 命令数组，第一个元素是可执行文件，其余是参数 */
    command: string[];
    /** 环境变量 */
    environment?: Record<string, string>;
    /** 是否启用 */
    enabled?: boolean;
}

/**
 * OpenCode MCP 远程服务器配置
 */
export interface OpenCodeMCPRemoteConfig {
    type: "remote";
    /** 远程服务器 URL */
    url: string;
    /** 请求头 */
    headers?: Record<string, string>;
    /** 是否启用 */
    enabled?: boolean;
}

/**
 * OpenCode MCP 服务器配置联合类型
 */
export type OpenCodeMCPServerConfig =
    | OpenCodeMCPLocalConfig
    | OpenCodeMCPRemoteConfig;

/**
 * OpenCode MCP 配置文件结构
 */
export interface OpenCodeConfig {
    mcp?: Record<string, OpenCodeMCPServerConfig>;
    [key: string]: unknown;
}

/**
 * 前端使用的 MCP 服务器配置（UI 友好格式）
 */
export interface OpenCodeMCPServerUIConfig {
    /** 唯一标识符 */
    id: string;
    /** 显示名称 */
    name: string;
    /** 服务器类型 */
    type: OpenCodeMCPServerType;
    /** 命令（本地服务器） */
    command?: string;
    /** 参数（本地服务器） */
    args?: string[];
    /** 环境变量（本地服务器） */
    env?: Record<string, string>;
    /** 工作目录（本地服务器） */
    cwd?: string;
    /** URL（远程服务器） */
    url?: string;
    /** 请求头（远程服务器） */
    headers?: Record<string, string>;
    /** 是否启用 */
    enabled: boolean;
    /** 描述 */
    description?: string;
    /** 图标 */
    icon?: string;
    /** 配置来源 */
    source?: "global" | "project";
}

/**
 * OpenCode MCP 服务器运行时状态
 */
export interface OpenCodeMCPServerState {
    /** 服务器配置 */
    config: OpenCodeMCPServerUIConfig;
    /** 当前状态 */
    status: OpenCodeMCPServerStatus;
    /** 错误信息 */
    error?: string;
    /** 可用工具 */
    tools: ToolDefinition[];
    /** 最后连接时间 */
    lastConnected?: number;
    /** 重试次数 */
    retryCount: number;
}

/**
 * OpenCode MCP Store 状态
 */
export interface OpenCodeMCPState {
    /** 所有 MCP 服务器 */
    servers: OpenCodeMCPServerState[];
    /** 当前选中的服务器 ID */
    selectedServerId: string | null;
    /** 是否正在加载配置 */
    isLoading: boolean;
    /** 配置加载错误 */
    loadError?: string;
    /** 最后同步时间 */
    lastSyncTime?: number;
}

/**
 * OpenCode MCP Store 操作
 */
export interface OpenCodeMCPActions {
    // === 服务器管理 ===
    /** 添加服务器 */
    addServer: (config: OpenCodeMCPServerUIConfig) => void;
    /** 更新服务器 */
    updateServer: (id: string, updates: Partial<OpenCodeMCPServerUIConfig>) => void;
    /** 删除服务器 */
    deleteServer: (id: string) => void;
    /** 切换服务器启用状态 */
    toggleServer: (id: string) => void;

    // === 状态管理 ===
    /** 设置服务器状态 */
    setServerStatus: (id: string, status: OpenCodeMCPServerStatus, error?: string) => void;
    /** 设置服务器工具 */
    setServerTools: (id: string, tools: ToolDefinition[]) => void;
    /** 设置选中服务器 */
    setSelectedServer: (id: string | null) => void;

    // === 查询 ===
    /** 获取服务器 */
    getServerById: (id: string) => OpenCodeMCPServerState | undefined;
    /** 获取所有启用的服务器 */
    getEnabledServers: () => OpenCodeMCPServerState[];
    /** 获取所有已连接的服务器 */
    getConnectedServers: () => OpenCodeMCPServerState[];

    // === 重试管理 ===
    /** 增加重试次数 */
    incrementRetryCount: (id: string) => void;
    /** 重置重试次数 */
    resetRetryCount: (id: string) => void;
    /** 更新最后连接时间 */
    updateLastConnected: (id: string) => void;

    // === 批量操作 ===
    /** 重置所有服务器 */
    resetAllServers: () => void;
    /** 从配置导入服务器（用于从配置文件加载） */
    importFromConfig: (config: OpenCodeConfig, source: "global" | "project") => void;
    /** 导入服务器列表（用于从后端状态同步） */
    importServers: (servers: Partial<OpenCodeMCPServerUIConfig>[]) => void;
    /** 导出为 OpenCode 配置格式（用于写入配置文件） */
    exportToConfig: () => OpenCodeConfig;
    /** 设置加载状态 */
    setLoading: (loading: boolean, error?: string) => void;
    /** 更新同步时间 */
    updateSyncTime: () => void;
}

export type OpenCodeMCPStore = OpenCodeMCPState & OpenCodeMCPActions;

// ============================================================================
// Initial State
// ============================================================================

const initialState: OpenCodeMCPState = {
    servers: [],
    selectedServerId: null,
    isLoading: false,
    loadError: undefined,
    lastSyncTime: undefined,
};

// ============================================================================
// Helpers
// ============================================================================

/**
 * 从 OpenCode 配置格式转换为 UI 格式
 */
const convertToUIConfig = (
    name: string,
    config: OpenCodeMCPServerConfig,
    source: "global" | "project",
): OpenCodeMCPServerUIConfig => {
    const base: OpenCodeMCPServerUIConfig = {
        id: name,
        name,
        type: config.type,
        enabled: config.enabled !== false,
        source,
    };

    if (config.type === "local") {
        const [command, ...args] = config.command || [];
        return {
            ...base,
            command,
            args: args.length > 0 ? args : undefined,
            env: config.environment,
        };
    } else {
        return {
            ...base,
            url: config.url,
            headers: config.headers,
        };
    }
};

/**
 * 从 UI 格式转换为 OpenCode 配置格式
 */
const convertToConfig = (
    uiConfig: OpenCodeMCPServerUIConfig,
): OpenCodeMCPServerConfig => {
    if (uiConfig.type === "local") {
        const command: string[] = [];
        if (uiConfig.command) {
            command.push(uiConfig.command);
        }
        if (uiConfig.args && uiConfig.args.length > 0) {
            command.push(...uiConfig.args);
        }

        const config: OpenCodeMCPLocalConfig = {
            type: "local",
            command,
            enabled: uiConfig.enabled,
        };
        if (uiConfig.env && Object.keys(uiConfig.env).length > 0) {
            config.environment = uiConfig.env;
        }
        return config;
    } else {
        const config: OpenCodeMCPRemoteConfig = {
            type: "remote",
            url: uiConfig.url || "",
            enabled: uiConfig.enabled,
        };
        if (uiConfig.headers && Object.keys(uiConfig.headers).length > 0) {
            config.headers = uiConfig.headers;
        }
        return config;
    }
};

/**
 * 创建服务器状态
 */
const createServerState = (
    config: OpenCodeMCPServerUIConfig,
): OpenCodeMCPServerState => ({
    config,
    status: config.enabled ? "disconnected" : "disabled",
    tools: [],
    retryCount: 0,
});

// ============================================================================
// Store
// ============================================================================

/**
 * OpenCode MCP Store
 *
 * 注意：此 store 不使用 persist 中间件，因为配置需要从
 * OpenCode 配置文件加载，而不是从 localStorage。
 */
export const useOpenCodeMCPStore = create<OpenCodeMCPStore>()((set, get) => ({
    ...initialState,

    // === 服务器管理 ===

    addServer: (config) =>
        set((state) => {
            // 检查是否已存在
            if (state.servers.some((s) => s.config.id === config.id)) {
                console.warn(`[OpenCodeMCPStore] 服务器 ${config.id} 已存在`);
                return state;
            }
            return {
                servers: [...state.servers, createServerState(config)],
            };
        }),

    updateServer: (id, updates) =>
        set((state) => ({
            servers: state.servers.map((server) =>
                server.config.id === id
                    ? {
                          ...server,
                          config: { ...server.config, ...updates },
                      }
                    : server,
            ),
        })),

    deleteServer: (id) =>
        set((state) => ({
            servers: state.servers.filter((server) => server.config.id !== id),
            selectedServerId:
                state.selectedServerId === id ? null : state.selectedServerId,
        })),

    toggleServer: (id) =>
        set((state) => ({
            servers: state.servers.map((server) =>
                server.config.id === id
                    ? {
                          ...server,
                          config: {
                              ...server.config,
                              enabled: !server.config.enabled,
                          },
                          status: server.config.enabled ? "disabled" : "disconnected",
                      }
                    : server,
            ),
        })),

    // === 状态管理 ===

    setServerStatus: (id, status, error) =>
        set((state) => ({
            servers: state.servers.map((server) =>
                server.config.id === id ? { ...server, status, error } : server,
            ),
        })),

    setServerTools: (id, tools) =>
        set((state) => ({
            servers: state.servers.map((server) =>
                server.config.id === id ? { ...server, tools } : server,
            ),
        })),

    setSelectedServer: (id) => set({ selectedServerId: id }),

    // === 查询 ===

    getServerById: (id) => {
        const state = get();
        return state.servers.find((server) => server.config.id === id);
    },

    getEnabledServers: () => {
        const state = get();
        return state.servers.filter((server) => server.config.enabled);
    },

    getConnectedServers: () => {
        const state = get();
        return state.servers.filter((server) => server.status === "connected");
    },

    // === 重试管理 ===

    incrementRetryCount: (id) =>
        set((state) => ({
            servers: state.servers.map((server) =>
                server.config.id === id
                    ? { ...server, retryCount: server.retryCount + 1 }
                    : server,
            ),
        })),

    resetRetryCount: (id) =>
        set((state) => ({
            servers: state.servers.map((server) =>
                server.config.id === id ? { ...server, retryCount: 0 } : server,
            ),
        })),

    updateLastConnected: (id) =>
        set((state) => ({
            servers: state.servers.map((server) =>
                server.config.id === id
                    ? { ...server, lastConnected: Date.now() }
                    : server,
            ),
        })),

    // === 批量操作 ===

    resetAllServers: () =>
        set((state) => ({
            servers: state.servers.map((server) => ({
                ...server,
                status: server.config.enabled ? "disconnected" : "disabled",
                error: undefined,
                tools: [],
                retryCount: 0,
            })),
        })),

    importFromConfig: (config, source) =>
        set((state) => {
            console.log("[OpenCodeMCPStore] importFromConfig 被调用, source:", source);
            const mcp = config.mcp;
            if (!mcp || typeof mcp !== "object") {
                console.log("[OpenCodeMCPStore] 没有有效的 MCP 配置");
                return state;
            }

            console.log("[OpenCodeMCPStore] MCP 配置条目:", Object.keys(mcp));

            // 创建新服务器的 Map
            const newServersMap = new Map<string, OpenCodeMCPServerState>();

            // 如果是项目配置，保留全局配置的服务器
            if (source === "project") {
                state.servers
                    .filter((s) => s.config.source === "global")
                    .forEach((s) => newServersMap.set(s.config.id, s));
            } else {
                // 全局配置：清空现有全局配置，保留项目配置
                state.servers
                    .filter((s) => s.config.source === "project")
                    .forEach((s) => newServersMap.set(s.config.id, s));
            }

            // 添加/更新配置中的服务器
            Object.entries(mcp).forEach(([name, serverConfig]) => {
                if (!serverConfig || typeof serverConfig !== "object") {
                    console.log(`[OpenCodeMCPStore] 跳过无效配置: ${name}`);
                    return;
                }

                console.log(`[OpenCodeMCPStore] 处理 MCP 服务器: ${name}`, serverConfig);
                const uiConfig = convertToUIConfig(name, serverConfig as OpenCodeMCPServerConfig, source);
                const existingServer = state.servers.find((s) => s.config.id === name);

                if (existingServer) {
                    // 更新现有服务器，保留运行时状态
                    console.log(`[OpenCodeMCPStore] 更新现有服务器: ${name}`);
                    newServersMap.set(name, {
                        ...existingServer,
                        config: uiConfig,
                    });
                } else {
                    console.log(`[OpenCodeMCPStore] 创建新服务器: ${name}`);
                    newServersMap.set(name, createServerState(uiConfig));
                }
            });

            const newServers = Array.from(newServersMap.values());
            console.log("[OpenCodeMCPStore] 导入后服务器数量:", newServers.length);

            return {
                servers: newServers,
            };
        }),

    exportToConfig: () => {
        const state = get();
        const mcp: Record<string, OpenCodeMCPServerConfig> = {};

        state.servers.forEach((server) => {
            mcp[server.config.name] = convertToConfig(server.config);
        });

        return { mcp };
    },

    importServers: (serverConfigs) =>
        set((state) => {
            const newServersMap = new Map<string, OpenCodeMCPServerState>();

            // 只保留传入的服务器配置中存在的现有服务器
            // 这样可以正确处理删除的情况：不在传入配置中的服务器会被移除
            const incomingIds = new Set(serverConfigs.map((c) => c.id).filter(Boolean));
            state.servers.forEach((s) => {
                // 只保留在传入配置中存在的服务器
                if (incomingIds.has(s.config.id)) {
                    newServersMap.set(s.config.id, s);
                }
            });

            // 更新或添加传入的服务器
            serverConfigs.forEach((config) => {
                if (!config.id) return;

                const existing = newServersMap.get(config.id);
                if (existing) {
                    // 更新现有服务器
                    newServersMap.set(config.id, {
                        ...existing,
                        config: {
                            ...existing.config,
                            ...config,
                        },
                    });
                } else {
                    // 添加新服务器（仅使用传入的配置）
                    const fullConfig: OpenCodeMCPServerUIConfig = {
                        id: config.id,
                        name: config.name || config.id,
                        type: config.type || "local",
                        enabled: config.enabled ?? true,
                        ...config,
                    };
                    newServersMap.set(config.id, createServerState(fullConfig));
                }
            });

            return {
                servers: Array.from(newServersMap.values()),
            };
        }),

    setLoading: (loading, error) =>
        set({
            isLoading: loading,
            loadError: error,
        }),

    updateSyncTime: () => set({ lastSyncTime: Date.now() }),
}));

// ============================================================================
// Selectors
// ============================================================================

/**
 * 选择所有服务器
 */
export const selectOpenCodeServers = (state: OpenCodeMCPStore) => state.servers;

/**
 * 选择启用的服务器
 */
export const selectOpenCodeEnabledServers = (state: OpenCodeMCPStore) =>
    state.servers.filter((s) => s.config.enabled);

/**
 * 选择已连接的服务器
 */
export const selectOpenCodeConnectedServers = (state: OpenCodeMCPStore) =>
    state.servers.filter((s) => s.status === "connected");

/**
 * 选择选中的服务器
 */
export const selectOpenCodeSelectedServer = (state: OpenCodeMCPStore) =>
    state.servers.find((s) => s.config.id === state.selectedServerId);

/**
 * 选择服务器（通过 ID）
 */
export const selectOpenCodeServerById = (id: string) => (state: OpenCodeMCPStore) =>
    state.servers.find((s) => s.config.id === id);

/**
 * 选择所有可用工具
 */
export const selectOpenCodeAllTools = (state: OpenCodeMCPStore) =>
    state.servers.filter((s) => s.status === "connected").flatMap((s) => s.tools);

/**
 * 选择服务器统计
 */
export const selectOpenCodeServerCount = (state: OpenCodeMCPStore) => ({
    total: state.servers.length,
    enabled: state.servers.filter((s) => s.config.enabled).length,
    connected: state.servers.filter((s) => s.status === "connected").length,
    global: state.servers.filter((s) => s.config.source === "global").length,
    project: state.servers.filter((s) => s.config.source === "project").length,
});

/**
 * 选择有错误的服务器
 */
export const selectOpenCodeServersWithErrors = (state: OpenCodeMCPStore) =>
    state.servers.filter((s) => s.status === "error");
