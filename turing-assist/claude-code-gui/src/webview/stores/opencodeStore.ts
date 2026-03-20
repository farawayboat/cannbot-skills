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
// Types
// ============================================================================

/**
 * OpenCode store state
 */
export interface OpenCodeState {
    /** 当前活动的会话 ID */
    currentSessionId: string | null;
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
}

/**
 * OpenCode store actions
 */
export interface OpenCodeActions {
    /** 设置当前会话 ID */
    setCurrentSessionId: (sessionId: string | null) => void;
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
            // 合并新会话到现有会话中，保留现有会话的额外信息
            for (const session of sessions) {
                const existing = newSessions.get(session.sessionId);
                if (existing) {
                    // 更新现有会话，保留本地状态
                    newSessions.set(session.sessionId, { ...existing, ...session });
                } else {
                    // 添加新会话
                    newSessions.set(session.sessionId, session);
                }
            }
            console.log("[opencodeStore] 会话列表已更新，当前会话数:", newSessions.size);
            return { sessions: newSessions };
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
            return { messages: newMessages };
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
            merge: (persistedState: any, currentState) => ({
                ...currentState,
                ...persistedState,
                // 不从 persistedState 恢复 sessions 和 messages
                // sessions 和 messages 每次从服务器重新获取
                sessions: new Map(),  // 重置为空 Map
                messages: new Map(),  // 重置为空 Map
                // currentSessionId 也不恢复,重置为 null
                currentSessionId: null,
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
            }),
        }
    )
);

// ============================================================================
// Selectors
// ============================================================================

/**
 * 选择当前会话的订阅钩子
 */
export const useCurrentOpenCodeSession = () => {
    return useOpenCodeStore((state) => {
        if (!state.currentSessionId) return null;
        // 安全地获取 session，处理 Map 和普通对象两种情况
        if (state.sessions instanceof Map) {
            return state.sessions.get(state.currentSessionId) || null;
        }
        return (state.sessions as Record<string, OpenCodeSessionInfo>)[state.currentSessionId] || null;
    });
};

/**
 * 选择当前会话消息的订阅钩子
 */
export const useCurrentOpenCodeMessages = () => {
    return useOpenCodeStore((state) => {
        if (!state.currentSessionId) return [];
        // 安全地获取 messages，处理 Map 和普通对象两种情况
        if (state.messages instanceof Map) {
            return state.messages.get(state.currentSessionId) || [];
        }
        return (state.messages as Record<string, OpenCodeMessage[]>)[state.currentSessionId] || [];
    });
};

/**
 * 选择连接状态的订阅钩子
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
