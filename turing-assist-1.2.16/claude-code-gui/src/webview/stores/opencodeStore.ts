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
    /** 是否正在处理请求 */
    isProcessing: boolean;
    /** 当前正在处理的工具调用 */
    pendingTools: string[];
    /** 可用的 providers 列表 */
    providers: OpenCodeProvidersData | null;
    /** 当前选择的模型 */
    selectedModel: OpenCodeModelRef | null;
    /** question 工具的 callID -> requestID 映射 */
    questionRequestMap: Map<string, string>;
    /** 待处理的问题请求列表 */
    pendingQuestions: Array<{
        id: string;
        questions: Array<{
            question: string;
            options?: Array<{ label: string; description?: string }>;
            multiple?: boolean;
            custom?: boolean;
        }>;
        toolCallId?: string;
    }>;
    /** 待处理的权限请求列表 */
    pendingPermissions: Array<{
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
    }>;

    // ========== 新增：工具栏相关状态 ==========
    /** 当前选择的 Agent */
    selectedAgent: string | null;
    /** 当前选择的变体 */
    selectedVariant: string | undefined;
    /** 显示模式 */
    displayMode: OpenCodeDisplayMode;
    /** VCS 数据（Git 分支等） */
    vcsData: OpenCodeVcsData | null;
    /** 配置数据 */
    configData: OpenCodeConfigData | null;
    /** 可用的 Agent 列表 */
    agents: OpenCodeAgentConfig[];
    /** 最近使用的模型列表 */
    recentModels: OpenCodeModelRef[];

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

    // ========== 排队消息 & 生成状态（per-session） ==========
    /** 每个 session 的生成状态（独立于 session.status，前端立即标记） */
    generatingSessions: Map<string, boolean>;
    /** 每个 session 的排队消息队列 */
    queuedMessagesMap: Map<string, Array<{
        id: string;
        originalContent: string;
        processedContent: string;
        files?: any[];
    }>>;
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
    /** 设置当前激活的 tab */
    setActiveTabId: (sessionId: string | null) => void;
    /** 添加会话 */
    addSession: (session: OpenCodeSessionInfo) => void;
    /** 更新会话 */
    updateSession: (sessionId: string, updates: Partial<OpenCodeSessionInfo>) => void;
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
    /** 设置连接状态 */
    setConnectionStatus: (status: OpenCodeConnectionStatus) => void;
    /** 设置服务器 URL */
    setServerUrl: (url: string | null) => void;
    /** 设置处理状态 */
    setProcessing: (isProcessing: boolean) => void;
    /** 添加待处理工具 */
    addPendingTool: (toolId: string) => void;
    /** 移除待处理工具 */
    removePendingTool: (toolId: string) => void;
    /** 设置 providers 列表 */
    setProviders: (providers: OpenCodeProvidersData | null) => void;
    /** 设置选中的模型 */
    setSelectedModel: (model: OpenCodeModelRef | null) => void;
    /** 设置 question 工具的 callID -> requestID 映射 */
    setQuestionRequest: (callId: string, requestId: string) => void;
    /** 获取 question 工具的 requestID */
    getQuestionRequestId: (callId: string) => string | undefined;
    /** 移除 question 工具的映射 */
    removeQuestionRequest: (callId: string) => void;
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
    }) => void;
    /** 移除待处理的问题请求 */
    removePendingQuestion: (questionId: string) => void;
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
    }) => void;
    /** 移除待处理的权限请求 */
    removePendingPermission: (permissionId: string) => void;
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
    setSelectedAgent: (agent: string | null) => void;
    /** 设置选中的变体 */
    setSelectedVariant: (variant: string | undefined) => void;
    /** 设置显示模式 */
    setDisplayMode: (mode: OpenCodeDisplayMode) => void;
    /** 设置 VCS 数据 */
    setVcsData: (data: OpenCodeVcsData | null) => void;
    /** 设置配置数据 */
    setConfigData: (data: OpenCodeConfigData | null) => void;
    /** 设置 Agent 列表 */
    setAgents: (agents: OpenCodeAgentConfig[]) => void;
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
    setIsLoadingProviders: (loading: boolean) => void;

    // ========== 压缩状态 actions ==========
    /** 设置压缩状态 */
    setIsCompacting: (compacting: boolean, isAuto?: boolean) => void;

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

    // ========== 会话生成状态 actions ==========
    /** 设置指定会话是否正在生成（按 session 隔离） */
    setSessionGenerating: (sessionId: string, generating: boolean) => void;
    /** 获取指定会话是否正在生成 */
    isSessionGenerating: (sessionId: string) => boolean;

    // ========== 会话排队消息 actions ==========
    /** 向指定会话的队列添加消息 */
    enqueueMessage: (sessionId: string, message: { id: string; originalContent: string; processedContent: string; files?: any[] }) => void;
    /** 从指定会话的队列取出并返回第一条消息 */
    dequeueMessage: (sessionId: string) => { id: string; originalContent: string; processedContent: string; files?: any[] } | undefined;
    /** 移除指定会话的指定排队消息 */
    removeQueuedMessage: (sessionId: string, messageId: string) => void;
    /** 清空指定会话的排队消息 */
    clearQueuedMessages: (sessionId: string) => void;
}

/**
 * OpenCode store完整类型
 */
export type OpenCodeStore = OpenCodeState & OpenCodeActions;

// ============================================================================
// Helpers
// ============================================================================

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
    isProcessing: false,
    pendingTools: [],
    providers: null,
    selectedModel: null,
    questionRequestMap: new Map(),
    /** 待处理的问题请求列表 */
    pendingQuestions: [],
    /** 待处理的权限请求列表 */
    pendingPermissions: [],

    // 新增：工具栏相关状态
    selectedAgent: null,
    selectedVariant: undefined,
    displayMode: "default",
    vcsData: null,
    configData: null,
    agents: [],
    recentModels: [],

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

    // 按 session 隔离的生成状态
    generatingSessions: new Map<string, boolean>(),

    // 按 session 隔离的排队消息队列
    queuedMessagesMap: new Map<string, Array<{
        id: string;
        originalContent: string;
        processedContent: string;
        files?: any[];
    }>>(),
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
            const newActiveTabId =
                state.activeTabId === sessionId
                    ? (newTabs.length > 0 ? newTabs[newTabs.length - 1] : null)
                    : state.activeTabId;
            return { openTabs: newTabs, activeTabId: newActiveTabId };
        });
    },

    setActiveTabId: (sessionId) => {
        set({ activeTabId: sessionId, currentSessionId: sessionId });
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

    setSessionGenerating: (sessionId, generating) => {
        set((state) => {
            const newMap = new Map(state.generatingSessions);
            if (generating) {
                newMap.set(sessionId, true);
            } else {
                newMap.delete(sessionId);
            }
            return { generatingSessions: newMap };
        });
    },

    isSessionGenerating: (sessionId) => {
        return get().generatingSessions.get(sessionId) === true;
    },

    enqueueMessage: (sessionId, message) => {
        set((state) => {
            const newMap = new Map(state.queuedMessagesMap);
            const queue = newMap.get(sessionId) || [];
            newMap.set(sessionId, [...queue, message]);
            return { queuedMessagesMap: newMap };
        });
    },

    dequeueMessage: (sessionId) => {
        const state = get();
        const queue = state.queuedMessagesMap.get(sessionId);
        if (!queue || queue.length === 0) return undefined;
        const [first, ...rest] = queue;
        const newMap = new Map(state.queuedMessagesMap);
        if (rest.length === 0) {
            newMap.delete(sessionId);
        } else {
            newMap.set(sessionId, rest);
        }
        set({ queuedMessagesMap: newMap });
        return first;
    },

    removeQueuedMessage: (sessionId, messageId) => {
        set((state) => {
            const queue = state.queuedMessagesMap.get(sessionId);
            if (!queue) return state;
            const newQueue = queue.filter((m: { id: string }) => m.id !== messageId);
            const newMap = new Map(state.queuedMessagesMap);
            if (newQueue.length === 0) {
                newMap.delete(sessionId);
            } else {
                newMap.set(sessionId, newQueue);
            }
            return { queuedMessagesMap: newMap };
        });
    },

    clearQueuedMessages: (sessionId) => {
        set((state) => {
            const newMap = new Map(state.queuedMessagesMap);
            newMap.delete(sessionId);
            return { queuedMessagesMap: newMap };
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
    // 处理状态
    // ====================================================================

    setProcessing: (isProcessing) => {
        set({ isProcessing });
    },

    addPendingTool: (toolId) => {
        set((state) => ({
            pendingTools: [...state.pendingTools, toolId],
        }));
    },

    removePendingTool: (toolId) => {
        set((state) => ({
            pendingTools: state.pendingTools.filter((id) => id !== toolId),
        }));
    },

    // ====================================================================
    // 模型管理
    // ====================================================================

    setProviders: (providers) => {
        console.log("[opencodeStore] setProviders:", providers);
        set({ providers });
    },

    setSelectedModel: (model) => {
        console.log("[opencodeStore] setSelectedModel:", model);
        set({ selectedModel: model });
    },

    // ====================================================================
    // Question Request 映射
    // ====================================================================

    setQuestionRequest: (callId, requestId) => {
        console.log("[opencodeStore] setQuestionRequest:", { callId, requestId });
        set((state) => {
            const newMap = new Map(state.questionRequestMap);
            newMap.set(callId, requestId);
            return { questionRequestMap: newMap };
        });
    },

    getQuestionRequestId: (callId) => {
        return get().questionRequestMap.get(callId);
    },

    removeQuestionRequest: (callId) => {
        set((state) => {
            const newMap = new Map(state.questionRequestMap);
            newMap.delete(callId);
            return { questionRequestMap: newMap };
        });
    },

    addPendingQuestion: (question) => {
        console.log("[opencodeStore] addPendingQuestion:", question);
        set((state) => {
            // 避免重复添加
            if (state.pendingQuestions.some((q) => q.id === question.id)) {
                return state;
            }
            return { pendingQuestions: [...state.pendingQuestions, question] };
        });
    },

    removePendingQuestion: (questionId) => {
        console.log("[opencodeStore] removePendingQuestion:", questionId);
        set((state) => ({
            pendingQuestions: state.pendingQuestions.filter((q) => q.id !== questionId),
        }));
    },

    getFirstPendingQuestion: () => {
        return get().pendingQuestions[0];
    },

    addPendingPermission: (permission) => {
        console.log("[opencodeStore] addPendingPermission:", permission);
        set((state) => {
            // 避免重复添加
            if (state.pendingPermissions.some((p) => p.id === permission.id)) {
                return state;
            }
            return { pendingPermissions: [...state.pendingPermissions, permission] };
        });
    },

    removePendingPermission: (permissionId) => {
        console.log("[opencodeStore] removePendingPermission:", permissionId);
        set((state) => ({
            pendingPermissions: state.pendingPermissions.filter((p) => p.id !== permissionId),
        }));
    },

    getFirstPendingPermission: () => {
        return get().pendingPermissions[0];
    },

    // ====================================================================
    // 工具栏相关 Actions
    // ====================================================================

    setSelectedAgent: (agent) => {
        console.log("[opencodeStore] setSelectedAgent:", agent);
        set({ selectedAgent: agent });
    },

    setSelectedVariant: (variant) => {
        console.log("[opencodeStore] setSelectedVariant:", variant);
        set({ selectedVariant: variant });
    },

    setDisplayMode: (mode) => {
        console.log("[opencodeStore] setDisplayMode:", mode);
        set({ displayMode: mode });
    },

    setVcsData: (data) => {
        console.log("[opencodeStore] setVcsData:", data);
        set({ vcsData: data });
    },

    setConfigData: (data) => {
        set({ configData: data });
    },

    setAgents: (agents) => {
        console.log("[opencodeStore] setAgents:", agents);
        set({ agents });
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

    setIsLoadingProviders: (loading) => {
        console.log("[opencodeStore] setIsLoadingProviders:", loading);
        set({ isLoadingProviders: loading });
    },

    // ========== 压缩状态 actions ==========
    setIsCompacting: (isCompacting: boolean, isAuto?: boolean) => {
        console.log("[opencodeStore] setIsCompacting:", isCompacting, "auto:", isAuto);
        set({
            isCompacting,
            isAutoCompaction: isAuto ?? false,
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
                // isProcessing 不持久化，是临时状态
                // pendingTools 不持久化，是临时状态
                providers: state.providers,
                selectedModel: state.selectedModel,
                // 新增：工具栏相关状态
                selectedAgent: state.selectedAgent,
                selectedVariant: state.selectedVariant,
                displayMode: state.displayMode,
                recentModels: state.recentModels,
            }),
            // 自定义反序列化：不恢复 sessions 和 messages，每次从服务器重新获取
            // 关键：保留 currentState 中的 sessions 和 messages，不从 persistedState 恢复
            // 这样可以避免在组件生命周期中意外清除已加载的会话
            merge: (persistedState: any, currentState) => ({
                ...currentState,
                ...persistedState,
                // 保留 currentState 中的 sessions 和 messages（不从 persistedState 恢复）
                // 这样可以保留运行时加载的会话数据，同时不在 localStorage 中持久化
                sessions: currentState.sessions || new Map(),
                messages: currentState.messages || new Map(),
                // currentSessionId 也不从 persistedState 恢复，但保留当前值
                currentSessionId: currentState.currentSessionId || null,
                providers: persistedState.providers || null,
                selectedModel: persistedState.selectedModel || null,
                // 新增：工具栏相关状态
                selectedAgent: persistedState.selectedAgent || null,
                selectedVariant: persistedState.selectedVariant || undefined,
                displayMode: persistedState.displayMode || "default",
                recentModels: persistedState.recentModels || [],
                // 明确重置临时状态（不依赖 spread 的顺序）
                connectionStatus: OpenCodeConnectionStatus.DISCONNECTED,
                isProcessing: false,
                pendingTools: [],
                pendingSession: null,
                hasRequestedSession: false,
                hasRequestedConnectAndCreateSession: false,
                isCreatingNewChat: false,  // 重置新会话创建状态
                // 重置分页状态
                sessionsLimit: 5,
                hasMoreSessions: true,
                isLoadingMoreSessions: false,
                messagesPagination: new Map(),
                // Phase 2: tab 状态不持久化，Reload 后从空开始
                openTabs: [],
                activeTabId: null,
            }),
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
 * 选择 providers 列表的订阅钩子
 */
export const useOpenCodeProviders = () => {
    return useOpenCodeStore((state) => state.providers);
};

/**
 * 选择当前模型的订阅钩子
 */
export const useOpenCodeSelectedModel = () => {
    return useOpenCodeStore((state) => state.selectedModel);
};

// ========== 新增：工具栏相关 selectors ==========

/**
 * 选择选中 Agent 的订阅钩子
 */
export const useOpenCodeSelectedAgent = () => {
    return useOpenCodeStore((state) => state.selectedAgent);
};

/**
 * 选择选中变体的订阅钩子
 */
export const useOpenCodeSelectedVariant = () => {
    return useOpenCodeStore((state) => state.selectedVariant);
};

/**
 * 选择显示模式的订阅钩子
 */
export const useOpenCodeDisplayMode = () => {
    return useOpenCodeStore((state) => state.displayMode);
};

/**
 * 选择 VCS 数据的订阅钩子
 */
export const useOpenCodeVcsData = () => {
    return useOpenCodeStore((state) => state.vcsData);
};

/**
 * 选择配置数据的订阅钩子
 */
export const useOpenCodeConfigData = () => {
    return useOpenCodeStore((state) => state.configData);
};

/**
 * 选择 Agent 列表的订阅钩子
 */
export const useOpenCodeAgents = () => {
    return useOpenCodeStore((state) => state.agents);
};

/**
 * 选择最近使用模型的订阅钩子
 */
export const useOpenCodeRecentModels = () => {
    return useOpenCodeStore((state) => state.recentModels);
};

/**
 * 选择压缩状态的订阅钩子
 */
export const useOpenCodeIsCompacting = () => {
    return useOpenCodeStore((state) => ({
        isCompacting: state.isCompacting,
        isAutoCompaction: state.isAutoCompaction,
    }));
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
            const session = state.currentSessionId
                ? (state.sessions instanceof Map
                    ? state.sessions.get(state.currentSessionId)
                    : (state.sessions as Record<string, OpenCodeSessionInfo>)[state.currentSessionId]) || null
                : null;
            const messages = state.currentSessionId
                ? (state.messages instanceof Map
                    ? state.messages.get(state.currentSessionId)
                    : (state.messages as Record<string, OpenCodeMessage[]>)[state.currentSessionId]) || []
                : [];

            return {
                session,
                messages,
                isProcessing: state.isProcessing,
                connectionStatus: state.connectionStatus,
            };
        })
    );
};

/**
 * 获取工具栏完整状态（agent + variant + displayMode + vcsData）
 * 使用 useShallow 优化，避免单个状态变化触发多次重渲染
 */
export const useToolbarState = () => {
    return useOpenCodeStore(
        useShallow((state) => ({
            selectedAgent: state.selectedAgent,
            selectedVariant: state.selectedVariant,
            displayMode: state.displayMode,
            vcsData: state.vcsData,
            agents: state.agents,
        }))
    );
};

/**
 * 获取模型选择器状态（providers + selectedModel + recentModels）
 */
export const useModelState = () => {
    return useOpenCodeStore(
        useShallow((state) => ({
            providers: state.providers,
            selectedModel: state.selectedModel,
            recentModels: state.recentModels,
            isLoadingProviders: state.isLoadingProviders,
        }))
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
 * 获取权限请求状态
 */
export const usePermissionState = () => {
    return useOpenCodeStore(
        useShallow((state) => ({
            pendingPermissions: state.pendingPermissions,
            pendingQuestions: state.pendingQuestions,
            pendingTools: state.pendingTools,
        }))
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

