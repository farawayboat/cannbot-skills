/**
 * OpenCode Store
 *
 * Manages the OpenCode mode state including sessions, messages,
 * connection status, and OpenCode-specific features.
 *
 * @module stores/opencodeStore
 */

import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
import { useShallow } from "zustand/react/shallow";
import {
    OpenCodeSessionInfo,
    OpenCodeSessionStatus,
    OpenCodeMessage,
    OpenCodeConnectionStatus,
    OpenCodeProvidersData,
    OpenCodeModelRef,
    OpenCodeAgentConfig,
    OpenCodeConfigData,
    OpenCodeVcsData,
    OpenCodeDisplayMode,
} from "../../shared/types/session";

// ============================================================================
// Workspace Types (Phase 5: Multi-Workspace)
// ============================================================================

/**
 * 工作区信息（来自 VS Code workspaceFolders）
 */
export interface WorkspaceInfo {
    /** workspace folder URI (vscode.Uri.toString()) */
    uri: string;
    /** workspace folder 显示名称 */
    name: string;
    /** workspace folder 绝对路径（realpath 归一） */
    fsPath: string;
    /** workspace 颜色标记（VS Code 分配的颜色索引 0-7） */
    colorIndex?: number;
}

// ============================================================================
// Performance Monitoring (Development Only)
// ============================================================================

const PERF_MONITOR_ENABLED = process.env.NODE_ENV === "development";
const PERF_THRESHOLD_MS = 5; // 超过 5ms 记录警告

/**
 * 性能计时器 - 用于监控 selector 性能
 */
class SelectorPerfMonitor {
    private measurements = new Map<string, { count: number; totalTime: number; maxTime: number }>();

    measure<T>(selectorName: string, fn: () => T): T {
        if (!PERF_MONITOR_ENABLED) return fn();

        const start = performance.now();
        const result = fn();
        const elapsed = performance.now() - start;

        const existing = this.measurements.get(selectorName) || { count: 0, totalTime: 0, maxTime: 0 };
        existing.count++;
        existing.totalTime += elapsed;
        existing.maxTime = Math.max(existing.maxTime, elapsed);
        this.measurements.set(selectorName, existing);

        if (elapsed > PERF_THRESHOLD_MS) {
            console.warn(`[Perf] Selector "${selectorName}" took ${elapsed.toFixed(2)}ms (avg: ${(existing.totalTime / existing.count).toFixed(2)}ms, max: ${existing.maxTime.toFixed(2)}ms)`);
        }

        return result;
    }

    getStats(): Map<string, { count: number; avgTime: number; maxTime: number }> {
        const stats = new Map<string, { count: number; avgTime: number; maxTime: number }>();
        for (const [name, data] of this.measurements) {
            stats.set(name, {
                count: data.count,
                avgTime: data.totalTime / data.count,
                maxTime: data.maxTime,
            });
        }
        return stats;
    }

    reset(): void {
        this.measurements.clear();
    }
}

export const perfMonitor = new SelectorPerfMonitor();

// ============================================================================
// Types
// ============================================================================

/**
 * OpenCode store state
 */
export interface OpenCodeState {
    /** 当前活动的会话 ID（向后兼容） */
    currentSessionId: string | null;

    // ========== Phase 2: 多 Tab 并发 ==========
    /** 已打开的 tab sessionId 列表（按打开顺序） */
    openTabs: string[];
    /** 当前激活的 tab（null 表示首页/无选中） */
    activeTabId: string | null;
    // ============================================================

    /** 所有会话信息 */
    sessions: Map<string, OpenCodeSessionInfo>;
    /** 按会话 ID 分组的消息 */
    messages: Map<string, OpenCodeMessage[]>;
    /** 连接状态 */
    connectionStatus: OpenCodeConnectionStatus;
    /** 服务器 URL */
    serverUrl: string | null;

    // ========== R4.5 M3-1：per-session 隔离字段（内部 Map） ==========
    /** 每 session 的 isProcessing 状态 */
    _isProcessingBySession: Map<string, boolean>;
    /** 每 session 的 pendingTools 列表 */
    _pendingToolsBySession: Map<string, string[]>;
    /** 每 session 的 pendingQuestions 列表 */
    _pendingQuestionsBySession: Map<string, Array<{
        id: string;
        questions: Array<{
            question: string;
            options?: Array<{ label: string; description?: string }>;
            multiple?: boolean;
            custom?: boolean;
        }>;
        toolCallId?: string;
    }>>;
    /** 每 session 的 pendingPermissions 列表 */
    _pendingPermissionsBySession: Map<string, Array<{
        id: string;
        sessionId: string;
        requestID: string;
        permissionName?: string;
        toolCallRef?: { messageID: string; callID: string };
        tool?: string;
        path?: string;
        command?: string;
        message?: string;
        suggestions?: Array<{ type: string; description: string }>;
    }>>;
    /** 每 session 的 questionRequestMap（callId -> requestId） */
    _questionRequestMapBySession: Map<string, Map<string, string>>;
    /** 每 session 的 selectedAgent */
    _selectedAgentBySession: Map<string, string | null>;
    /** 每 session 的 selectedVariant */
    _selectedVariantBySession: Map<string, string | undefined>;
    /** 每 session 的 displayMode */
    _displayModeBySession: Map<string, OpenCodeDisplayMode>;
    /** 每 session 的 agents 列表 */
    _agentsBySession: Map<string, OpenCodeAgentConfig[]>;
    /** 每 session 的 providers 数据 */
    _providersBySession: Map<string, OpenCodeProvidersData | null>;
    /** 每 session 的 selectedModel */
    _selectedModelBySession: Map<string, OpenCodeModelRef | null>;
    /** 每 session 的 vcsData */
    _vcsDataBySession: Map<string, OpenCodeVcsData | null>;
    /** 每 session 的 configData */
    _configDataBySession: Map<string, OpenCodeConfigData | null>;
    /** 每 session 的 isLoadingProviders */
    _isLoadingProvidersBySession: Map<string, boolean>;
    /** 每 session 的 isCompacting */
    _isCompactingBySession: Map<string, boolean>;
    /** 每 session 的 isAutoCompaction */
    _isAutoCompactionBySession: Map<string, boolean>;
    /** 最近使用的模型列表 */
    recentModels: OpenCodeModelRef[];
    /** 全局 agents 列表（无 session 时的回退值） */
    _globalAgents: OpenCodeAgentConfig[];
    /** 全局 providers（无 session 时的回退值） */
    _globalProviders: OpenCodeProvidersData | null;
    /** 全局 config（无 session 时的回退值） */
    _globalConfig: OpenCodeConfigData | null;
    /** 全局 vcs（无 session 时的回退值） */
    _globalVcs: OpenCodeVcsData | null;
    /** 全局 selectedAgent（无 session 时的回退值） */
    _globalSelectedAgent: string | null;
    /** 全局 selectedModel（无 session 时的回退值） */
    _globalSelectedModel: OpenCodeModelRef | null;
    /** 全局 selectedVariant（无 session 时的回退值） */
    _globalSelectedVariant: string | undefined;

    /** 临时会话（未添加到历史列表的会话） */
    pendingSession: OpenCodeSessionInfo | null;

    /** 是否已请求过会话初始化（防止组件重挂载时重复请求） */
    hasRequestedSession: boolean;

    /** 是否已发送过 connectAndCreateSession 请求（防止重复发送） */
    hasRequestedConnectAndCreateSession: boolean;

    /** 是否正在创建新会话（用于区分"新建会话"和"加载历史会话"） */
    isCreatingNewChat: boolean;

    /** 是否正在加载 providers 列表 */
    isLoadingProviders: boolean;

    // ========== 压缩状态 ==========
    /** 是否正在压缩会话 */
    isCompacting: boolean;
    /** 压缩是否为自动触发 */
    isAutoCompaction: boolean;

    // ========== 会话列表分页状态 ==========
    /** 当前加载的会话数量 */
    sessionsLimit: number;
    /** 是否还有更多会话可加载 */
    hasMoreSessions: boolean;
    /** 是否正在加载更多会话 */
    isLoadingMoreSessions: boolean;

    // ========== 消息分页状态 ==========
    /** 每个会话的消息分页状态 */
    messagesPagination: Map<string, {
        /** 是否还有更早的消息 */
        hasEarlier: boolean;
        /** 是否正在加载更早的消息 */
        isLoadingEarlier: boolean;
    }>;

    // ========== Fork 会话状态 ==========
    /** 不需要自动加载消息的会话集合（fork 后的新会话） */
    skipAutoLoadMessages: Set<string>;

    // ========== 子会话状态 ==========
    /** 子会话 -> 父会话映射（用于 Agent 实时流式输出） */
    subSessions: Map<string, string>;
    /** task 工具 callID -> 子会话 ID 映射（用于关联 Agent 和其子会话） */
    taskToSubSession: Map<string, string>;

    // ========== 输入历史记录 ==========
    /** 全局输入历史记录（最多保留 50 条，仅内存存储） */
    inputHistory: string[];

    // ========== 流式缓冲状态 ==========
    /**
     * 每会话的流式版本计数器
     * 用于触发组件重渲染（仅受影响的会话）
     * 参考 palot 的 streamingVersionFamily 实现
     */
    streamingVersions: Map<string, number>;

    // ========== R4.5 M3-3：非 active tab 的并行状态徽章 ==========
    /**
     * 每个非 active tab 的未读消息计数。
     * 当 activeTabId !== sessionId 时 addMessage 会 +1；切回该 tab 时清零。
     * 仅在内存维护，不持久化。
     */
    unreadCountBySession: Map<string, number>;
    /**
     * 最近完成的 session → 完成时间戳（epoch ms）。
     * 当 sessionIdle 到达且当前非 active tab 时记录；5 秒后由消费方/定时器清除。
     * 仅在内存维护，不持久化。
     */
    recentlyFinishedAt: Map<string, number>;

    // ========== R4.5 M3-2：pending tab 模式 ==========
    /**
     * pendingTabId → 操作模式（"team" | "skill" | "ask"）。
     * 用于在用户选择 team 前在 ChatView 中渲染嵌入式 TeamCardGrid。
     */
    pendingTabMode: Map<string, "team" | "skill" | "ask">;

    // ========== Phase 5：多工作区支持 ==========
    /** 当前 VS Code workspaceFolders 列表 */
    workspaceList: WorkspaceInfo[];
    /** 当前活跃工作区 URI（单工作区时为 workspaceList[0].uri） */
    activeWorkspaceUri: string | null;
}

/**
 * OpenCode store actions
 */
export interface OpenCodeActions {
    /** 设置当前会话 ID */
    setCurrentSessionId: (sessionId: string | null) => void;
    /** 添加已打开的 tab（去重） */
    addOpenTab: (sessionId: string) => void;
    /** 移除已打开的 tab，若当前活跃则切到最后一个 */
    removeOpenTab: (sessionId: string) => void;
    /** Phase 2: 原子关闭最后一个 tab（一次 set() 完成） */
    closeLastTab: () => void;
    /** 清除所有 tab 并回到首页（+ 号按钮用） */
    clearAllTabs: () => void;
    /** 设置当前激活的 tab */
    setActiveTabId: (sessionId: string | null) => void;
    /** 添加会话 */
    addSession: (session: OpenCodeSessionInfo) => void;
    /** 更新会话 */
    updateSession: (sessionId: string, updates: Partial<OpenCodeSessionInfo>) => void;
    /** 批量恢复 tabs（一次 set() 处理所有 binding，避免逐个更新导致 N 次 re-render） */
    batchRestoreTabs: (bindings: Array<{
        sessionId: string;
        teamName?: string;
        teamDir?: string;
        sessionDirectory?: string;
        versionChannel?: "stable" | "latest" | "user";
        createdAt?: number;
        workspaceUri?: string;
    }>, activeSessionId?: string | null) => void;
    /** 删除会话 */
    removeSession: (sessionId: string) => void;
    /** 获取当前会话信息 */
    getCurrentSession: () => OpenCodeSessionInfo | undefined;
    /** 批量更新会话状态 */
    updateSessionStatuses: (statuses: Record<string, string>) => void;
    /** 批量设置会话列表（用于加载历史会话） */
    setSessions: (sessions: OpenCodeSessionInfo[]) => void;
    /** 获取会话消息 */
    getSessionMessages: (sessionId: string) => OpenCodeMessage[];
    /** 设置会话消息（用于加载历史消息） */
    setSessionMessages: (sessionId: string, messages: OpenCodeMessage[]) => void;
    /** 添加消息 */
    addMessage: (sessionId: string, message: OpenCodeMessage) => void;
    /** 更新消息 */
    updateMessage: (sessionId: string, messageId: string, updates: Partial<OpenCodeMessage>) => void;
    /** 替换消息（用于更新 ID） */
    replaceMessage: (sessionId: string, oldMessageId: string, newMessage: OpenCodeMessage) => void;
    /** 删除消息 */
    deleteMessage: (sessionId: string, messageId: string) => void;
    /** 删除消息中的某个部分 */
    deleteMessagePart: (sessionId: string, messageId: string, partId: string) => void;
    /** 恢复已删除的消息（用于错误回滚） */
    restoreMessage: (sessionId: string, message: OpenCodeMessage, originalIndex?: number) => void;
    /** 恢复已删除的消息部分（用于错误回滚） */
    restoreMessagePart: (sessionId: string, messageId: string, part: any, originalIndex?: number) => void;
    /** 清空会话消息 */
    clearSessionMessages: (sessionId: string) => void;
    /** 批量更新消息（合并到一次 setState，用于事件批处理） */
    batchUpdateMessages: (updates: Array<{ sessionId: string; messageId: string; parts?: any[] }>) => void;
    /** 设置连接状态 */
    setConnectionStatus: (status: OpenCodeConnectionStatus) => void;
    /** 设置服务器 URL */
    setServerUrl: (url: string | null) => void;
    /** 设置处理状态 */
    setProcessing: (isProcessing: boolean, sessionId?: string) => void;
    /** 添加待处理工具 */
    addPendingTool: (toolId: string, sessionId?: string) => void;
    /** 移除待处理工具 */
    removePendingTool: (toolId: string, sessionId?: string) => void;
    /** 设置 providers 列表 */
    setProviders: (providers: OpenCodeProvidersData | null, sessionId?: string) => void;
    /** 设置选中的模型 */
    setSelectedModel: (model: OpenCodeModelRef | null, sessionId?: string) => void;
    /** 设置 question 工具的 callID -> requestID 映射 */
    setQuestionRequest: (callId: string, requestId: string, sessionId?: string) => void;
    /** 获取 question 工具的 requestID */
    getQuestionRequestId: (callId: string) => string | undefined;
    /** 移除 question 工具的映射 */
    removeQuestionRequest: (callId: string, sessionId?: string) => void;
    /** 添加待处理的问题请求 */
    addPendingQuestion: (question: {
        id: string;
        questions: Array<{
            question: string;
            options?: Array<{ label: string; description?: string }>;
            multiple?: boolean;
            custom?: boolean;
        }>;
        toolCallId?: string;
    }, sessionId?: string) => void;
    /** 移除待处理的问题请求 */
    removePendingQuestion: (questionId: string, sessionId?: string) => void;
    /** 获取第一个待处理的问题 */
    getFirstPendingQuestion: () => { id: string; questions: Array<{ question: string; options?: Array<{ label: string; description?: string }>; multiple?: boolean; custom?: boolean }>; toolCallId?: string } | undefined;
    /** 添加待处理的权限请求 */
    addPendingPermission: (permission: {
        id: string;
        sessionId: string;
        requestID: string;
        /** 权限类型名称（如 "bash", "edit", "read"） */
        permissionName?: string;
        /** 工具调用引用（用于响应时定位） */
        toolCallRef?: { messageID: string; callID: string };
        /** 工具名称（从 metadata 提取） */
        tool?: string;
        path?: string;
        command?: string;
        message?: string;
        suggestions?: Array<{ type: string; description: string }>;
    }, sessionId?: string) => void;
    /** 移除待处理的权限请求 */
    removePendingPermission: (permissionId: string, sessionId?: string) => void;
    /** 获取第一个待处理的权限请求 */
    getFirstPendingPermission: () => {
        id: string;
        sessionId: string;
        requestID: string;
        /** 权限类型名称（如 "bash", "edit", "read"） */
        permissionName?: string;
        /** 工具调用引用（用于响应时定位） */
        toolCallRef?: { messageID: string; callID: string };
        /** 工具名称（从 metadata 提取） */
        tool?: string;
        path?: string;
        command?: string;
        message?: string;
        suggestions?: Array<{ type: string; description: string }>;
    } | undefined;
    /** 重置 OpenCode 状态 */
    reset: () => void;

    // ========== 新增：工具栏相关 actions ==========
    /** 设置选中的 Agent */
    setSelectedAgent: (agent: string | null, sessionId?: string) => void;
    /** 设置选中的变体 */
    setSelectedVariant: (variant: string | undefined, sessionId?: string) => void;
    /** 设置显示模式 */
    setDisplayMode: (mode: OpenCodeDisplayMode, sessionId?: string) => void;
    /** 设置 VCS 数据 */
    setVcsData: (data: OpenCodeVcsData | null, sessionId?: string) => void;
    /** 设置配置数据 */
    setConfigData: (data: OpenCodeConfigData | null, sessionId?: string) => void;
    /** 设置 Agent 列表 */
    setAgents: (agents: OpenCodeAgentConfig[], sessionId?: string) => void;
    /** 添加最近使用的模型 */
    addRecentModel: (model: OpenCodeModelRef) => void;

    /** 设置临时会话（未添加到历史） */
    setPendingSession: (session: OpenCodeSessionInfo | null) => void;
    /** 获取临时会话 */
    getPendingSession: () => OpenCodeSessionInfo | null;
    /** 设置是否已请求过会话初始化 */
    setHasRequestedSession: (value: boolean) => void;
    /** 设置是否已发送过 connectAndCreateSession 请求 */
    setHasRequestedConnectAndCreateSession: (value: boolean) => void;
    /** 设置是否正在创建新会话 */
    setIsCreatingNewChat: (value: boolean) => void;

    /** 设置是否正在加载 providers 列表 */
    setIsLoadingProviders: (loading: boolean, sessionId?: string) => void;

    // ========== 压缩状态 actions ==========
    /** 设置压缩状态 */
    setIsCompacting: (compacting: boolean, isAuto?: boolean, sessionId?: string) => void;

    // ========== 会话列表分页 actions ==========
    /** 设置会话列表分页状态 */
    setSessionsPagination: (limit: number, hasMore: boolean) => void;
    /** 设置是否正在加载更多会话 */
    setIsLoadingMoreSessions: (loading: boolean) => void;
    /** 追加会话到列表（用于加载更多） */
    appendSessions: (sessions: OpenCodeSessionInfo[]) => void;
    /** 设置会话列表并更新分页状态（参考 palot 实现） */
    setSessionsWithLimit: (sessions: OpenCodeSessionInfo[], limit: number, hasMore: boolean) => void;

    // ========== 消息分页 actions ==========
    /** 设置消息分页状态 */
    setMessagesPagination: (sessionId: string, hasEarlier: boolean, isLoadingEarlier?: boolean) => void;
    /** 在消息列表前面插入更早的消息（用于加载更早消息） */
    prependMessages: (sessionId: string, messages: OpenCodeMessage[]) => void;

    // ========== Fork 会话 actions ==========
    /** 添加到跳过自动加载列表（fork 后的新会话） */
    addSkipAutoLoad: (sessionId: string) => void;
    /** 从跳过自动加载列表移除 */
    removeSkipAutoLoad: (sessionId: string) => void;

    // ========== 子会话 actions ==========
    /** 注册子会话（用于 Agent 实时流式输出） */
    registerSubSession: (subSessionId: string, parentSessionId: string) => void;
    /** 注销子会话 */
    unregisterSubSession: (subSessionId: string) => void;
    /** 获取子会话的父会话 ID */
    getParentSessionId: (subSessionId: string) => string | undefined;
    /** 检查是否是当前会话的子会话 */
    isSubSessionOfCurrent: (sessionId: string) => boolean;

    // ========== 流式缓冲 actions ==========
    /**
     * 增加会话的流式版本计数器
     * 用于触发订阅该会话的组件重渲染
     */
    incrementStreamingVersion: (sessionId: string) => void;
    /**
     * 获取会话的流式版本
     * 用于组件订阅（useOpenCodeStore selector）
     */
    getStreamingVersion: (sessionId: string) => number;

    // ========== 输入历史记录 actions ==========
    /** 添加输入到历史记录 */
    addInputHistory: (input: string) => void;
    /** 获取输入历史记录 */
    getInputHistory: () => string[];

    // ========== R4.5 M3-3：非 active tab 未读 & 最近完成 ==========
    /** 非 active tab 收到新消息时 +1；已是 active 则 no-op */
    incrementUnreadCount: (sessionId: string) => void;
    /** 切到某 tab 时清该 tab 未读 */
    clearUnreadCount: (sessionId: string) => void;
    /** 标记 session 最近完成（timestamp 为 now） */
    markRecentlyFinished: (sessionId: string) => void;
    /** 消费方清除超过 ttlMs 的 recentlyFinishedAt 条目（由定时器调用） */
    pruneRecentlyFinished: (ttlMs: number) => void;

    // R4.5 M3-2：pending tab 模式
    /** 设置 pending tab 的操作模式 */
    setPendingTabMode: (tabId: string, mode: "team" | "skill" | "ask" | null) => void;
    /** 获取 pending tab 的模式 */
    getPendingTabMode: (tabId: string) => "team" | "skill" | "ask" | undefined;

    // ========== Phase 5：多工作区 actions ==========
    /** 设置 workspaceFolders 列表（来自扩展侧） */
    setWorkspaceList: (workspaces: WorkspaceInfo[]) => void;
    /** 切换当前活跃工作区 */
    setActiveWorkspace: (uri: string | null) => void;
    /** 批量更新 session 的 workspaceUri（用于 openTabsRestored 握手后补全） */
    patchSessionWorkspace: (sessionId: string, workspaceUri: string | undefined) => void;
}

/**
 * OpenCode store完整类型
 */
export type OpenCodeStore = OpenCodeState & OpenCodeActions;

// ============================================================================
// Helpers
// ============================================================================

/** 获取当前活跃 session ID（从 activeTabId 或 currentSessionId 推导） */
function getActiveSessionId(state: OpenCodeState): string | null {
    return state.activeTabId ?? state.currentSessionId;
}

/**
 * 序列化 Map 为对象（用于持久化）
 */
function serializeMap<T>(map: Map<string, T>): Record<string, T> {
    return Object.fromEntries(map.entries());
}

/**
 * 反序列化对象为 Map
 */
function deserializeMap<T>(obj: Record<string, T> | undefined): Map<string, T> {
    if (!obj) return new Map();
    return new Map(Object.entries(obj));
}

// ============================================================================
// Initial State
// ============================================================================

const initialState: OpenCodeState = {
    currentSessionId: null,
    openTabs: [],
    activeTabId: null,
    sessions: new Map(),
    messages: new Map(),
    connectionStatus: OpenCodeConnectionStatus.DISCONNECTED,
    serverUrl: null,

    // R4.5 M3-1：per-session Map 初始化
    _isProcessingBySession: new Map(),
    _pendingToolsBySession: new Map(),
    _pendingQuestionsBySession: new Map(),
    _pendingPermissionsBySession: new Map(),
    _questionRequestMapBySession: new Map(),
    _selectedAgentBySession: new Map(),
    _selectedVariantBySession: new Map(),
    _displayModeBySession: new Map(),
    _agentsBySession: new Map(),
    _providersBySession: new Map(),
    _selectedModelBySession: new Map(),
    _vcsDataBySession: new Map(),
    _configDataBySession: new Map(),
    _isLoadingProvidersBySession: new Map(),
    _isCompactingBySession: new Map(),
    _isAutoCompactionBySession: new Map(),
    recentModels: [],
    _globalAgents: [],
    _globalProviders: null,
    _globalConfig: null,
    _globalVcs: null,
    _globalSelectedAgent: null,
    _globalSelectedModel: null,
    _globalSelectedVariant: undefined,

    // 临时会话（未添加到历史）
    pendingSession: null,

    // 是否已请求过会话初始化
    hasRequestedSession: false,

    // 是否已发送过 connectAndCreateSession 请求
    hasRequestedConnectAndCreateSession: false,

    // 是否正在创建新会话
    isCreatingNewChat: false,

    // 是否正在加载 providers 列表
    isLoadingProviders: false,

    // ========== 压缩状态 ==========
    /** 是否正在压缩会话 */
    isCompacting: false,
    /** 压缩是否为自动触发 */
    isAutoCompaction: false,

    // 会话列表分页状态
    sessionsLimit: 5,  // 初始加载5个会话
    hasMoreSessions: true,
    isLoadingMoreSessions: false,

    // 消息分页状态
    messagesPagination: new Map(),

    // Fork 会话状态：不需要自动加载消息的会话集合
    skipAutoLoadMessages: new Set(),

    // 子会话 -> 父会话映射
    subSessions: new Map(),

    // task 工具 callID -> 子会话 ID 映射
    taskToSubSession: new Map(),

    // 流式版本计数器（每会话）
    streamingVersions: new Map(),

    // 全局输入历史记录（最多 50 条，仅内存存储）
    inputHistory: [],

    // R4.5 M3-3：非 active tab 未读 & 最近完成
    unreadCountBySession: new Map<string, number>(),
    recentlyFinishedAt: new Map<string, number>(),

    // R4.5 M3-2：pending tab 模式
    pendingTabMode: new Map<string, "team" | "skill" | "ask">(),

    // Phase 5：多工作区支持
    workspaceList: [],
    activeWorkspaceUri: null,
};

// ============================================================================
// Store Creation
// ============================================================================

/**
 * 创建 OpenCode store（带持久化）
 */
export const useOpenCodeStore = create<OpenCodeStore>()(
    persist(
        (set, get) => ({
            ...initialState,

            // ====================================================================
            // 会话管理
            // ====================================================================

    setCurrentSessionId: (sessionId) => {
        console.log("[opencodeStore] setCurrentSessionId:", sessionId);
        set({ currentSessionId: sessionId });
    },

    // Phase 2: 多 Tab 并发
    addOpenTab: (sessionId) => {
        set((state) => {
            if (state.openTabs.includes(sessionId)) return state;
            return { openTabs: [...state.openTabs, sessionId] };
        });
    },

    removeOpenTab: (sessionId) => {
        set((state) => {
            const newTabs = state.openTabs.filter((id) => id !== sessionId);
            // When all tabs are closed, clear activeTabId.
            // Keep currentSessionId as-is to avoid triggering the auto-select
            // useEffect in ChatView (initialization useEffect that picks the
            // most recent session when currentSessionId is null).
            const newActiveTabId =
                state.activeTabId === sessionId
                    ? (newTabs.length > 0 ? newTabs[newTabs.length - 1] : null)
                    : state.activeTabId;
            return { openTabs: newTabs, activeTabId: newActiveTabId };
        });
    },

    setActiveTabId: (sessionId) => {
        set((state) => {
            // R4.5 M3-3：切到某 tab 时清除其未读数 + recentlyFinished 标记
            if (sessionId) {
                const hasUnread = state.unreadCountBySession.has(sessionId);
                const hasFinished = state.recentlyFinishedAt.has(sessionId);
                if (hasUnread || hasFinished) {
                    const newUnread = new Map(state.unreadCountBySession);
                    const newFinished = new Map(state.recentlyFinishedAt);
                    newUnread.delete(sessionId);
                    newFinished.delete(sessionId);
                    return {
                        activeTabId: sessionId,
                        currentSessionId: sessionId,
                        unreadCountBySession: newUnread,
                        recentlyFinishedAt: newFinished,
                    };
                }
            }
            return { activeTabId: sessionId, currentSessionId: sessionId };
        });
    },

    /**
     * Phase 2: 关闭最后一个 tab 的原子操作。
     * 在一次 set() 中完成，防止 React 中间渲染 hook 数量变化。
     */
    closeLastTab: () => {
        set((state) => {
            if (state.openTabs.length !== 1) {
                console.warn("[opencodeStore] closeLastTab: expected exactly 1 open tab, got", state.openTabs.length);
                return {};
            }
            return {
                openTabs: [],
                activeTabId: null,
                currentSessionId: null,
            };
        });
    },

    /**
     * 清除所有 tab 并回到首页（+ 号按钮用）。
     * 关闭所有打开的 tab，清除活跃状态，回到能力中心首页。
     */
    clearAllTabs: () => {
        set((state) => {
            if (state.openTabs.length === 0 && !state.activeTabId && !state.currentSessionId) {
                return {};
            }
            return {
                openTabs: [],
                activeTabId: null,
                currentSessionId: null,
            };
        });
        console.log("[opencodeStore] clearAllTabs: 已清除所有 tab，回到首页");
    },

    addSession: (session) => {
        console.log("[opencodeStore] addSession:", session);
        set((state) => {
            const newSessions = new Map(state.sessions);
            newSessions.set(session.sessionId, session);
            console.log("[opencodeStore] 会话已添加到 Map，当前会话数:", newSessions.size);
            return { sessions: newSessions };
        });
    },

    updateSession: (sessionId, updates) => {
        set((state) => {
            const newSessions = new Map(state.sessions);
            const existing = newSessions.get(sessionId);
            if (existing) {
                newSessions.set(sessionId, { ...existing, ...updates });
            }
            return { sessions: newSessions };
        });
    },

    batchRestoreTabs: (bindings, activeSessionId) => {
        set((state) => {
            const newSessions = new Map(state.sessions);
            // openTabs 以 localStorage 持久化的值为准，不再无脑加所有 bindings
            let newOpenTabs = state.openTabs;
            let newActiveTabId = state.activeTabId;

            for (const b of bindings) {
                if (!b?.sessionId) continue;
                const existing = newSessions.get(b.sessionId);
                if (existing) {
                    newSessions.set(b.sessionId, {
                        ...existing,
                        teamName: b.teamName,
                        versionChannel: b.versionChannel,
                        sessionDirectory: b.sessionDirectory,
                        workspaceUri: b.workspaceUri,
                    });
                } else {
                    newSessions.set(b.sessionId, {
                        sessionId: b.sessionId,
                        status: "idle" as any,
                        directory: b.sessionDirectory ?? "",
                        title: undefined,
                        projectName: undefined,
                        createdAt: b.createdAt ?? Date.now(),
                        updatedAt: Date.now(),
                        teamName: b.teamName,
                        versionChannel: b.versionChannel,
                        sessionDirectory: b.sessionDirectory,
                        workspaceUri: b.workspaceUri,
                    });
                }
                // 只有 localStorage 里已有的 tab 才保留，不新增
                // session info（sessions Map）照常恢复，但不加入 openTabs
            }

            // activeSessionId 是当前正在使用的 session，必须加入 openTabs
            if (activeSessionId && !newOpenTabs.includes(activeSessionId)) {
                newOpenTabs = [...newOpenTabs, activeSessionId];
            }
            if (activeSessionId) {
                newActiveTabId = activeSessionId;
            }

            return {
                sessions: newSessions,
                openTabs: newOpenTabs,
                activeTabId: newActiveTabId,
                currentSessionId: activeSessionId ?? state.currentSessionId,
            };
        });
    },

    removeSession: (sessionId) => {
        set((state) => {
            const newSessions = new Map(state.sessions);
            const newMessages = new Map(state.messages);
            newSessions.delete(sessionId);
            newMessages.delete(sessionId);
            return {
                sessions: newSessions,
                messages: newMessages,
                currentSessionId:
                    state.currentSessionId === sessionId ? null : state.currentSessionId,
            };
        });
    },

    getCurrentSession: () => {
        const { currentSessionId, sessions } = get();
        if (!currentSessionId) return undefined;
        return sessions.get(currentSessionId);
    },

    updateSessionStatuses: (statuses) => {
        console.log("[opencodeStore] updateSessionStatuses:", statuses);
        set((state) => {
            const newSessions = new Map(state.sessions);
            for (const [sessionId, statusStr] of Object.entries(statuses)) {
                const session = newSessions.get(sessionId);
                if (session) {
                    // 将状态字符串映射到 OpenCodeSessionStatus
                    const statusMap: Record<string, OpenCodeSessionStatus> = {
                        "idle": OpenCodeSessionStatus.IDLE,
                        "running": OpenCodeSessionStatus.RUNNING,
                        "waiting": OpenCodeSessionStatus.WAITING,
                        "completed": OpenCodeSessionStatus.COMPLETED,
                        "error": OpenCodeSessionStatus.ERROR,
                        "retry": OpenCodeSessionStatus.ERROR,
                        "busy": OpenCodeSessionStatus.RUNNING,
                    };
                    const newStatus = statusMap[statusStr] || OpenCodeSessionStatus.IDLE;
                    newSessions.set(sessionId, { ...session, status: newStatus, updatedAt: Date.now() });
                }
            }
            return { sessions: newSessions };
        });
    },

    setSessions: (sessions) => {
        console.log("[opencodeStore] setSessions:", sessions.length, "sessions");
        set((state) => {
            const newSessions = new Map(state.sessions);
            // 使用合并策略（参考 palot）：
            // - 新会话直接添加
            // - 已存在的会话更新基本信息，但保留本地状态
            // - 不清空现有会话，避免丢失通过 SSE 事件添加的会话
            for (const session of sessions) {
                const existing = newSessions.get(session.sessionId);
                if (existing) {
                    // 更新已存在的会话，保留本地可能更新的信息
                    newSessions.set(session.sessionId, {
                        ...existing,
                        // 更新服务器返回的基本信息
                        title: session.title,
                        status: session.status,
                        updatedAt: session.updatedAt,
                    });
                } else {
                    // 添加新会话
                    newSessions.set(session.sessionId, session);
                }
            }
            console.log("[opencodeStore] 会话列表已合并，当前会话数:", newSessions.size);
            // 更新分页状态：如果返回的会话数少于请求的 limit，说明没有更多了
            const hasMore = sessions.length >= state.sessionsLimit;
            return {
                sessions: newSessions,
                hasMoreSessions: hasMore
            };
        });
    },

    // ====================================================================
    // 会话列表分页管理
    // ====================================================================

    setSessionsPagination: (limit, hasMore) => {
        set((state) => ({
            sessionsLimit: limit,
            hasMoreSessions: hasMore
        }));
    },

    setIsLoadingMoreSessions: (loading) => {
        set({ isLoadingMoreSessions: loading });
    },

    appendSessions: (sessions) => {
        console.log("[opencodeStore] appendSessions:", sessions.length, "sessions");
        set((state) => {
            const newSessions = new Map(state.sessions);
            let addedCount = 0;
            for (const session of sessions) {
                if (!newSessions.has(session.sessionId)) {
                    newSessions.set(session.sessionId, session);
                    addedCount++;
                }
            }
            console.log("[opencodeStore] 追加了", addedCount, "个新会话，当前总数:", newSessions.size);
            // 如果追加的会话数少于请求的数量，说明没有更多了
            const hasMore = sessions.length > 0 && addedCount > 0;
            return {
                sessions: newSessions,
                hasMoreSessions: hasMore,
                sessionsLimit: state.sessionsLimit + addedCount
            };
        });
    },

    /**
     * 设置会话列表并更新分页状态（参考 palot 实现）
     * 用于加载更多时：替换会话列表并更新 limit
     */
    setSessionsWithLimit: (sessions, limit, hasMore) => {
        console.log("[opencodeStore] setSessionsWithLimit:", sessions.length, "sessions, limit:", limit, "hasMore:", hasMore);
        set((state) => {
            // 使用合并策略：保留已存在的会话的本地状态
            const newSessions = new Map<string, OpenCodeSessionInfo>();

            // 首先添加新获取的会话
            for (const session of sessions) {
                const existing = state.sessions.get(session.sessionId);
                if (existing) {
                    // 更新已存在的会话，保留本地可能更新的信息
                    newSessions.set(session.sessionId, {
                        ...existing,
                        title: session.title,
                        status: session.status,
                        updatedAt: session.updatedAt,
                    });
                } else {
                    newSessions.set(session.sessionId, session);
                }
            }

            console.log("[opencodeStore] 会话列表已更新，总数:", newSessions.size);
            return {
                sessions: newSessions,
                sessionsLimit: limit,
                hasMoreSessions: hasMore,
            };
        });
    },

    // ====================================================================
    // 消息管理
    // ====================================================================

    getSessionMessages: (sessionId) => {
        const { messages } = get();
        return messages.get(sessionId) || [];
    },

    setSessionMessages: (sessionId, messagesList) => {
        console.log("[opencodeStore] setSessionMessages:", { sessionId, messageCount: messagesList.length });
        set((state) => {
            const newMessages = new Map(state.messages);
            newMessages.set(sessionId, messagesList);
            // 更新消息分页状态：初始加载30条，如果少于30条说明没有更早的消息
            const newPagination = new Map(state.messagesPagination);
            const currentPagination = newPagination.get(sessionId);
            const hasEarlier = messagesList.length >= 30; // 假设初始加载30条
            newPagination.set(sessionId, {
                hasEarlier,
                isLoadingEarlier: currentPagination?.isLoadingEarlier || false
            });
            return {
                messages: newMessages,
                messagesPagination: newPagination
            };
        });
    },

    setMessagesPagination: (sessionId, hasEarlier, isLoadingEarlier = false) => {
        set((state) => {
            const newPagination = new Map(state.messagesPagination);
            newPagination.set(sessionId, { hasEarlier, isLoadingEarlier });
            return { messagesPagination: newPagination };
        });
    },

    prependMessages: (sessionId, earlierMessages) => {
        console.log("[opencodeStore] prependMessages:", { sessionId, count: earlierMessages.length });
        set((state) => {
            const newMessages = new Map(state.messages);
            const existingMessages = newMessages.get(sessionId) || [];
            // 在前面插入更早的消息
            newMessages.set(sessionId, [...earlierMessages, ...existingMessages]);

            // 更新分页状态：如果加载的消息数少于请求的数量，说明没有更早的了
            const newPagination = new Map(state.messagesPagination);
            const hasEarlier = earlierMessages.length >= 30; // 假设每次加载30条
            newPagination.set(sessionId, { hasEarlier, isLoadingEarlier: false });

            return {
                messages: newMessages,
                messagesPagination: newPagination
            };
        });
    },

    addSkipAutoLoad: (sessionId) => {
        set((state) => {
            const newSkipSet = new Set(state.skipAutoLoadMessages);
            newSkipSet.add(sessionId);
            return { skipAutoLoadMessages: newSkipSet };
        });
    },

    removeSkipAutoLoad: (sessionId) => {
        set((state) => {
            const newSkipSet = new Set(state.skipAutoLoadMessages);
            newSkipSet.delete(sessionId);
            return { skipAutoLoadMessages: newSkipSet };
        });
    },

    // ========== 子会话 actions ==========

    registerSubSession: (subSessionId, parentSessionId) => {
        console.log("[opencodeStore] 注册子会话:", { subSessionId, parentSessionId });
        set((state) => {
            const newSubSessions = new Map(state.subSessions);
            newSubSessions.set(subSessionId, parentSessionId);
            return { subSessions: newSubSessions };
        });
    },

    unregisterSubSession: (subSessionId) => {
        console.log("[opencodeStore] 注销子会话:", subSessionId);
        set((state) => {
            const newSubSessions = new Map(state.subSessions);
            newSubSessions.delete(subSessionId);
            return { subSessions: newSubSessions };
        });
    },

    getParentSessionId: (subSessionId) => {
        return get().subSessions.get(subSessionId);
    },

    isSubSessionOfCurrent: (sessionId) => {
        const state = get();
        const currentSessionId = state.currentSessionId;
        if (!currentSessionId) return false;
        // 检查是否是当前会话本身
        if (sessionId === currentSessionId) return true;
        // 检查是否是当前会话的子会话
        const parentSessionId = state.subSessions.get(sessionId);
        return parentSessionId === currentSessionId;
    },

    // ========== 流式缓冲 actions ==========

    incrementStreamingVersion: (sessionId) => {
        set((state) => {
            const newVersions = new Map(state.streamingVersions);
            const currentVersion = newVersions.get(sessionId) ?? 0;
            newVersions.set(sessionId, currentVersion + 1);
            return { streamingVersions: newVersions };
        });
    },

    getStreamingVersion: (sessionId) => {
        return get().streamingVersions.get(sessionId) ?? 0;
    },

    // ========== 输入历史记录 actions ==========

    addInputHistory: (input) => {
        if (!input || !input.trim()) return; // 忽略空输入

        set((state) => {
            const history = state.inputHistory;

            // 避免重复添加相同的输入（检查最后一条）
            if (history.length > 0 && history[history.length - 1] === input) {
                return state;
            }

            // 添加新输入，最多保留 50 条
            const newHistory = [...history, input].slice(-50);
            return { inputHistory: newHistory };
        });
    },

    getInputHistory: () => {
        return get().inputHistory;
    },

    // ========== R4.5 M3-3：非 active tab 未读 & 最近完成 actions ==========

    incrementUnreadCount: (sessionId) => {
        set((state) => {
            const activeId = state.activeTabId ?? state.currentSessionId;
            if (activeId === sessionId) return state;
            const newMap = new Map(state.unreadCountBySession);
            newMap.set(sessionId, (newMap.get(sessionId) ?? 0) + 1);
            return { unreadCountBySession: newMap };
        });
    },

    clearUnreadCount: (sessionId) => {
        set((state) => {
            if (!state.unreadCountBySession.has(sessionId)) return state;
            const newMap = new Map(state.unreadCountBySession);
            newMap.delete(sessionId);
            return { unreadCountBySession: newMap };
        });
    },

    markRecentlyFinished: (sessionId) => {
        set((state) => {
            const newMap = new Map(state.recentlyFinishedAt);
            newMap.set(sessionId, Date.now());
            return { recentlyFinishedAt: newMap };
        });
    },

    pruneRecentlyFinished: (ttlMs) => {
        set((state) => {
            if (state.recentlyFinishedAt.size === 0) return state;
            const now = Date.now();
            const newMap = new Map<string, number>();
            let changed = false;
            state.recentlyFinishedAt.forEach((ts, sid) => {
                if (now - ts < ttlMs) newMap.set(sid, ts);
                else changed = true;
            });
            return changed ? { recentlyFinishedAt: newMap } : state;
        });
    },

    // R4.5 M3-2：pendingTabMode actions
    setPendingTabMode: (tabId, mode) => {
        set((state) => {
            const newMap = new Map(state.pendingTabMode);
            if (mode === null) newMap.delete(tabId);
            else newMap.set(tabId, mode);
            return { pendingTabMode: newMap };
        });
    },
    getPendingTabMode: (tabId) => {
        return get().pendingTabMode.get(tabId);
    },

    // ========== Phase 5：多工作区 actions ==========

    setWorkspaceList: (workspaces) => {
        console.log("[opencodeStore] setWorkspaceList:", workspaces.length, "workspaces");
        set((state) => {
            // 单工作区场景：activeWorkspaceUri 自动指向唯一的 workspace
            // 多工作区场景：如果当前 activeWorkspaceUri 不在新列表中，重置为第一个
            let newActive = state.activeWorkspaceUri;
            if (workspaces.length === 1) {
                newActive = workspaces[0].uri;
            } else if (workspaces.length > 1 && !workspaces.some((w) => w.uri === newActive)) {
                newActive = workspaces[0].uri;
            }
            return { workspaceList: workspaces, activeWorkspaceUri: newActive };
        });
    },

    setActiveWorkspace: (uri) => {
        console.log("[opencodeStore] setActiveWorkspace:", uri);
        set({ activeWorkspaceUri: uri });
    },

    patchSessionWorkspace: (sessionId, workspaceUri) => {
        set((state) => {
            const existing = state.sessions.get(sessionId);
            if (!existing) return state;
            if (existing.workspaceUri === workspaceUri) return state;
            const newSessions = new Map(state.sessions);
            newSessions.set(sessionId, { ...existing, workspaceUri });
            return { sessions: newSessions };
        });
    },

    addMessage: (sessionId, message) => {
        console.log("[opencodeStore] ===== addMessage 被调用 =====");
        console.log("[opencodeStore] sessionId:", sessionId);
        console.log("[opencodeStore] message:", {
            id: message.id,
            role: message.role,
            partCount: message.parts.length,
            partTypes: message.parts.map(p => p.type),
            partContents: message.parts.map(p => ({ type: p.type, hasText: !!(p as any).text, text: (p as any).text?.substring(0, 50) })),
        });
        console.log("[opencodeStore] 当前会话:", get().currentSessionId);

        set((state) => {
            const newMessages = new Map(state.messages);
            const sessionMessages = newMessages.get(sessionId) || [];
            const updatedMessages = [...sessionMessages, message];
            newMessages.set(sessionId, updatedMessages);
            console.log("[opencodeStore] 添加后消息总数:", updatedMessages.length);

            // R4.5 M3-3：非 active tab 收到新消息时累积未读。
            // 注意：只对 assistant 消息累积（用户自己发的 user 消息不算未读）。
            const activeId = state.activeTabId ?? state.currentSessionId;
            if (activeId !== sessionId && message.role === "assistant") {
                const newUnread = new Map(state.unreadCountBySession);
                newUnread.set(sessionId, (newUnread.get(sessionId) ?? 0) + 1);
                return { messages: newMessages, unreadCountBySession: newUnread };
            }
            return { messages: newMessages };
        });
        console.log("[opencodeStore] ===== addMessage 完成 =====");
    },

    updateMessage: (sessionId, messageId, updates) => {
        set((state) => {
            const newMessages = new Map(state.messages);
            const sessionMessages = newMessages.get(sessionId) || [];
            const updatedMessages = sessionMessages.map((msg) =>
                msg.id === messageId ? { ...msg, ...updates } : msg,
            );
            newMessages.set(sessionId, updatedMessages);
            return { messages: newMessages };
        });
    },

    replaceMessage: (sessionId, oldMessageId, newMessage) => {
        console.log("[opencodeStore] replaceMessage:", { sessionId, oldMessageId, newMessageId: newMessage.id });
        set((state) => {
            const newMessages = new Map(state.messages);
            const sessionMessages = newMessages.get(sessionId) || [];
            const updatedMessages = sessionMessages
                .filter((msg) => msg.id !== oldMessageId)
                .concat(newMessage);
            newMessages.set(sessionId, updatedMessages);
            return { messages: newMessages };
        });
    },

    deleteMessage: (sessionId, messageId) => {
        console.log("[opencodeStore] deleteMessage:", { sessionId, messageId });
        set((state) => {
            const newMessages = new Map(state.messages);
            const sessionMessages = newMessages.get(sessionId) || [];
            const filteredMessages = sessionMessages.filter((msg) => msg.id !== messageId);
            newMessages.set(sessionId, filteredMessages);
            return { messages: newMessages };
        });
    },

    deleteMessagePart: (sessionId, messageId, partId) => {
        console.log("[opencodeStore] deleteMessagePart:", { sessionId, messageId, partId });
        set((state) => {
            const newMessages = new Map(state.messages);
            const sessionMessages = newMessages.get(sessionId) || [];
            const updatedMessages = sessionMessages.map((msg) => {
                if (msg.id === messageId) {
                    return {
                        ...msg,
                        parts: msg.parts.filter((part) => part.id !== partId),
                    };
                }
                return msg;
            });
            newMessages.set(sessionId, updatedMessages);
            return { messages: newMessages };
        });
        // 增加流式版本以触发重渲染
        get().incrementStreamingVersion(sessionId);
    },

    restoreMessage: (sessionId, message, originalIndex) => {
        console.log("[opencodeStore] restoreMessage:", { sessionId, messageId: message.id, originalIndex });
        set((state) => {
            const newMessages = new Map(state.messages);
            const sessionMessages = newMessages.get(sessionId) || [];

            // 检查消息是否已存在
            if (sessionMessages.some((m) => m.id === message.id)) {
                console.log("[opencodeStore] 消息已存在，跳过恢复");
                return state;
            }

            // 在原始位置或末尾插入消息
            let updatedMessages: OpenCodeMessage[];
            if (originalIndex !== undefined && originalIndex >= 0 && originalIndex <= sessionMessages.length) {
                updatedMessages = [
                    ...sessionMessages.slice(0, originalIndex),
                    message,
                    ...sessionMessages.slice(originalIndex),
                ];
            } else {
                // 如果没有指定位置，追加到末尾
                updatedMessages = [...sessionMessages, message];
            }

            newMessages.set(sessionId, updatedMessages);
            return { messages: newMessages };
        });
        get().incrementStreamingVersion(sessionId);
    },

    restoreMessagePart: (sessionId, messageId, part, originalIndex) => {
        console.log("[opencodeStore] restoreMessagePart:", { sessionId, messageId, partId: part?.id, originalIndex });
        set((state) => {
            const newMessages = new Map(state.messages);
            const sessionMessages = newMessages.get(sessionId) || [];
            const updatedMessages = sessionMessages.map((msg) => {
                if (msg.id === messageId) {
                    // 检查部分是否已存在
                    if (msg.parts.some((p) => p.id === part.id)) {
                        console.log("[opencodeStore] 消息部分已存在，跳过恢复");
                        return msg;
                    }

                    // 在原始位置或末尾插入部分
                    let updatedParts: any[];
                    if (originalIndex !== undefined && originalIndex >= 0 && originalIndex <= msg.parts.length) {
                        updatedParts = [
                            ...msg.parts.slice(0, originalIndex),
                            part,
                            ...msg.parts.slice(originalIndex),
                        ];
                    } else {
                        updatedParts = [...msg.parts, part];
                    }

                    return { ...msg, parts: updatedParts };
                }
                return msg;
            });
            newMessages.set(sessionId, updatedMessages);
            return { messages: newMessages };
        });
        get().incrementStreamingVersion(sessionId);
    },

    clearSessionMessages: (sessionId) => {
        set((state) => {
            const newMessages = new Map(state.messages);
            newMessages.set(sessionId, []);
            return { messages: newMessages };
        });
    },

    batchUpdateMessages: (updates) => {
        if (updates.length === 0) return;
        set((state) => {
            const newMessages = new Map(state.messages);
            let changed = false;
            for (const { sessionId, messageId, parts } of updates) {
                const sessionMessages = newMessages.get(sessionId);
                if (!sessionMessages) continue;
                const idx = sessionMessages.findIndex((m) => m.id === messageId);
                if (idx === -1) continue;
                const msg = sessionMessages[idx];
                if (parts) {
                    const updatedMessages = sessionMessages.slice();
                    updatedMessages[idx] = { ...msg, parts };
                    newMessages.set(sessionId, updatedMessages);
                    changed = true;
                }
            }
            return changed ? { messages: newMessages } : state;
        });
    },

    // ====================================================================
    // 连接状态
    // ====================================================================

    setConnectionStatus: (status) => {
        set({ connectionStatus: status });
    },

    setServerUrl: (url) => {
        set({ serverUrl: url });
    },

    // ====================================================================
    // 处理状态（R4.5 M3-1：per-session）
    // ====================================================================

    setProcessing: (isProcessing, sessionId?) => {
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            if (!sid) return state;
            const newMap = new Map(state._isProcessingBySession);
            if (isProcessing) newMap.set(sid, true);
            else newMap.delete(sid);
            return { _isProcessingBySession: newMap };
        });
    },

    addPendingTool: (toolId, sessionId?) => {
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            if (!sid) return state;
            const newMap = new Map(state._pendingToolsBySession);
            const list = newMap.get(sid) ?? [];
            if (list.includes(toolId)) return state;
            newMap.set(sid, [...list, toolId]);
            return { _pendingToolsBySession: newMap };
        });
    },

    removePendingTool: (toolId, sessionId?) => {
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            if (!sid) return state;
            const newMap = new Map(state._pendingToolsBySession);
            const list = newMap.get(sid) ?? [];
            const filtered = list.filter((id) => id !== toolId);
            if (filtered.length === list.length) return state;
            if (filtered.length === 0) newMap.delete(sid);
            else newMap.set(sid, filtered);
            return { _pendingToolsBySession: newMap };
        });
    },

    // ====================================================================
    // 模型管理
    // ====================================================================

    setProviders: (providers, sessionId?) => {
        console.log("[opencodeStore] setProviders:", providers);
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            const base = { _globalProviders: providers };
            if (!sid) return base;
            const newMap = new Map(state._providersBySession);
            newMap.set(sid, providers);
            return { ...base, _providersBySession: newMap };
        });
    },

    setSelectedModel: (model, sessionId?) => {
        console.log("[opencodeStore] setSelectedModel:", model);
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            const base = { _globalSelectedModel: model };
            if (!sid) return base;
            const newMap = new Map(state._selectedModelBySession);
            if (model === null) newMap.delete(sid);
            else newMap.set(sid, model);
            return { ...base, _selectedModelBySession: newMap };
        });
    },

    // ====================================================================
    // Question Request 映射（R4.5 M3-1：per-session）
    // ====================================================================

    setQuestionRequest: (callId, requestId, sessionId?) => {
        console.log("[opencodeStore] setQuestionRequest:", { callId, requestId });
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            if (!sid) return state;
            const newMap = new Map(state._questionRequestMapBySession);
            const innerMap = new Map(newMap.get(sid) ?? new Map());
            innerMap.set(callId, requestId);
            newMap.set(sid, innerMap);
            return { _questionRequestMapBySession: newMap };
        });
    },

    getQuestionRequestId: (callId) => {
        const state = get();
        const sid = getActiveSessionId(state);
        if (!sid) return undefined;
        return state._questionRequestMapBySession.get(sid)?.get(callId);
    },

    removeQuestionRequest: (callId, sessionId?) => {
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            if (!sid) return state;
            const newMap = new Map(state._questionRequestMapBySession);
            const innerMap = new Map(newMap.get(sid) ?? new Map());
            innerMap.delete(callId);
            if (innerMap.size === 0) newMap.delete(sid);
            else newMap.set(sid, innerMap);
            return { _questionRequestMapBySession: newMap };
        });
    },

    addPendingQuestion: (question, sessionId?) => {
        console.log("[opencodeStore] addPendingQuestion:", question);
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            if (!sid) return state;
            const newMap = new Map(state._pendingQuestionsBySession);
            const list = newMap.get(sid) ?? [];
            if (list.some((q) => q.id === question.id)) return state;
            newMap.set(sid, [...list, question]);
            return { _pendingQuestionsBySession: newMap };
        });
    },

    removePendingQuestion: (questionId, sessionId?) => {
        console.log("[opencodeStore] removePendingQuestion:", questionId);
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            if (!sid) return state;
            const newMap = new Map(state._pendingQuestionsBySession);
            const list = newMap.get(sid) ?? [];
            const filtered = list.filter((q) => q.id !== questionId);
            if (filtered.length === 0) newMap.delete(sid);
            else newMap.set(sid, filtered);
            return { _pendingQuestionsBySession: newMap };
        });
    },

    getFirstPendingQuestion: () => {
        const state = get();
        const sid = getActiveSessionId(state);
        if (!sid) return undefined;
        return (state._pendingQuestionsBySession.get(sid) ?? [])[0];
    },

    addPendingPermission: (permission, sessionId?) => {
        console.log("[opencodeStore] addPendingPermission:", permission);
        set((state) => {
            const sid = sessionId ?? permission.sessionId;
            const newMap = new Map(state._pendingPermissionsBySession);
            const list = newMap.get(sid) ?? [];
            if (list.some((p) => p.id === permission.id)) return state;
            newMap.set(sid, [...list, permission]);
            return { _pendingPermissionsBySession: newMap };
        });
    },

    removePendingPermission: (permissionId, sessionId?) => {
        console.log("[opencodeStore] removePendingPermission:", permissionId);
        set((state) => {
            let targetSid: string | null = sessionId ?? null;
            if (!targetSid) {
                state._pendingPermissionsBySession.forEach((list, sid) => {
                    if (list.some((p) => p.id === permissionId)) targetSid = sid;
                });
            }
            if (!targetSid) return state;
            const newMap = new Map(state._pendingPermissionsBySession);
            const list = newMap.get(targetSid) ?? [];
            const filtered = list.filter((p) => p.id !== permissionId);
            if (filtered.length === 0) newMap.delete(targetSid);
            else newMap.set(targetSid, filtered);
            return { _pendingPermissionsBySession: newMap };
        });
    },

    getFirstPendingPermission: () => {
        const state = get();
        const sid = getActiveSessionId(state);
        if (!sid) return undefined;
        return (state._pendingPermissionsBySession.get(sid) ?? [])[0];
    },

    // ====================================================================
    // 工具栏相关 Actions
    // ====================================================================

    setSelectedAgent: (agent, sessionId?) => {
        console.log("[opencodeStore] setSelectedAgent:", agent);
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            const base = { _globalSelectedAgent: agent };
            if (!sid) return base;
            const newMap = new Map(state._selectedAgentBySession);
            if (agent === null) newMap.delete(sid);
            else newMap.set(sid, agent);
            return { ...base, _selectedAgentBySession: newMap };
        });
    },

    setSelectedVariant: (variant, sessionId?) => {
        console.log("[opencodeStore] setSelectedVariant:", variant);
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            const base = { _globalSelectedVariant: variant };
            if (!sid) return base;
            const newMap = new Map(state._selectedVariantBySession);
            if (variant === undefined) newMap.delete(sid);
            else newMap.set(sid, variant);
            return { ...base, _selectedVariantBySession: newMap };
        });
    },

    setDisplayMode: (mode, sessionId?) => {
        console.log("[opencodeStore] setDisplayMode:", mode);
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            if (!sid) return state;
            const newMap = new Map(state._displayModeBySession);
            newMap.set(sid, mode);
            return { _displayModeBySession: newMap };
        });
    },

    setVcsData: (data, sessionId?) => {
        console.log("[opencodeStore] setVcsData:", data);
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            const base = { _globalVcs: data };
            if (!sid) return base;
            const newMap = new Map(state._vcsDataBySession);
            if (data === null) newMap.delete(sid);
            else newMap.set(sid, data);
            return { ...base, _vcsDataBySession: newMap };
        });
    },

    setConfigData: (data, sessionId?) => {
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            const base = { _globalConfig: data };
            if (!sid) return base;
            const newMap = new Map(state._configDataBySession);
            if (data === null) newMap.delete(sid);
            else newMap.set(sid, data);
            return { ...base, _configDataBySession: newMap };
        });
    },

    setAgents: (agents, sessionId?) => {
        console.log("[opencodeStore] setAgents:", agents);
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            const base = { _globalAgents: agents };
            if (!sid) return base;
            const newMap = new Map(state._agentsBySession);
            newMap.set(sid, agents);
            return { ...base, _agentsBySession: newMap };
        });
    },

    addRecentModel: (model) => {
        set((state) => {
            const key = (m: OpenCodeModelRef) => `${m.providerID}/${m.modelID}`;
            const seen = new Set<string>();
            const updated: OpenCodeModelRef[] = [];
            for (const entry of [model, ...(state.recentModels ?? [])]) {
                const k = key(entry);
                if (!seen.has(k) && updated.length < 10) {
                    seen.add(k);
                    updated.push(entry);
                }
            }
            return { recentModels: updated };
        });
    },

    setPendingSession: (session) => {
        console.log("[opencodeStore] setPendingSession:", session);
        set({ pendingSession: session });
    },

    getPendingSession: () => {
        return get().pendingSession;
    },

    setHasRequestedSession: (value) => {
        console.log("[opencodeStore] setHasRequestedSession:", value);
        set({ hasRequestedSession: value });
    },

    setHasRequestedConnectAndCreateSession: (value) => {
        console.log("[opencodeStore] setHasRequestedConnectAndCreateSession:", value);
        set({ hasRequestedConnectAndCreateSession: value });
    },

    setIsCreatingNewChat: (value) => {
        console.log("[opencodeStore] setIsCreatingNewChat:", value);
        set({ isCreatingNewChat: value });
    },

    setIsLoadingProviders: (loading, sessionId?) => {
        console.log("[opencodeStore] setIsLoadingProviders:", loading);
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            if (!sid) return state;
            const newMap = new Map(state._isLoadingProvidersBySession);
            if (loading) newMap.set(sid, true);
            else newMap.delete(sid);
            return { _isLoadingProvidersBySession: newMap };
        });
    },

    // ========== 压缩状态 actions（R4.5 M3-1：per-session） ==========
    setIsCompacting: (isCompacting: boolean, isAuto?: boolean, sessionId?: string) => {
        console.log("[opencodeStore] setIsCompacting:", isCompacting, "auto:", isAuto);
        set((state) => {
            const sid = sessionId ?? getActiveSessionId(state);
            if (!sid) return state;
            const newCompacting = new Map(state._isCompactingBySession);
            const newAuto = new Map(state._isAutoCompactionBySession);
            if (isCompacting) newCompacting.set(sid, true);
            else newCompacting.delete(sid);
            if (isAuto ?? false) newAuto.set(sid, true);
            else newAuto.delete(sid);
            return { _isCompactingBySession: newCompacting, _isAutoCompactionBySession: newAuto };
        });
    },

    // ====================================================================
    // 重置
    // ====================================================================

    reset: () => {
        set(initialState);
    },
}),
        {
            name: "opencode-storage",
            storage: createJSONStorage(() => localStorage),
            // 自定义序列化：将 Map 转换为对象
            // 注意：不持久化连接状态和临时状态，这些应该每次从后端重新获取
            // sessions 和 messages 也不持久化，每次从服务器重新获取
            partialize: (state) => ({
                // currentSessionId 不持久化，每次从服务器重新获取
                // sessions 不持久化，每次从服务器重新获取
                // messages 不持久化，每次从服务器重新获取
                // connectionStatus 不持久化，每次从后端获取
                serverUrl: state.serverUrl,
                // recentModels 保留全局（用户历史偏好跨 session 共享）
                recentModels: state.recentModels,
                // R4.5 §Q7：Tab 布局持久化，重启 VS Code 后由 openTabsRestored 事件
                // 与 SessionBindingStore 做 intersect（server 已 GC 的 session 会被 purge）
                openTabs: state.openTabs,
                activeTabId: state.activeTabId,
                // R4.5 M4-S5：用户偏好持久化（agent 选择、模型选择按 session 隔离）
                // 使用 serializeMap 转为普通对象存储
                _selectedAgentBySession: serializeMap(state._selectedAgentBySession),
                _selectedModelBySession: serializeMap(state._selectedModelBySession),
            }),
            // 自定义反序列化：不恢复 sessions 和 messages，每次从服务器重新获取
            // 关键：保留 currentState 中的 sessions 和 messages，不从 persistedState 恢复
            // 这样可以避免在组件生命周期中意外清除已加载的会话
            merge: (persistedState: any, currentState) => {
                // R4.5 M4-S5：从持久化恢复 _selectedAgentBySession / _selectedModelBySession
                // 使用 deserializeMap 恢复，并做 orphan 清理（剔除不在 openTabs 中的 sessionId）
                const restoredOpenTabs = Array.isArray(persistedState?.openTabs)
                    ? persistedState.openTabs
                    : [];
                const openTabSet = new Set(restoredOpenTabs);

                const restorePerSessionMap = <T>(
                    key: string,
                    fn: (raw: any) => T,
                ): Map<string, T> => {
                    const raw = (persistedState as any)?.[key];
                    const map = deserializeMap<T>(raw);
                    // orphan 清理：剔除不在 openTabs 中的 sessionId
                    for (const sid of map.keys()) {
                        if (!openTabSet.has(sid)) {
                            map.delete(sid);
                        }
                    }
                    return map as Map<string, T>;
                };

                return {
                    ...currentState,
                    ...persistedState,
                    // 保留 currentState 中的 sessions 和 messages（不从 persistedState 恢复）
                    // 这样可以保留运行时加载的会话数据，同时不在 localStorage 中持久化
                    sessions: currentState.sessions || new Map(),
                    messages: currentState.messages || new Map(),
                    // currentSessionId 也不从 persistedState 恢复，但保留当前值
                    currentSessionId: currentState.currentSessionId || null,
                    // R4.5 M3-1：所有 per-session Map 从 currentState 恢复（不持久化，除以下两项）
                    _providersBySession: new Map(),
                    _selectedModelBySession: restorePerSessionMap("_selectedModelBySession", (v) => v),
                    _selectedAgentBySession: restorePerSessionMap("_selectedAgentBySession", (v) => v),
                    _selectedVariantBySession: new Map(),
                    _displayModeBySession: new Map(),
                    _vcsDataBySession: new Map(),
                    _configDataBySession: new Map(),
                    _agentsBySession: new Map(),
                    _isProcessingBySession: new Map(),
                    _pendingToolsBySession: new Map(),
                    _pendingQuestionsBySession: new Map(),
                    _pendingPermissionsBySession: new Map(),
                    _questionRequestMapBySession: new Map(),
                    _isLoadingProvidersBySession: new Map(),
                    _isCompactingBySession: new Map(),
                    _isAutoCompactionBySession: new Map(),
                    // 保留全局状态
                    recentModels: persistedState.recentModels || [],
                    // 明确重置临时状态（不依赖 spread 的顺序）
                    connectionStatus: OpenCodeConnectionStatus.DISCONNECTED,
                    pendingSession: null,
                    hasRequestedSession: false,
                    hasRequestedConnectAndCreateSession: false,
                    // 保留运行时的 isCreatingNewChat（initializeTargetMode 可已设为 true），
                    // 避免与 persist hydration 竞争导致 React error #185。
                    isCreatingNewChat: currentState.isCreatingNewChat ?? false,
                    // 重置分页状态
                    sessionsLimit: 5,
                    hasMoreSessions: true,
                    isLoadingMoreSessions: false,
                    messagesPagination: new Map(),
                    // R4.5 §Q7：Tab 状态从 persistedState 恢复；openTabsRestored 事件会再与
                    // server session.list intersect，剔除已 GC 的 session。
                    openTabs: restoredOpenTabs,
                    activeTabId:
                        typeof persistedState?.activeTabId === "string"
                            ? persistedState.activeTabId
                            : null,
                    // Phase 5：workspaceList 和 activeWorkspaceUri 不持久化，
                    // 由扩展侧 postMessage 的 workspaceListUpdated 事件填充。
                    // 旧 persist 数据没有这些字段，从 currentState 恢复（即 initialState）。
                    workspaceList: currentState.workspaceList || [],
                    activeWorkspaceUri: currentState.activeWorkspaceUri || null,
                };
            },
        }
    )
);

// ============================================================================
// Selectors
// ============================================================================

/**
 * 选择当前会话的订阅钩子（Phase 2: 优先用 activeTabId）
 */
export const useCurrentOpenCodeSession = () => {
    return useOpenCodeStore((state) => {
        const activeId = state.activeTabId || state.currentSessionId;
        if (!activeId) return null;
        // 安全地获取 session，处理 Map 和普通对象两种情况
        if (state.sessions instanceof Map) {
            return state.sessions.get(activeId) || null;
        }
        return (state.sessions as Record<string, OpenCodeSessionInfo>)[activeId] || null;
    });
};

/**
 * 选择当前会话消息的订阅钩子（Phase 2: 优先用 activeTabId）
 */
export const useCurrentOpenCodeMessages = () => {
    return useOpenCodeStore((state) => {
        const activeId = state.activeTabId || state.currentSessionId;
        if (!activeId) return [];
        // 安全地获取 messages，处理 Map 和普通对象两种情况
        if (state.messages instanceof Map) {
            return state.messages.get(activeId) || [];
        }
        return (state.messages as Record<string, OpenCodeMessage[]>)[activeId] || [];
    });
};

// Phase 2: 多 Tab 并发
/** 获取已打开的 tab 列表 */
export const useOpenTabs = () => {
    return useOpenCodeStore((state) => state.openTabs);
};

// R4.5 M3-3：非 active tab 徽章选择器
/** 获取某 session 的未读消息数（0 表示无未读） */
export const useSessionUnreadCount = (sessionId: string): number => {
    return useOpenCodeStore((state) => state.unreadCountBySession.get(sessionId) ?? 0);
};

/**
 * 获取某 session 是否最近完成（并在给定 TTL 内仍应显示 ✓N 徽章）。
 * 返回 undefined 表示不应显示。
 */
export const useSessionRecentlyFinishedAt = (sessionId: string): number | undefined => {
    return useOpenCodeStore((state) => state.recentlyFinishedAt.get(sessionId));
};

/** 获取当前激活的 tab ID */
export const useActiveTabId = () => {
    return useOpenCodeStore((state) => state.activeTabId);
};

/** 选择连接状态的订阅钩子
 */
export const useOpenCodeConnectionStatus = () => {
    return useOpenCodeStore((state) => state.connectionStatus);
};

/**
 * 选择 providers 列表的订阅钩子（R4.5 M3-1：per-session）
 */
export const useOpenCodeProviders = () => {
    return useOpenCodeStore((state) => {
        const sid = getActiveSessionId(state);
        if (!sid) return state._globalProviders ?? null;
        return state._providersBySession.get(sid) ?? state._globalProviders ?? null;
    });
};

/**
 * 选择当前模型的订阅钩子（R4.5 M3-1：per-session）
 */
export const useOpenCodeSelectedModel = () => {
    return useOpenCodeStore((state) => {
        const sid = getActiveSessionId(state);
        if (!sid) return state._globalSelectedModel ?? null;
        return state._selectedModelBySession.get(sid) ?? state._globalSelectedModel ?? null;
    });
};

// ========== 工具栏相关 selectors（R4.5 M3-1：per-session） ==========

/**
 * 选择选中 Agent 的订阅钩子（R4.5 M3-1：per-session）
 */
export const useOpenCodeSelectedAgent = () => {
    return useOpenCodeStore((state) => {
        const sid = getActiveSessionId(state);
        if (!sid) return state._globalSelectedAgent ?? null;
        return state._selectedAgentBySession.get(sid) ?? state._globalSelectedAgent ?? null;
    });
};

/**
 * 选择选中变体的订阅钩子（R4.5 M3-1：per-session）
 */
export const useOpenCodeSelectedVariant = () => {
    return useOpenCodeStore((state) => {
        const sid = getActiveSessionId(state);
        if (!sid) return state._globalSelectedVariant ?? undefined;
        return state._selectedVariantBySession.get(sid) ?? state._globalSelectedVariant ?? undefined;
    });
};

/**
 * 选择显示模式的订阅钩子（R4.5 M3-1：per-session）
 */
export const useOpenCodeDisplayMode = () => {
    return useOpenCodeStore((state) => {
        const sid = getActiveSessionId(state);
        if (!sid) return "default" as OpenCodeDisplayMode;
        return state._displayModeBySession.get(sid) ?? "default";
    });
};

/**
 * 选择 VCS 数据的订阅钩子（R4.5 M3-1：per-session）
 */
export const useOpenCodeVcsData = () => {
    return useOpenCodeStore((state) => {
        const sid = getActiveSessionId(state);
        if (!sid) return state._globalVcs ?? null;
        return state._vcsDataBySession.get(sid) ?? state._globalVcs ?? null;
    });
};

/**
 * 选择配置数据的订阅钩子（R4.5 M3-1：per-session）
 */
export const useOpenCodeConfigData = () => {
    return useOpenCodeStore((state) => {
        const sid = getActiveSessionId(state);
        if (!sid) return state._globalConfig ?? null;
        return state._configDataBySession.get(sid) ?? state._globalConfig ?? null;
    });
};

/**
 * 选择 Agent 列表的订阅钩子（R4.5 M3-1：per-session）
 */
export const useOpenCodeAgents = () => {
    return useOpenCodeStore((state) => {
        const sid = getActiveSessionId(state);
        if (!sid) return state._globalAgents ?? [];
        return state._agentsBySession.get(sid) ?? state._globalAgents ?? [];
    });
};

/**
 * 选择最近使用模型的订阅钩子
 */
export const useOpenCodeRecentModels = () => {
    return useOpenCodeStore((state) => state.recentModels);
};

/**
 * 选择压缩状态的订阅钩子（R4.5 M3-1：per-session）
 */
export const useOpenCodeIsCompacting = () => {
    return useOpenCodeStore((state) => {
        const sid = getActiveSessionId(state);
        if (!sid) return { isCompacting: false, isAutoCompaction: false };
        return {
            isCompacting: state._isCompactingBySession.get(sid) ?? false,
            isAutoCompaction: state._isAutoCompactionBySession.get(sid) ?? false,
        };
    });
};

// ============================================================================
// 组合 Selectors (使用 useShallow 优化)
// ============================================================================

/**
 * 获取当前会话的完整状态（会话信息 + 消息 + 状态）
 * 使用 useShallow 避免不必要的重渲染
 */
export const useCurrentSessionState = () => {
    return useOpenCodeStore(
        useShallow((state) => {
            const sid = state.currentSessionId;
            const session = sid
                ? (state.sessions instanceof Map
                    ? state.sessions.get(sid)
                    : (state.sessions as Record<string, OpenCodeSessionInfo>)[sid]) || null
                : null;
            const messages = sid
                ? (state.messages instanceof Map
                    ? state.messages.get(sid)
                    : (state.messages as Record<string, OpenCodeMessage[]>)[sid]) || []
                : [];

            return {
                session,
                messages,
                isProcessing: sid ? (state._isProcessingBySession.get(sid) ?? false) : false,
                connectionStatus: state.connectionStatus,
            };
        })
    );
};

/**
 * 获取工具栏完整状态（agent + variant + displayMode + vcsData）
 * 使用 useShallow 优化，避免单个状态变化触发多次重渲染
 * R4.5 M3-1：从 per-session Map 读取
 */
export const useToolbarState = () => {
    return useOpenCodeStore(
        useShallow((state) => {
            const sid = getActiveSessionId(state);
            return {
                selectedAgent: sid ? (state._selectedAgentBySession.get(sid) ?? state._globalSelectedAgent ?? null) : (state._globalSelectedAgent ?? null),
                selectedVariant: sid ? (state._selectedVariantBySession.get(sid) ?? state._globalSelectedVariant ?? undefined) : (state._globalSelectedVariant ?? undefined),
                displayMode: sid ? (state._displayModeBySession.get(sid) ?? "default") : "default",
                vcsData: sid ? (state._vcsDataBySession.get(sid) ?? state._globalVcs ?? null) : (state._globalVcs ?? null),
                agents: sid ? (state._agentsBySession.get(sid) ?? state._globalAgents ?? []) : (state._globalAgents ?? []),
            };
        })
    );
};

/**
 * 获取模型选择器状态（providers + selectedModel + recentModels）
 * R4.5 M3-1：从 per-session Map 读取
 */
export const useModelState = () => {
    return useOpenCodeStore(
        useShallow((state) => {
            const sid = getActiveSessionId(state);
            return {
                providers: sid ? (state._providersBySession.get(sid) ?? state._globalProviders ?? null) : (state._globalProviders ?? null),
                selectedModel: sid ? (state._selectedModelBySession.get(sid) ?? state._globalSelectedModel ?? null) : (state._globalSelectedModel ?? null),
                recentModels: state.recentModels,
                isLoadingProviders: sid ? (state._isLoadingProvidersBySession.get(sid) ?? false) : false,
            };
        })
    );
};

/**
 * 获取会话列表状态（包含分页信息）
 */
export const useSessionListState = () => {
    return useOpenCodeStore(
        useShallow((state) => ({
            sessions: Array.from(state.sessions.values()),
            currentSessionId: state.currentSessionId,
            hasMoreSessions: state.hasMoreSessions,
            isLoadingMoreSessions: state.isLoadingMoreSessions,
            isCreatingNewChat: state.isCreatingNewChat,
        }))
    );
};

/**
 * 获取权限请求状态（R4.5 M3-1：per-session）
 */
export const usePermissionState = () => {
    return useOpenCodeStore(
        useShallow((state) => {
            const sid = getActiveSessionId(state);
            return {
                pendingPermissions: sid ? (state._pendingPermissionsBySession.get(sid) ?? []) : [],
                pendingQuestions: sid ? (state._pendingQuestionsBySession.get(sid) ?? []) : [],
                pendingTools: sid ? (state._pendingToolsBySession.get(sid) ?? []) : [],
            };
        })
    );
};

// ============================================================================
// 性能监控辅助函数
// ============================================================================

/**
 * 创建带性能监控的 selector
 * 仅在开发环境下启用
 */
export function createMonitoredSelector<T>(
    selectorName: string,
    selector: (state: OpenCodeStore) => T
): (state: OpenCodeStore) => T {
    if (!PERF_MONITOR_ENABLED) return selector;

    return (state: OpenCodeStore) => perfMonitor.measure(selectorName, () => selector(state));
}

/**
 * 输出性能统计信息（仅在开发环境）
 */
export function logSelectorPerfStats(): void {
    if (!PERF_MONITOR_ENABLED) return;

    const stats = perfMonitor.getStats();
    if (stats.size === 0) {
        console.log("[Perf] No selector measurements recorded");
        return;
    }

    console.group("[Perf] Selector Performance Stats");
    const sorted = Array.from(stats.entries()).sort((a, b) => b[1].avgTime - a[1].avgTime);
    for (const [name, data] of sorted) {
        console.log(
            `${name}: ${data.count} calls, avg ${(data.avgTime).toFixed(2)}ms, max ${data.maxTime.toFixed(2)}ms`
        );
    }
    console.groupEnd();
}

// 导出 useShallow 供外部使用
export { useShallow };

// ============================================================================
// 流式版本 Selectors
// ============================================================================

/**
 * 订阅会话的流式版本
 * 用于触发组件在流式数据更新时重渲染
 *
 * 使用示例：
 * ```tsx
 * const streamingVersion = useStreamingVersion(sessionId);
 * // 在 useMemo 依赖中使用 streamingVersion 触发重新计算
 * ```
 */
export const useStreamingVersion = (sessionId: string | null | undefined): number => {
    return useOpenCodeStore((state) => {
        if (!sessionId) return 0;
        return state.streamingVersions.get(sessionId) ?? 0;
    });
};

/**
 * 获取子会话映射的 hook
 * 用于树形权限冒泡
 */
export const useChildrenMap = () => {
    return useOpenCodeStore(
        useShallow((state) => {
            const childrenMap = new Map<string, string[]>();
            for (const [childId, parentId] of state.subSessions.entries()) {
                const existing = childrenMap.get(parentId);
                if (existing) {
                    existing.push(childId);
                } else {
                    childrenMap.set(parentId, [childId]);
                }
            }
            return childrenMap;
        })
    );
};

// ============================================================================
// R4.5 M3-1：per-session 兼容性 selectors
// ============================================================================

/** 获取当前 session 的 isProcessing 状态 */
export const useOpenCodeIsProcessing = (): boolean => {
    return useOpenCodeStore((state) => {
        const sid = getActiveSessionId(state);
        if (!sid) return false;
        return state._isProcessingBySession.get(sid) ?? false;
    });
};

/** 获取当前 session 的 pendingTools 列表 */
export const useOpenCodePendingTools = (): string[] => {
    return useOpenCodeStore((state) => {
        const sid = getActiveSessionId(state);
        if (!sid) return [];
        return state._pendingToolsBySession.get(sid) ?? [];
    });
};

/** 获取 pending tab 的模式 */
export const usePendingTabMode = (tabId: string | null): "team" | "skill" | "ask" | undefined => {
    return useOpenCodeStore((state) => {
        if (!tabId) return undefined;
        return state.pendingTabMode.get(tabId);
    });
};

/** 获取当前 session 的 binding（teamName + versionChannel） */
export const useCurrentSessionBinding = () => {
    return useOpenCodeStore((state) => {
        const sid = state.activeTabId ?? state.currentSessionId;
        if (!sid) return null;
        const session = state.sessions instanceof Map ? state.sessions.get(sid) : undefined;
        if (!session?.teamName) return null;
        return {
            teamName: session.teamName,
            versionChannel: session.versionChannel ?? "stable",
            sessionDirectory: session.sessionDirectory,
        };
    });
};

// ============================================================================
// Phase 5：多工作区 selectors
// ============================================================================

/** 获取 workspace 列表 */
export const useWorkspaceList = (): WorkspaceInfo[] => {
    return useOpenCodeStore((state) => state.workspaceList);
};

/** 获取当前活跃工作区 URI */
export const useActiveWorkspaceUri = (): string | null => {
    return useOpenCodeStore((state) => state.activeWorkspaceUri);
};

/**
 * 按 workspace 分组的 tab 数据。
 * 单 workspace 场景返回 null（UI 保持单行布局）。
 * 多 workspace 场景返回按 workspaceUri 分组的 Map。
 */
export interface TabGroup {
    workspaceUri: string;
    workspaceName: string;
    colorIndex?: number;
    sessionIds: string[];
}

export const useTabGroups = (): TabGroup[] | null => {
    return useOpenCodeStore(
        useShallow((state) => {
            const { workspaceList, openTabs, sessions, activeWorkspaceUri } = state;

            // 单 workspace 或无 workspace：不分组
            if (workspaceList.length <= 1) return null;

            // 收集所有 openTabs 中 session 出现的 workspaceUri
            const workspaceSessionMap = new Map<string, string[]>();
            for (const ws of workspaceList) {
                workspaceSessionMap.set(ws.uri, []);
            }

            for (const tabId of openTabs) {
                const session = sessions.get(tabId);
                const wsUri = session?.workspaceUri ?? activeWorkspaceUri ?? workspaceList[0]?.uri;
                if (wsUri) {
                    const group = workspaceSessionMap.get(wsUri);
                    if (group) group.push(tabId);
                    else workspaceSessionMap.set(wsUri, [tabId]);
                }
            }

            // 构建分组列表（按 workspaceList 顺序）
            const groups: TabGroup[] = [];
            for (const ws of workspaceList) {
                const sessionIds = workspaceSessionMap.get(ws.uri) ?? [];
                // 只显示有 session 的 workspace
                if (sessionIds.length > 0) {
                    groups.push({
                        workspaceUri: ws.uri,
                        workspaceName: ws.name,
                        colorIndex: ws.colorIndex,
                        sessionIds,
                    });
                }
            }

            return groups.length > 0 ? groups : null;
        })
    );
};

/**
 * 获取某 workspaceUri 对应的 WorkspaceInfo。
 */
export const useWorkspaceInfo = (workspaceUri: string | null): WorkspaceInfo | undefined => {
    return useOpenCodeStore((state) => {
        if (!workspaceUri) return undefined;
        return state.workspaceList.find((w) => w.uri === workspaceUri);
    });
};

/**
 * 判断是否处于多 workspace 模式（workspaceList.length > 1）。
 */
export const useIsMultiWorkspace = (): boolean => {
    return useOpenCodeStore((state) => state.workspaceList.length > 1);
};

// ============================================================================
// Module-Level Listener: workspaceListUpdated
// ============================================================================

/**
 * 在 React 组件树挂载之前安装 module-level message listener，
 * 确保扩展在启动早期发送的 `opencode.workspaceListUpdated` 消息
 * 不会因为 App.tsx useEffect 尚未注册而丢失。
 *
 * 对齐 ensureMarketplaceListener / ensureSessionListener 的设计模式。
 */
let workspaceListListenerInstalled = false;

export function ensureWorkspaceListListener(): void {
    if (workspaceListListenerInstalled || typeof window === "undefined") {
        return;
    }
    workspaceListListenerInstalled = true;

    window.addEventListener("message", (event: MessageEvent) => {
        const msg = event.data;
        if (!msg || typeof msg !== "object" || typeof msg.type !== "string") {
            return;
        }
        if (
            msg.type === "opencode.workspaceListUpdated" ||
            msg.type === "workspaceListUpdated"
        ) {
            if (Array.isArray(msg.workspaces)) {
                useOpenCodeStore.getState().setWorkspaceList(msg.workspaces);
            }
        }
    });
}

