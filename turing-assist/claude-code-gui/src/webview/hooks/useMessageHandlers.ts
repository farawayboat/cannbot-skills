/**
 * @module hooks/useMessageHandlers
 */

import { useCallback, useMemo, useRef } from "react";
import { MessageType, ToolExecutionStatus } from "../../shared/constants";
import type { UsageData } from "../../shared/types/usage";
import {
    useChatStore,
    useMCPStore,
    usePermissionStore,
    useSettingsStore,
    useUIStore,
    useUsageStore,
} from "../stores";
import { useOpenCodeStore } from "../stores/opencodeStore";
import { useOpenCodeMCPStore } from "../stores/opencodeMcpStore";
import { OpenCodeSessionStatus } from "../../shared/types/session";
import type { ChatMessage, PermissionRequest, TokenUsage } from "../types";
import type { ConversationListItem } from "../types/history";
import type { RestoreStatePayload } from "../utils";
import {
    buildChatMessages,
    extractTodosFromInput,
    findTodosInLastTurn,
    mapConversationList,
} from "../utils";

export interface MessageHandlerDeps {
    streamingMessageId: string | null;
    setStreamingMessageId: (id: string | null) => void;
    setSubscriptionType: (type: string | null) => void;
    setRequestCount: React.Dispatch<React.SetStateAction<number>>;
    setLastDurationMs: (duration: number | null) => void;
    setConversationList: React.Dispatch<React.SetStateAction<ConversationListItem[]>>;
    setIsHistoryLoading: (loading: boolean) => void;
    setActiveConversationId: (id: string | null) => void;
    activeConversationId: string | null;
}

export interface UseMessageHandlersReturn {
    handlers: Record<string, (msg: unknown) => void>;
    pendingUsageRef: React.MutableRefObject<TokenUsage | null>;
    finalizeStreamingMessage: () => void;
}

export function useMessageHandlers(deps: MessageHandlerDeps): UseMessageHandlersReturn {
    const {
        streamingMessageId,
        setStreamingMessageId,
        setSubscriptionType,
        setRequestCount,
        setLastDurationMs,
        setConversationList,
        setIsHistoryLoading,
        setActiveConversationId,
        activeConversationId,
    } = deps;

    const pendingUsageRef = useRef<TokenUsage | null>(null);
    const didUpdateTodosRef = useRef(false);

    const addMessage = useChatStore((s) => s.addMessage);
    const updateMessage = useChatStore((s) => s.updateMessage);
    const setProcessing = useChatStore((s) => s.setProcessing);
    const setSessionId = useChatStore((s) => s.setSessionId);
    const setTodos = useChatStore((s) => s.setTodos);
    const clearTodos = useChatStore((s) => s.clearTodos);
    const updateTokens = useChatStore((s) => s.updateTokens);
    const updateSessionCost = useChatStore((s) => s.updateSessionCost);
    const resetTokenTracking = useChatStore((s) => s.resetTokenTracking);
    const startRequestTiming = useChatStore((s) => s.startRequestTiming);
    const stopRequestTiming = useChatStore((s) => s.stopRequestTiming);
    const hydrateConversation = useChatStore((s) => s.hydrateConversation);
    const costs = useChatStore((s) => s.costs);
    const sessionId = useChatStore((s) => s.setSessionId);

    const loadFromVSCode = useSettingsStore((s) => s.loadFromVSCode);

    const openModal = useUIStore((s) => s.openModal);
    const setConnectionStatus = useUIStore((s) => s.setConnectionStatus);
    const showError = useUIStore((s) => s.showError);

    const addPending = usePermissionStore((s) => s.addPending);

    const finalizeStreamingMessage = useCallback(() => {
        if (!streamingMessageId) {
            return;
        }

        useChatStore.getState().updateMessage(streamingMessageId, {
            isStreaming: false,
        });
        setStreamingMessageId(null);
    }, [streamingMessageId, setStreamingMessageId]);

    const handlers = useMemo(() => {
        const handlerMap = {
            sessionInfo: (msg: unknown) => {
                const data = msg as { sessionId: string; tools: unknown[]; mcpServers: unknown[] };
                setSessionId(data.sessionId);
                setConnectionStatus("connected");
            },

            accountInfo: (msg: unknown) => {
                const data = msg as { account: { subscriptionType?: string; label?: string } };
                const type =
                    typeof data.account?.subscriptionType === "string"
                        ? data.account.subscriptionType
                        : null;
                setSubscriptionType(type);
                const label = typeof data.account?.label === "string" ? data.account.label : null;
                useUIStore.getState().setUserLabel(label);
            },

            output: (msg: unknown) => {
                const data = msg as { text: string; isFinal?: boolean };
                if (streamingMessageId) {
                    const currentMsg = useChatStore
                        .getState()
                        .messages.find((m) => m.id === streamingMessageId);
                    const currentContent =
                        currentMsg && "content" in currentMsg
                            ? (currentMsg as { content: string }).content
                            : "";
                    useChatStore.getState().updateMessage(streamingMessageId, {
                        content: currentContent + data.text,
                    });

                    if (data.isFinal) {
                        useChatStore.getState().updateMessage(streamingMessageId, {
                            isStreaming: false,
                        });
                        setStreamingMessageId(null);
                    }
                } else {
                    const newId = `msg-${Date.now()}`;
                    const pendingUsage = pendingUsageRef.current;
                    const newMessage = {
                        id: newId,
                        type: MessageType.Assistant,
                        content: data.text,
                        timestamp: Date.now(),
                        isStreaming: !data.isFinal,
                        usage: pendingUsage ?? undefined,
                    };
                    addMessage(newMessage as ChatMessage);
                    if (pendingUsage) {
                        pendingUsageRef.current = null;
                    }
                    if (!data.isFinal) {
                        setStreamingMessageId(newId);
                    }
                }
            },

            thinking: (msg: unknown) => {
                const data = msg as { thinking: string };
                finalizeStreamingMessage();
                const thinkingMessage = {
                    id: `thinking-${Date.now()}`,
                    type: MessageType.Thinking,
                    content: data.thinking,
                    timestamp: Date.now(),
                };
                addMessage(thinkingMessage as ChatMessage);
            },

            toolUse: (msg: unknown) => {
                const data = msg as {
                    toolUseId: string;
                    toolName: string;
                    rawInput: unknown;
                    toolInfo: string;
                    duration?: number;
                    tokens?: number;
                    cacheReadTokens?: number;
                    cacheCreationTokens?: number;
                    fileContentBefore?: string;
                    startLine?: number;
                    startLines?: number[];
                };

                finalizeStreamingMessage();
                if (data.toolName === "TodoWrite") {
                    const nextTodos = extractTodosFromInput(data.rawInput);
                    didUpdateTodosRef.current = true;
                    if (nextTodos.length > 0) {
                        setTodos(nextTodos);
                    } else {
                        clearTodos();
                    }
                }

                const toolMessage = {
                    id: data.toolUseId,
                    type: MessageType.ToolUse,
                    toolUseId: data.toolUseId,
                    timestamp: Date.now(),
                    toolName: data.toolName,
                    rawInput: data.rawInput as Record<string, unknown>,
                    toolInfo: data.toolInfo,
                    duration: data.duration,
                    tokens: data.tokens,
                    cacheReadTokens: data.cacheReadTokens,
                    cacheCreationTokens: data.cacheCreationTokens,
                    fileContentBefore: data.fileContentBefore,
                    startLine: data.startLine,
                    startLines: data.startLines,
                    status: ToolExecutionStatus.Executing,
                };
                addMessage(toolMessage as ChatMessage);
            },

            toolResult: (msg: unknown) => {
                const data = msg as {
                    toolUseId: string;
                    content: string;
                    isError: boolean;
                    hidden: boolean;
                    toolName?: string;
                    duration?: number;
                    tokens?: number;
                    cacheReadTokens?: number;
                    cacheCreationTokens?: number;
                    fileContentAfter?: string;
                };
                finalizeStreamingMessage();
                updateMessage(data.toolUseId, {
                    status: data.isError
                        ? ToolExecutionStatus.Failed
                        : ToolExecutionStatus.Completed,
                    duration: data.duration,
                    tokens: data.tokens,
                    cacheReadTokens: data.cacheReadTokens,
                    cacheCreationTokens: data.cacheCreationTokens,
                    fileContentAfter: data.fileContentAfter,
                } as Partial<ChatMessage>);

                if (!data.hidden) {
                    const resultMessage = {
                        id: `result-${data.toolUseId}`,
                        type: MessageType.ToolResult,
                        content: data.content,
                        timestamp: Date.now(),
                        toolUseId: data.toolUseId,
                        toolName: data.toolName,
                        isError: data.isError,
                        hidden: false,
                        duration: data.duration,
                        tokens: data.tokens,
                        cacheReadTokens: data.cacheReadTokens,
                        cacheCreationTokens: data.cacheCreationTokens,
                        fileContentAfter: data.fileContentAfter,
                    };
                    addMessage(resultMessage as ChatMessage);
                }
            },

            updateTokens: (msg: unknown) => {
                const data = msg as {
                    current: {
                        input_tokens: number;
                        output_tokens: number;
                        cache_read_input_tokens?: number;
                        cache_creation_input_tokens?: number;
                    };
                    total: unknown;
                };
                updateTokens(data.current);
                pendingUsageRef.current = data.current;

                if (streamingMessageId) {
                    useChatStore.getState().updateMessage(streamingMessageId, {
                        usage: data.current,
                    });
                    pendingUsageRef.current = null;
                } else {
                    const lastAssistant = [...useChatStore.getState().messages]
                        .reverse()
                        .find((message) => message.type === MessageType.Assistant);
                    if (
                        lastAssistant &&
                        (lastAssistant as { usage?: TokenUsage }).usage === undefined
                    ) {
                        useChatStore.getState().updateMessage(lastAssistant.id, {
                            usage: data.current,
                        });
                        pendingUsageRef.current = null;
                    }
                }
            },

            updateTotals: (msg: unknown) => {
                const data = msg as {
                    totalCostUsd: number;
                    durationMs: number;
                    numTurns: number;
                    requestCount?: number;
                    totalCost?: number;
                };
                const sessionCost =
                    typeof data.totalCost === "number"
                        ? data.totalCost
                        : costs.sessionCostUsd + data.totalCostUsd;
                updateSessionCost(sessionCost);
                if (typeof data.durationMs === "number" && data.durationMs > 0) {
                    setLastDurationMs(data.durationMs);
                    // Persist duration to localStorage for retrieval after navigation
                    try {
                        const storageKey = sessionId
                            ? `claude-code-gui-duration-${sessionId}`
                            : "claude-code-gui-duration-global";
                        localStorage.setItem(storageKey, data.durationMs.toString());
                    } catch {
                        // Ignore localStorage errors
                    }
                }
                if (typeof data.requestCount === "number") {
                    setRequestCount(data.requestCount);
                } else {
                    setRequestCount((prev) => prev + 1);
                }
                stopRequestTiming();
            },

            permissionRequest: (msg: unknown) => {
                const data = msg as {
                    requestId: string;
                    toolUseId: string;
                    toolName: string;
                    input: unknown;
                    description: string;
                    suggestions: unknown[];
                };
                finalizeStreamingMessage();

                // Handle AskUserQuestion tool specially - open question modal instead
                if (data.toolName === "AskUserQuestion") {
                    const input = data.input as {
                        questions?: Array<{
                            header: string;
                            question: string;
                            options: Array<{ label: string; description?: string }>;
                            multiSelect?: boolean;
                        }>;
                    };
                    const questions = input.questions || [];
                    openModal("question", { questions, requestId: data.requestId });
                    return;
                }

                const request: PermissionRequest = {
                    requestId: data.requestId,
                    toolUseId: data.toolUseId,
                    toolName: data.toolName,
                    input: data.input as Record<string, unknown>,
                    description: data.description,
                    suggestions: data.suggestions as PermissionRequest["suggestions"],
                    status: "pending",
                    timestamp: Date.now(),
                };
                addPending(request);
                openModal("permission", { request });
            },

            setProcessing: (msg: unknown) => {
                const data = msg as { isProcessing: boolean };
                setProcessing(data.isProcessing);
                if (data.isProcessing) {
                    startRequestTiming();
                    didUpdateTodosRef.current = false;
                    clearTodos();
                } else {
                    stopRequestTiming();
                }
                if (!data.isProcessing) {
                    setStreamingMessageId(null);

                    const currentTodos = useChatStore.getState().todos;
                    const hasInProgress = currentTodos.some((t) => t.status === "in_progress");

                    if (hasInProgress) {
                        const updatedTodos = currentTodos.map((todo) =>
                            todo.status === "in_progress"
                                ? { ...todo, status: "completed" as const }
                                : todo,
                        );
                        setTodos(updatedTodos);
                        didUpdateTodosRef.current = true;
                    }

                    if (!didUpdateTodosRef.current) {
                        clearTodos();
                    }
                }
            },

            loading: (msg: unknown) => {
                const data = msg as { message?: string };
                console.log("Loading:", data.message);
            },

            clearLoading: () => {},

            user: (msg: unknown) => {
                const data = msg as {
                    message?: {
                        content?: string | Array<{ type: string; text?: string }>;
                    };
                };

                let content = "";
                if (typeof data.message?.content === "string") {
                    content = data.message.content;
                } else if (Array.isArray(data.message?.content)) {
                    content = data.message.content
                        .filter((block) => block.type === "text")
                        .map((block) => block.text || "")
                        .join("\n");
                }

                if (content.trim()) {
                    const commandMessage = {
                        id: `cmd-${Date.now()}`,
                        type: MessageType.System,
                        content: content.trim(),
                        timestamp: Date.now(),
                    };
                    addMessage(commandMessage as ChatMessage);
                }
            },

            error: (msg: unknown) => {
                const data = msg as { message: string; code?: string; recoverable?: boolean };
                finalizeStreamingMessage();
                showError("Error", data.message);

                const errorMessage = {
                    id: `error-${Date.now()}`,
                    type: MessageType.Error,
                    content: data.message,
                    timestamp: Date.now(),
                    code: data.code,
                    recoverable: data.recoverable,
                };
                addMessage(errorMessage as ChatMessage);
                setProcessing(false);
            },

            showInstallModal: () => {
                openModal("install");
            },

            showLoginModal: () => {
                openModal("login");
            },

            settingsUpdate: (msg: unknown) => {
                const data = msg as { settings: Record<string, unknown> };
                loadFromVSCode(data.settings);
            },

            conversationList: (msg: unknown) => {
                const data = msg as { conversations?: unknown[]; data?: unknown[] };
                const items = Array.isArray(data.conversations)
                    ? data.conversations
                    : Array.isArray(data.data)
                      ? data.data
                      : [];
                setConversationList(mapConversationList(items));
                setIsHistoryLoading(false);
            },

            conversationDeleted: (msg: unknown) => {
                const data = msg as { filename: string };
                setConversationList((prev) => prev.filter((item) => item.id !== data.filename));
                if (activeConversationId === data.filename) {
                    setActiveConversationId(null);
                }
            },

            conversationRenamed: (msg: unknown) => {
                const data = msg as { sessionId: string; newTitle: string };
                setConversationList((prev) =>
                    prev.map((item) =>
                        item.id === data.sessionId ? { ...item, title: data.newTitle } : item,
                    ),
                );
            },

            themeUpdate: () => {},

            restoreState: (msg: unknown) => {
                const data = msg as { state: unknown };
                if (!data.state || typeof data.state !== "object") {
                    return;
                }
                const state = data.state as RestoreStatePayload;
                if (state.conversationId) {
                    setActiveConversationId(state.conversationId);
                }
                if (Array.isArray(state.messages)) {
                    const restoredMessages = buildChatMessages(state.messages);
                    const totalCost =
                        typeof state.totalCost === "number" ? state.totalCost : undefined;
                    const totalTokens =
                        state.totalTokens &&
                        typeof state.totalTokens.input === "number" &&
                        typeof state.totalTokens.output === "number"
                            ? state.totalTokens
                            : undefined;
                    const lastMessage = restoredMessages[restoredMessages.length - 1];
                    const streamingId =
                        lastMessage && lastMessage.type === "assistant" && lastMessage.isStreaming
                            ? lastMessage.id
                            : null;
                    setStreamingMessageId(state.isProcessing === false ? null : streamingId);
                    const restoredTodos = findTodosInLastTurn(restoredMessages);
                    if (restoredTodos.length > 0) {
                        setTodos(restoredTodos);
                        // Mark that we've set todos during restore to prevent
                        // setProcessing(false) from clearing them
                        didUpdateTodosRef.current = true;
                    } else {
                        clearTodos();
                    }
                    hydrateConversation({
                        messages: restoredMessages,
                        sessionId: state.sessionId ?? null,
                        totalCost,
                        totalTokens,
                    });
                    setRequestCount(
                        restoredMessages.filter((message) => message.type === "user").length,
                    );
                    if (typeof state.isProcessing === "boolean") {
                        setProcessing(state.isProcessing);
                    }
                }
            },

            compacting: () => {},

            compactBoundary: () => {
                resetTokenTracking();
            },

            usageData: (msg: unknown) => {
                console.log("[useMessageHandlers] ✅ Received usageData message!");
                const data = msg as { data: UsageData };
                console.log("[useMessageHandlers] Usage data:", JSON.stringify(data.data, null, 2));
                useUsageStore.getState().setUsageData(data.data);
                console.log("[useMessageHandlers] Updated usage store");
            },

            usageError: (msg: unknown) => {
                console.log("[useMessageHandlers] ⚠️ Received usageError message!");
                const data = msg as { error: string };
                console.log("[useMessageHandlers] Error:", data.error);
                // Clear refresh state so UI is not stuck with spinner
                useUsageStore.getState().setRefreshing(false);
            },

            mcpServers: (msg: unknown) => {
                const message = msg as {
                    data: Record<
                        string,
                        {
                            type?: "http" | "sse" | "stdio";
                            command?: string;
                            args?: string[];
                            env?: Record<string, string>;
                            cwd?: string;
                            url?: string;
                            headers?: Record<string, string>;
                        }
                    >;
                };
                // Import servers into the MCP store
                const mcpStore = useMCPStore.getState();
                const servers = message.data || {};

                // Convert extension server format to MCP store format and import
                const serverConfigs = Object.entries(servers).map(([name, config]) => ({
                    id: name,
                    name,
                    type: config.type ?? (config.url ? "http" : "stdio"),
                    command: config.command,
                    args: config.args,
                    env: config.env,
                    cwd: config.cwd,
                    url: config.url,
                    headers: config.headers,
                    enabled: true,
                }));

                // Import servers (only adds new ones, doesn't duplicate)
                mcpStore.importServers(serverConfigs);
            },

            "opencode.sessions": (msg: unknown) => {
                const data = msg as {
                    sessions?: Array<{
                        id: string;
                        title: string;
                        directory: string;
                        time: {
                            created: number;
                            updated: number;
                        };
                        status?: string;
                    }>;
                    error?: string;
                    forStartup?: boolean;
                    append?: boolean; // 是否为追加模式（加载更多）
                };

                if (data.error) {
                    console.error("[useMessageHandlers] 加载会话列表失败:", data.error);
                    // 重置加载状态
                    useOpenCodeStore.getState().setIsLoadingMoreSessions(false);
                    return;
                }

                const sessions = data.sessions || [];
                console.log(
                    "[useMessageHandlers] 收到 OpenCode 会话列表:",
                    sessions.length,
                    "个会话",
                    "forStartup:",
                    data.forStartup,
                    "append:",
                    data.append,
                );

                // 将 OpenCode 会话格式转换为 OpenCodeSessionInfo 格式
                const sessionInfos = sessions.map((s) => ({
                    sessionId: s.id,
                    status: (() => {
                        const statusMap: Record<
                            string,
                            (typeof OpenCodeSessionStatus)[keyof typeof OpenCodeSessionStatus]
                        > = {
                            idle: OpenCodeSessionStatus.IDLE,
                            running: OpenCodeSessionStatus.RUNNING,
                            waiting: OpenCodeSessionStatus.WAITING,
                            completed: OpenCodeSessionStatus.COMPLETED,
                            error: OpenCodeSessionStatus.ERROR,
                        };
                        return statusMap[s.status || "idle"] || OpenCodeSessionStatus.IDLE;
                    })(),
                    title: s.title || "OpenCode Chat",
                    directory: s.directory || "",
                    createdAt: s.time?.created || Date.now(),
                    updatedAt: s.time?.updated || Date.now(),
                }));

                const store = useOpenCodeStore.getState();

                // forStartup 请求只用于恢复当前会话，不更新会话列表
                if (data.forStartup) {
                    console.log(
                        "[useMessageHandlers] forStartup 请求，只恢复当前会话，不更新会话列表",
                    );
                    // 如果有会话且当前没有选中的会话，选择最近的会话
                    if (sessionInfos.length > 0 && !store.currentSessionId) {
                        const recentSession = sessionInfos[0];
                        store.setCurrentSessionId(recentSession.sessionId);
                        console.log(
                            "[useMessageHandlers] 自动选择最近会话:",
                            recentSession.sessionId,
                        );
                    }
                    return;
                }

                // 根据 append 标志决定使用哪个方法
                if (data.append) {
                    // 追加模式：加载更多会话
                    store.appendSessions(sessionInfos);
                    console.log("[useMessageHandlers] 会话已追加到 store");
                } else {
                    // 非追加模式：替换现有会话列表
                    store.setSessions(sessionInfos);
                    console.log("[useMessageHandlers] 会话列表已更新到 store");
                }
            },

            // 处理 SSE 会话创建事件（新增会话同步到列表）
            "opencode.sessionCreatedFromSSE": (msg: unknown) => {
                const data = msg as {
                    session?: {
                        id: string;
                        title: string;
                        directory: string;
                        status?: string;
                        isFork?: boolean; // fork 会话标记
                        time?: {
                            created: number;
                            updated: number;
                        };
                    };
                };

                if (!data.session) {
                    console.warn("[useMessageHandlers] sessionCreatedFromSSE 没有会话数据");
                    return;
                }

                const s = data.session;
                console.log(
                    "[useMessageHandlers] SSE 会话创建事件:",
                    s.id,
                    s.title,
                    "isFork:",
                    s.isFork,
                );

                // 将会话信息转换为 OpenCodeSessionInfo 格式
                const sessionInfo: {
                    sessionId: string;
                    status: (typeof OpenCodeSessionStatus)[keyof typeof OpenCodeSessionStatus];
                    title: string;
                    directory: string;
                    createdAt: number;
                    updatedAt: number;
                } = {
                    sessionId: s.id,
                    status: (() => {
                        const statusMap: Record<
                            string,
                            (typeof OpenCodeSessionStatus)[keyof typeof OpenCodeSessionStatus]
                        > = {
                            idle: OpenCodeSessionStatus.IDLE,
                            running: OpenCodeSessionStatus.RUNNING,
                            waiting: OpenCodeSessionStatus.WAITING,
                            completed: OpenCodeSessionStatus.COMPLETED,
                            error: OpenCodeSessionStatus.ERROR,
                        };
                        return statusMap[s.status || "idle"] || OpenCodeSessionStatus.IDLE;
                    })(),
                    title: s.title || "OpenCode Chat",
                    directory: s.directory || "",
                    createdAt: s.time?.created || Date.now(),
                    updatedAt: s.time?.updated || Date.now(),
                };

                // 使用 addSession 方法将会话添加到列表
                const store = useOpenCodeStore.getState();
                store.addSession(sessionInfo);
                console.log("[useMessageHandlers] SSE 会话已添加到 store:", sessionInfo.sessionId);

                // 检查是否是 fork 会话（通过 isFork 标记识别）
                // fork 会话不需要自动加载历史消息，因为前端会在 sessionForked 事件中处理
                if (s.isFork) {
                    console.log(
                        "[useMessageHandlers] 检测到 fork 会话（isFork 标记），添加到跳过自动加载列表:",
                        s.id,
                    );
                    store.addSkipAutoLoad(s.id);
                }
            },

            "opencode.mcpConfigLoaded": (msg: unknown) => {
                const data = msg as {
                    config?: {
                        global?: { config: { mcp?: Record<string, any> }; path: string };
                        project?: { config: { mcp?: Record<string, any> }; path: string };
                        merged?: { mcp?: Record<string, any> };
                    };
                    error?: string;
                    source?: "global" | "project";
                };

                console.log("[useMessageHandlers] 收到 MCP 配置加载结果");
                if (data.error) {
                    console.error("[useMessageHandlers] MCP 配置加载错误:", data.error);
                    return;
                }

                if (!data.config) {
                    console.warn("[useMessageHandlers] MCP 配置为空");
                    return;
                }

                const { importFromConfig } = useOpenCodeMCPStore.getState();
                const source = data.source || "project";

                // 根据变更来源，导入对应来源的配置
                // importFromConfig 会保留其他来源的服务器
                if (source === "global" && data.config.global?.config?.mcp) {
                    console.log(
                        "[useMessageHandlers] 导入全局 MCP 服务器:",
                        Object.keys(data.config.global.config.mcp),
                    );
                    importFromConfig({ mcp: data.config.global.config.mcp }, "global");
                }
                if (source === "project" && data.config.project?.config?.mcp) {
                    console.log(
                        "[useMessageHandlers] 导入项目 MCP 服务器:",
                        Object.keys(data.config.project.config.mcp),
                    );
                    importFromConfig({ mcp: data.config.project.config.mcp }, "project");
                }

                // 如果是首次加载（没有 source），则导入合并后的配置
                if (!data.source && data.config.merged?.mcp) {
                    console.log(
                        "[useMessageHandlers] 首次加载，导入合并后的 MCP 服务器:",
                        Object.keys(data.config.merged.mcp),
                    );
                    importFromConfig({ mcp: data.config.merged.mcp }, "project");
                }

                console.log("[useMessageHandlers] MCP 服务器导入完成");
            },

            "opencode.mcpStatus": (msg: unknown) => {
                const data = msg as {
                    status?: Record<
                        string,
                        {
                            status: string;
                            error?: string;
                            tools?: string[];
                        }
                    >;
                    error?: string;
                };

                console.log("[useMessageHandlers] 收到 MCP 状态更新");
                if (data.error) {
                    console.error("[useMessageHandlers] MCP 状态错误:", data.error);
                    return;
                }

                if (!data.status) {
                    console.warn("[useMessageHandlers] MCP 状态为空");
                    return;
                }

                const { setServerStatus, importServers } = useOpenCodeMCPStore.getState();

                // 首先导入服务器配置
                const configs = Object.entries(data.status).map(([name, statusInfo]) => ({
                    id: name,
                    name,
                    enabled: statusInfo.status !== "disabled",
                    description: statusInfo.error || undefined,
                }));
                importServers(configs);

                // 然后更新每个服务器的连接状态
                Object.entries(data.status).forEach(([name, statusInfo]) => {
                    let status: "connected" | "disconnected" | "connecting" | "error" | "disabled" =
                        "disconnected";
                    const backendStatus = statusInfo.status;

                    if (backendStatus === "connected" || backendStatus === "ready") {
                        status = "connected";
                    } else if (backendStatus === "connecting" || backendStatus === "starting") {
                        status = "connecting";
                    } else if (backendStatus === "error" || backendStatus === "failed") {
                        status = "error";
                    } else if (backendStatus === "disabled") {
                        status = "disabled";
                    } else {
                        status = "disconnected";
                    }

                    console.log(
                        `[useMessageHandlers] 设置 MCP 服务器 ${name} 状态: ${status}${statusInfo.error ? ` (错误: ${statusInfo.error})` : ""}`,
                    );
                    setServerStatus(name, status, statusInfo.error);
                });

                console.log("[useMessageHandlers] MCP 状态更新完成");
            },

            "opencode.mcpAdded": (msg: unknown) => {
                const data = msg as {
                    name: string;
                    target?: "global" | "project";
                    error?: string;
                };

                console.log("[useMessageHandlers] 收到 MCP 添加结果:", data.name);
                if (data.error) {
                    console.error("[useMessageHandlers] MCP 添加失败:", data.error);
                    return;
                }

                console.log(
                    `[useMessageHandlers] MCP 服务器 ${data.name} 已添加到 ${data.target || "global"} 配置`,
                );
                // 添加成功后，重新加载 MCP 配置以获取最新状态
                // 前端的 store 已经在 McpConfigDialog 中更新了，这里不需要额外处理
            },

            "opencode.mcpServerDeleted": (msg: unknown) => {
                const data = msg as {
                    name: string;
                    target?: "global" | "project";
                    error?: string;
                };

                console.log("[useMessageHandlers] 收到 MCP 删除结果:", data.name);
                if (data.error) {
                    console.error("[useMessageHandlers] MCP 删除失败:", data.error);
                    return;
                }

                console.log(
                    `[useMessageHandlers] MCP 服务器 ${data.name} 已从 ${data.target || "global"} 配置中删除`,
                );
                // 删除成功后，前端的 store 已经在 McpConfigDialog 中更新了，这里不需要额外处理
            },

            claudeCliStatus: (msg: unknown) => {
                console.log("[useMessageHandlers] 收到 claudeCliStatus 消息:", msg);
                const data = msg as { installed: boolean; version?: string; error?: string };
                const { setClaudeCliStatus } = useSettingsStore.getState();
                console.log(
                    "[useMessageHandlers] 调用 setClaudeCliStatus:",
                    data.installed,
                    data.version,
                );
                setClaudeCliStatus(data.installed, data.version);
                if (!data.installed) {
                    console.warn("[useMessageHandlers] Claude CLI not installed:", data.error);
                } else {
                    console.log(
                        "[useMessageHandlers] Claude CLI installed, version:",
                        data.version,
                    );
                }
            },
        };

        return handlerMap as Record<string, (msg: unknown) => void>;
    }, [
        addMessage,
        updateMessage,
        setSessionId,
        setConnectionStatus,
        setProcessing,
        setTodos,
        clearTodos,
        updateTokens,
        updateSessionCost,
        resetTokenTracking,
        startRequestTiming,
        stopRequestTiming,
        setSubscriptionType,
        setRequestCount,
        setLastDurationMs,
        addPending,
        openModal,
        showError,
        loadFromVSCode,
        streamingMessageId,
        setStreamingMessageId,
        finalizeStreamingMessage,
        hydrateConversation,
        setConversationList,
        setIsHistoryLoading,
        setActiveConversationId,
        activeConversationId,
        costs.sessionCostUsd,
        sessionId,
    ]);

    return {
        handlers,
        pendingUsageRef,
        finalizeStreamingMessage,
    };
}
