import React, { useEffect, Suspense, useCallback, useMemo, useRef } from "react";

import { Header } from "./components/Header";
import { ChatContainer } from "./components/Chat/ChatContainer";
import { StatusBar } from "./components/Status/StatusBar";
import { ConversationHistory } from "./components/History";
import { WSLAlert } from "./components/Common";
import { ModeSwitchSkeleton } from "./components/Common/ChatSkeleton";
import {
    MCPModal,
    ModelSelectorModal,
    PermissionModal,
    InstallModal,
    // UsageModal,  // 禁用 API 速率限制功能
    ConversationInProgressModal,
    QuestionModal,
    SessionDetailsModal,
} from "./components/Modals";

// OpenCode imports
import OpenCodeChatView from "./components/OpenCode/ChatView";
import { NewSessionModeModal } from "./components/Modals/NewSessionModeModal";
import { OpenCodeConnectionModal } from "./components/Modals/OpenCodeConnectionModal";

import { useChatStore, useSettingsStore } from "./stores";
import { useOpenCodeStore } from "./stores/opencodeStore";
import {
    useSessionManagerStore,
    useActiveMode,
    useShowModeSelector,
    useIsSwitchingMode,
} from "./stores/sessionManagerStore";
import { useMessages } from "./hooks/useMessages";
import { useVSCode } from "./hooks/useVSCode";
import { useAppState } from "./hooks/useAppState";
import { useAppCallbacks } from "./hooks/useAppCallbacks";
import { useMessageHandlers } from "./hooks/useMessageHandlers";
import { ensureMarketplaceListener } from "./stores/marketplaceStore";
import { ensureSessionListener } from "./stores/sessionStore";
import { ensureWorkspaceListListener } from "./stores/opencodeStore";

import type { TokenUsage } from "./types";
import type { ConversationListItem } from "./types/history";
import { SessionMode, OpenCodeConnectionStatus } from "../shared/types/session";

// Install module-level message listeners before any component mounts so that
// messages arriving during startup (lastSessionLoaded, marketplaceLoaded, etc.)
// are not silently dropped even if the consuming components haven't rendered yet.
ensureMarketplaceListener();
ensureSessionListener();
ensureWorkspaceListListener();

function mapMessageToProps(m: ReturnType<typeof useChatStore.getState>["messages"][0]) {
    return {
        id: m.id,
        role:
            m.type === "user"
                ? ("user" as const)
                : m.type === "assistant" || m.type === "thinking"
                  ? ("assistant" as const)
                  : m.type === "error"
                    ? ("error" as const)
                    : ("tool" as const),
        messageType: m.type === "tool_use" || m.type === "tool_result" ? m.type : undefined,
        content: "content" in m ? (m as { content: string }).content : "",
        timestamp: new Date(m.timestamp),
        toolName: "toolName" in m ? (m as { toolName?: string }).toolName : undefined,
        toolUseId: "toolUseId" in m ? (m as { toolUseId?: string }).toolUseId : undefined,
        rawInput:
            "rawInput" in m ? (m as { rawInput?: Record<string, unknown> }).rawInput : undefined,
        status: "status" in m ? (m as { status?: string }).status : undefined,
        isError: "isError" in m ? (m as { isError?: boolean }).isError : undefined,
        hidden: "hidden" in m ? (m as { hidden?: boolean }).hidden : undefined,
        fileContentBefore:
            "fileContentBefore" in m
                ? (m as { fileContentBefore?: string }).fileContentBefore
                : undefined,
        fileContentAfter:
            "fileContentAfter" in m
                ? (m as { fileContentAfter?: string }).fileContentAfter
                : undefined,
        startLine: "startLine" in m ? (m as { startLine?: number }).startLine : undefined,
        startLines: "startLines" in m ? (m as { startLines?: number[] }).startLines : undefined,
        isStreaming: m.isStreaming,
        duration: "duration" in m ? (m as { duration?: number }).duration : undefined,
        tokens: "tokens" in m ? (m as { tokens?: number }).tokens : undefined,
        cacheReadTokens:
            "cacheReadTokens" in m
                ? (m as { cacheReadTokens?: number }).cacheReadTokens
                : undefined,
        cacheCreationTokens:
            "cacheCreationTokens" in m
                ? (m as { cacheCreationTokens?: number }).cacheCreationTokens
                : undefined,
        usage: "usage" in m ? (m as { usage?: TokenUsage }).usage : undefined,
    };
}

export const App: React.FC = () => {
    const vscode = useVSCode();
    const { postMessage, isVSCode } = vscode;

    const state = useAppState();
    const { chat, settings, ui, permission, local } = state;
    const { isHistoryOpen, setIsHistoryLoading } = local;

    // Session mode management
    const activeMode = useActiveMode();
    const showModeSelector = useShowModeSelector();
    const isSwitching = useIsSwitchingMode();
    const { switchMode, createNewSession, setShowModeSelector, setDefaultMode } =
        useSessionManagerStore();

    // OpenCode store access
    const opencodeSessions = useOpenCodeStore((state) => state.sessions);
    const opencodeMessages = useOpenCodeStore((state) => state.messages);
    const opencodeCurrentSessionId = useOpenCodeStore((state) => state.currentSessionId);
    // OpenCode 分页状态
    const opencodeHasMoreSessions = useOpenCodeStore((state) => state.hasMoreSessions);
    const opencodeIsLoadingMoreSessions = useOpenCodeStore((state) => state.isLoadingMoreSessions);
    const opencodeSessionsLimit = useOpenCodeStore((state) => state.sessionsLimit);
    const opencodeSetIsLoadingMoreSessions = useOpenCodeStore(
        (state) => state.setIsLoadingMoreSessions,
    );

    // 根据 activeMode 获取当前会话列表
    const currentConversationList = React.useMemo(() => {
        if (activeMode === SessionMode.OPENCODE) {
            // OpenCode 模式：返回 OpenCode 会话列表
            // 使用 session.title 作为标题，不依赖消息加载
            const list: ConversationListItem[] = [];
            opencodeSessions.forEach((session, sessionId) => {
                const messages = opencodeMessages.get(sessionId) || [];

                // 使用 session.title 作为标题（来自 listSessions API）
                const title = session.title || "OpenCode Chat";

                // 获取预览：优先从已加载的消息中获取，否则显示时间
                let preview = "";
                if (messages.length > 0) {
                    const firstUserMessage = messages.find((m) => m.role === "user");
                    if (firstUserMessage) {
                        preview = (firstUserMessage.parts[0] as any)?.text?.substring(0, 100) || "";
                    }
                }
                if (!preview) {
                    // 如果没有消息，使用时间作为预览
                    const date = new Date(session.updatedAt || session.createdAt);
                    preview = `Last active: ${date.toLocaleString()}`;
                }

                list.push({
                    id: sessionId,
                    title: title.length > 50 ? title.substring(0, 50) + "..." : title,
                    preview: preview || "OpenCode Chat",
                    messageCount: messages.length,
                    updatedAt: session.updatedAt || session.createdAt || Date.now(),
                    tags: [],
                });
            });

            // 按更新时间降序排序
            list.sort((a, b) => (b.updatedAt || 0) - (a.updatedAt || 0));

            return list;
        } else {
            // Claude Code 模式：返回 Claude Code 会话列表
            return local.conversationList;
        }
    }, [activeMode, opencodeSessions, opencodeMessages, local.conversationList]);

    // 当前活跃的会话 ID
    const currentActiveConversationId =
        activeMode === SessionMode.OPENCODE ? opencodeCurrentSessionId : local.activeConversationId;

    // 追踪已请求消息的会话，避免重复请求
    const loadedMessagesRef = useRef<Set<string>>(new Set());

    // OpenCode 连接状态
    const opencodeConnectionStatus = useOpenCodeStore((state) => state.connectionStatus);

    // 不需要自动加载消息的会话集合（fork 后的新会话）
    const skipAutoLoadMessages = useOpenCodeStore((state) => state.skipAutoLoadMessages);

    // Stable size primitives to avoid Map/Set reference churn in effect deps.
    // New Map/Set references are created on every Zustand action; using .size
    // as the dep means the effect only re-runs when the count actually changes,
    // which is when we'd want to scan for newly unloaded sessions anyway.
    const opencodeSessionsSize = opencodeSessions.size;
    const opencodeMessagesSize = opencodeMessages.size;
    const skipAutoLoadMessagesSize = skipAutoLoadMessages.size;

    // 后台加载会话消息数量（用于历史会话列表显示）
    useEffect(() => {
        if (activeMode !== SessionMode.OPENCODE) {
            return;
        }

        // 必须已连接到 OpenCode 服务器才能加载消息
        if (opencodeConnectionStatus !== OpenCodeConnectionStatus.CONNECTED) {
            console.log("[App] OpenCode 未连接，跳过后台加载消息");
            return;
        }

        // 【关键修复】如果正在创建新会话，不后台加载历史消息
        const storeState = useOpenCodeStore.getState();
        if (storeState.isCreatingNewChat) {
            console.log("[App] 正在创建新会话，跳过后台加载历史消息");
            return;
        }

        // Read current Maps from store snapshot to avoid stale closure issues.
        const { sessions: currentSessions, messages: currentMessages, skipAutoLoadMessages: currentSkip } = storeState;

        // 找出需要加载消息的会话（没有消息数据且未请求过，且不在跳过列表中）
        const sessionsToLoad: string[] = [];
        currentSessions.forEach((_, sessionId) => {
            // 跳过 fork 后的新会话（不需要自动加载消息）
            if (currentSkip.has(sessionId)) {
                return;
            }
            const messages = currentMessages.get(sessionId);
            if ((!messages || messages.length === 0) && !loadedMessagesRef.current.has(sessionId)) {
                sessionsToLoad.push(sessionId);
            }
        });

        if (sessionsToLoad.length === 0) {
            return;
        }

        // 标记为已请求，避免重复请求
        sessionsToLoad.forEach((id) => loadedMessagesRef.current.add(id));

        // 并行请求所有会话的消息（限制并发数为 3）
        console.log("[App] 后台加载会话消息数量:", sessionsToLoad.length, "个会话");

        const loadBatch = async (sessionIds: string[]) => {
            for (const sessionId of sessionIds) {
                try {
                    if (typeof window !== "undefined" && (window as any).vscode) {
                        (window as any).vscode.postMessage({
                            type: "opencode.getSessionMessages",
                            sessionId,
                        });
                        // 添加小延迟避免请求过快
                        await new Promise((resolve) => setTimeout(resolve, 100));
                    }
                } catch (err) {
                    console.warn("[App] 加载会话消息失败:", sessionId, err);
                }
            }
        };

        // 分批加载，每批 3 个
        for (let i = 0; i < sessionsToLoad.length; i += 3) {
            const batch = sessionsToLoad.slice(i, i + 3);
            loadBatch(batch);
        }
    }, [
        activeMode,
        opencodeSessionsSize,
        opencodeMessagesSize,
        opencodeConnectionStatus,
        skipAutoLoadMessagesSize,
    ]);

    const callbacks = useAppCallbacks({ state, vscode });

    const { handlers } = useMessageHandlers({
        streamingMessageId: local.streamingMessageId,
        setStreamingMessageId: local.setStreamingMessageId,
        setSubscriptionType: local.setSubscriptionType,
        setRequestCount: local.setRequestCount,
        setLastDurationMs: local.setLastDurationMs,
        setConversationList: local.setConversationList,
        setIsHistoryLoading: local.setIsHistoryLoading,
        setActiveConversationId: local.setActiveConversationId,
        activeConversationId: local.activeConversationId,
    });

    useMessages({
        enabled: true,
        handlers,
        onUnhandledMessage: (msg) => {
            const silentTypes = [
                "opencode.teamModeReady", "opencode.teamExited",
                "pinCountLoaded", "sessionHmacKey",
                "opencode.messageComplete", "opencode.sessionIdle",
                "sessionBindingChanged",       // R4.5 M3-6: handled by ChatView useEffect
                "openTabsRestored",            // R4.5 M3-6: handled by App useEffect
                "opencode.workspaceListUpdated", // Phase 5: handled by App useEffect
                "teamSwitchProgress",          // R4.5 M3-2: handled by ChatView
                "teamEnded",                   // R4.5: team session ended
                "teamStarted",                 // R4.5: team session started
                "opencode.globalDisposed",     // server-side global disposal
                "opencode.projectUpdated",     // project config updated
            ];
            if (msg?.type && silentTypes.includes(msg.type)) return;
            console.warn("Unhandled message:", msg);
        },
    });

    // WSL alert disabled - no longer showing Windows WSL warning
    useEffect(() => {
        // WSL alert has been disabled as per user request
        local.setShowWSLAlert(false);
    }, [local]);

    // Claude CLI 检测状态
    const claudeCliInstalled = useSettingsStore((s) => s.claudeCliInstalled);
    const claudeCliChecking = useSettingsStore((s) => s.claudeCliChecking);
    const setClaudeCliChecking = useSettingsStore((s) => s.setClaudeCliChecking);

    // 调试日志：打印当前状态
    useEffect(() => {
        console.log("[App] Claude CLI 状态:", {
            activeMode,
            claudeCliInstalled,
            claudeCliChecking,
            isClaudeCode: activeMode === SessionMode.CLAUDE_CODE,
        });
    }, [activeMode, claudeCliInstalled, claudeCliChecking]);

    // 模式切换时检测 Claude CLI（延迟检测，让视图先加载）
    useEffect(() => {
        console.log("[App] Claude CLI 检测 useEffect 触发:", {
            activeMode,
            isClaudeCode: activeMode === SessionMode.CLAUDE_CODE,
            claudeCliInstalled,
            claudeCliChecking,
            shouldCheck:
                activeMode === SessionMode.CLAUDE_CODE &&
                claudeCliInstalled === null &&
                !claudeCliChecking,
        });

        if (activeMode === SessionMode.CLAUDE_CODE) {
            if (claudeCliInstalled === null && !claudeCliChecking) {
                // 延迟 500ms 让视图先渲染完成
                const timer = setTimeout(() => {
                    console.log("[App] ClaudeCode 视图加载完成，开始检测 Claude CLI...");
                    setClaudeCliChecking(true);
                    postMessage({ type: "checkClaudeCli" });
                }, 500);
                return () => clearTimeout(timer);
            }
        }
    }, [activeMode, claudeCliInstalled, claudeCliChecking, setClaudeCliChecking, postMessage]);

    // 重新检测 Claude CLI
    const handleRecheckCli = useCallback(() => {
        console.log("[App] 重新检测 Claude CLI...");
        setClaudeCliChecking(true);
        postMessage({ type: "checkClaudeCli" });
    }, [setClaudeCliChecking, postMessage]);

    // 防止 requestState 在短时间内被重复发送（restoreState 触发 re-render 导致 postMessage ref 变化）
    const lastRequestStateRef = React.useRef(0);
    const requestStateDebounced = React.useCallback(() => {
        const now = Date.now();
        if (now - lastRequestStateRef.current < 3000) {
            return;
        }
        lastRequestStateRef.current = now;
        postMessage({ type: "requestState" });
    }, [postMessage]);

    useEffect(() => {
        if (isVSCode) {
            lastRequestStateRef.current = Date.now();
            postMessage({ type: "requestState" });
            postMessage({ type: "getSettings" });
            // R4.5 M3-6：启动握手
            //   1. 拉 HMAC key 用于后续 switchSession 签名
            //   2. 拉 openTabs 的 SessionBinding，恢复 Tab 的 team 信息
            postMessage({ type: "getSessionHmacKey" });
            postMessage({ type: "getOpenTabsBindings" });
        }
    }, [isVSCode, postMessage]);

    // Request state when window regains focus to sync processing state
    useEffect(() => {
        if (!isVSCode) return;

        const handleFocus = () => {
            requestStateDebounced();
        };

        window.addEventListener("focus", handleFocus);
        return () => window.removeEventListener("focus", handleFocus);
    }, [isVSCode, requestStateDebounced]);

    useEffect(() => {
        // 只在 Claude Code 模式下请求会话列表
        // OpenCode 模式的会话列表由 opencodeStore 管理，不需要额外请求
        if (isVSCode && isHistoryOpen && activeMode !== SessionMode.OPENCODE) {
            setIsHistoryLoading(true);
            postMessage({ type: "getConversationList" });
        }
    }, [isVSCode, isHistoryOpen, postMessage, setIsHistoryLoading, activeMode]);

    // Sync isProcessing state to extension for title bar button state
    useEffect(() => {
        if (isVSCode) {
            postMessage({
                type: "updateProcessingContext",
                isProcessing: chat.isProcessing,
            });
        }
    }, [chat.isProcessing, isVSCode, postMessage]);

    // Handle mode selection - 移到 useEffect 之前，避免初始化顺序问题
    const handleModeSelect = useCallback(
        async (mode: SessionMode) => {
            console.log("[App:handleModeSelect] 🔵 开始执行，目标模式:", mode);
            const timestamp = Date.now();

            // 对于 OpenCode 模式，先设置 isCreatingNewChat 标志，防止 ChatView 加载历史会话
            if (mode === SessionMode.OPENCODE) {
                const { useOpenCodeStore } = await import("./stores/opencodeStore");
                const beforeValue = useOpenCodeStore.getState().isCreatingNewChat;
                useOpenCodeStore.getState().setIsCreatingNewChat(true);
                const afterValue = useOpenCodeStore.getState().isCreatingNewChat;
                console.log("[App:handleModeSelect] 🟢 isCreatingNewChat 变更:", {
                    timestamp,
                    before: beforeValue,
                    after: afterValue,
                });
            }

            console.log("[App:handleModeSelect] 🟡 准备调用 switchMode");
            await switchMode(mode);
            console.log("[App:handleModeSelect] 🟡 switchMode 完成，准备调用 createNewSession");
            await createNewSession(mode);
            console.log("[App:handleModeSelect] 🟢 createNewSession 完成");
            setShowModeSelector(false);
        },
        [switchMode, createNewSession, setShowModeSelector],
    );

    // Handle new chat - 直接在当前模式创建新对话，移到 useEffect 之前
    const handleNewChatWithMode = useCallback(async () => {
        if (activeMode === SessionMode.CLAUDE_CODE) {
            // 重置聊天状态（消息、tokens、costs等）
            state.chatActions.resetChat();
            // 清除当前活跃的对话 ID
            local.setActiveConversationId(null);
            // 重置请求计数
            local.setRequestCount(0);
            // 清除持续时间
            local.setLastDurationMs(null);
            // 清除待办事项
            state.chatActions.clearTodos();
            await createNewSession(activeMode);
        } else {
            // OpenCode 模式：立即创建新会话
            console.log("[App] OpenCode 模式：创建新会话");
            await createNewSession(activeMode);
        }
    }, [activeMode, state.chatActions, local, createNewSession]);

    // Handle mode switch - 显示模式选择对话框
    const handleSwitchMode = useCallback(() => {
        setShowModeSelector(true);
    }, [setShowModeSelector]);

    // Handle OpenCode error messages and extension commands
    useEffect(() => {
        // 防止 newChat 命令在短时间内被重复执行
        let lastNewChatTime = 0;
        const NEW_CHAT_DEBOUNCE_MS = 2000;

        const handleMessage = (event: MessageEvent) => {
            const message = event.data;
            if (message && message.type === "opencode.error" && message.showConnectionConfig) {
                // 显示连接配置对话框
                state.uiActions.openModal("opencode_connection");
            }
            // 处理来自扩展的切换模式消息
            if (message && message.type === "switchMode" && message.mode === "opencode") {
                console.log("[App] 收到切换到 OpenCode 模式的消息");
                handleModeSelect(SessionMode.OPENCODE);
            }
            // 处理来自扩展的 opencode.connectAndCreateSession 消息
            if (message && message.type === "opencode.connectAndCreateSession") {
                console.log("[App] 收到 OpenCode 连接和创建会话消息");
                // 切换到 OpenCode 模式并创建会话
                handleModeSelect(SessionMode.OPENCODE);
            }
            // 处理切换到 Claude Code GUI 的消息
            if (message && message.type === "switchToClaudeGui") {
                console.log("[App] 收到切换到 Claude Code GUI 消息");
                handleModeSelect(SessionMode.CLAUDE_CODE);
                // 创建新会话
                handleNewChatWithMode();
            }
            // 处理来自 VSCode 标题栏的 toggleHistory 命令
            if (message && message.type === "toggleHistory") {
                console.log("[App] 收到 toggleHistory 命令");
                callbacks.handleToggleHistory();
            }
            // 处理来自 VSCode 标题栏的 newChat 命令（加去重防洪泛）
            if (message && message.type === "newChat") {
                const now = Date.now();
                if (now - lastNewChatTime < NEW_CHAT_DEBOUNCE_MS) {
                    console.log("[App] 忽略重复 newChat 命令（距上次", now - lastNewChatTime, "ms）");
                    return;
                }
                lastNewChatTime = now;
                console.log("[App] 收到 newChat 命令");
                handleNewChatWithMode();
            }

            // R4.5 M3-6：启动握手响应
            //   sessionHmacKey —— 缓存 key 到 sessionHmacClient
            //   openTabsRestored —— 把每个 binding 的 teamName/versionChannel/sessionDirectory
            //                       写入 opencodeStore.sessions Map，teamModeState 自动派生
            if (message && message.type === "sessionHmacKey" && typeof message.keyBase64 === "string") {
                (async () => {
                    try {
                        const { cacheSessionHmacKey } = await import("./utils/sessionHmacClient");
                        await cacheSessionHmacKey(message.keyBase64 as string);
                        console.log("[App] R4.5 M3-6: sessionHmacKey 已缓存");
                    } catch (err) {
                        console.warn("[App] R4.5 M3-6: 缓存 sessionHmacKey 失败", err);
                    }
                })();
            }

            if (message && message.type === "openTabsRestored" && Array.isArray(message.bindings)) {
                (async () => {
                    try {
                        const { useOpenCodeStore } = await import("./stores/opencodeStore");
                        const bindings = message.bindings as Array<{
                            sessionId: string;
                            teamName?: string;
                            teamDir?: string;
                            sessionDirectory?: string;
                            versionChannel?: "stable" | "latest" | "user";
                            createdAt?: number;
                            workspaceUri?: string;
                        }>;
                        const activeSessionId =
                            typeof message.activeSessionId === "string"
                                ? (message.activeSessionId as string)
                                : null;
                        useOpenCodeStore.getState().batchRestoreTabs(bindings, activeSessionId);
                        console.log("[App] R4.5 M3-6: openTabsRestored ok, bindings:", bindings.length);
                    } catch (err) {
                        console.warn("[App] R4.5 M3-6: 恢复 openTabs 失败", err);
                    }
                })();
            }

            // Phase 5：扩展侧推送 workspaceFolders 列表
            if (message && (message.type === "workspaceListUpdated" || message.type === "opencode.workspaceListUpdated") && Array.isArray(message.workspaces)) {
                (async () => {
                    try {
                        const { useOpenCodeStore } = await import("./stores/opencodeStore");
                        const store = useOpenCodeStore.getState();
                        store.setWorkspaceList(message.workspaces);
                    } catch (err) {
                        console.warn("[App] Phase 5: 处理 workspaceListUpdated 失败", err);
                    }
                })();
            }
        };

        window.addEventListener("message", handleMessage);
        return () => window.removeEventListener("message", handleMessage);
    }, [state.uiActions, callbacks, handleNewChatWithMode, handleModeSelect]);

    // Handle conversation load - 根据模式使用不同的逻辑
    const handleConversationLoad = useCallback(
        (id: string) => {
            if (activeMode === SessionMode.OPENCODE) {
                // OpenCode 模式：切换会话并加载历史消息
                console.log("[App] OpenCode 切换到会话:", id);

                // 获取该会话的当前消息
                const messages = useOpenCodeStore.getState().messages.get(id) || [];

                // 切换会话
                useOpenCodeStore.getState().setCurrentSessionId(id);

                // 如果没有消息，请求加载历史消息
                if (
                    messages.length === 0 &&
                    typeof window !== "undefined" &&
                    (window as any).vscode
                ) {
                    console.log("[App] 会话没有消息，请求加载历史消息:", id);
                    (window as any).vscode.postMessage({
                        type: "opencode.getSessionMessages",
                        sessionId: id,
                    });
                }
            } else {
                // Claude Code 模式：使用原有的逻辑
                callbacks.handleConversationLoad(id);
            }
        },
        [activeMode, callbacks.handleConversationLoad],
    );

    // Handle conversation delete - 根据模式使用不同的逻辑
    const handleConversationDelete = useCallback(
        (id: string) => {
            if (activeMode === SessionMode.OPENCODE) {
                // OpenCode 模式：调用后端 API 删除会话
                console.log("[App] 删除 OpenCode 会话:", id);
                if (typeof window !== "undefined" && (window as any).vscode) {
                    (window as any).vscode.postMessage({
                        type: "opencode.deleteSession",
                        sessionId: id,
                    });
                }
                // 同时从前端 store 中移除（后端删除成功后也会触发 sessionDeleted 消息）
                useOpenCodeStore.getState().removeSession(id);
            } else {
                // Claude Code 模式：使用原有的逻辑
                callbacks.handleConversationDelete(id);
            }
        },
        [activeMode, callbacks.handleConversationDelete],
    );

    // Handle conversation rename - 根据模式使用不同的逻辑
    const handleConversationRename = useCallback(
        (id: string, newTitle: string) => {
            if (activeMode === SessionMode.OPENCODE) {
                // OpenCode 模式：调用后端 API 重命名会话
                console.log("[App] 重命名 OpenCode 会话:", id, "新标题:", newTitle);
                if (typeof window !== "undefined" && (window as any).vscode) {
                    (window as any).vscode.postMessage({
                        type: "opencode.renameSession",
                        sessionId: id,
                        title: newTitle,
                    });
                }
                // 同时更新前端 store（后端重命名成功后也会触发 sessionRenamed 消息）
                useOpenCodeStore.getState().updateSession(id, {
                    title: newTitle,
                    updatedAt: Date.now(),
                });
            } else {
                // Claude Code 模式：调用后端 API 重命名会话
                console.log("[App] 重命名 ClaudeCode 会话:", id, "新标题:", newTitle);
                if (typeof window !== "undefined" && (window as any).vscode) {
                    (window as any).vscode.postMessage({
                        type: "renameConversation",
                        sessionId: id,
                        newTitle: newTitle,
                    });
                }
            }
        },
        [activeMode],
    );

    // Session Details Modal state
    const [sessionDetailsModal, setSessionDetailsModal] = React.useState<{
        isOpen: boolean;
        sessionId: string;
        sessionTitle: string;
    }>({ isOpen: false, sessionId: "", sessionTitle: "" });

    // Handle conversation view details - OpenCode 模式专用
    const handleConversationViewDetails = useCallback(
        (id: string, title: string) => {
            if (activeMode === SessionMode.OPENCODE) {
                console.log("[App] 查看 OpenCode 会话详情:", id, title);
                setSessionDetailsModal({
                    isOpen: true,
                    sessionId: id,
                    sessionTitle: title,
                });
            }
        },
        [activeMode],
    );

    // Handle load more sessions - OpenCode 模式分页加载
    // 参考 palot 实现：每次增加 limit，然后请求所有会话（替换而非追加）
    const handleLoadMoreSessions = useCallback(() => {
        if (
            activeMode === SessionMode.OPENCODE &&
            opencodeHasMoreSessions &&
            !opencodeIsLoadingMoreSessions
        ) {
            // 计算新的 limit（当前 limit + 每页大小 5）
            const nextLimit = opencodeSessionsLimit + 5;
            console.log(
                "[App] 加载更多 OpenCode 会话, 当前 limit:",
                opencodeSessionsLimit,
                "下一个 limit:",
                nextLimit,
            );
            opencodeSetIsLoadingMoreSessions(true);
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "opencode.listSessions",
                    limit: nextLimit, // 使用递增后的 limit
                    roots: true,
                    append: false, // 不使用追加模式，直接替换
                    isLoadMore: true, // 标记为加载更多（用于更新 limit）
                });
            }
        }
    }, [
        activeMode,
        opencodeHasMoreSessions,
        opencodeIsLoadingMoreSessions,
        opencodeSessionsLimit,
        opencodeSetIsLoadingMoreSessions,
    ]);

    // Handle close history - 关闭历史时检查当前会话是否存在
    const handleCloseHistory = useCallback(() => {
        console.log("[App] handleCloseHistory 被调用");
        local.setIsHistoryOpen(false);

        // OpenCode 模式：不再自动创建会话
        // 会话将在用户发送第一条消息时延迟创建（参照 Claude Code 模式）
        if (activeMode === SessionMode.OPENCODE) {
            console.log("[App] OpenCode 模式：关闭历史，不自动创建会话");
        }
    }, [activeMode, local]);

    const session = useChatStore.getState().currentSessionId
        ? {
              id: useChatStore.getState().currentSessionId || "",
              name: "Current Session",
              startedAt: new Date(),
              messageCount: chat.messages.length,
          }
        : null;

    const totalTokens =
        chat.tokens.cumulative.totalInputTokens + chat.tokens.cumulative.totalOutputTokens;

    // 稳定化 onConnectionChange 回调，配合 ChatView 的 React.memo 避免无效重渲染
    const handleOpenCodeConnectionChange = useCallback((_status: string) => {}, []);

    return (
        <div
            className={`flex flex-col h-screen bg-background text-white font-sans selection:bg-orange-500/30 app-mode-${activeMode}`}
        >
            {/* 模式切换时的骨架屏遮罩 */}
            {isSwitching && (
                <div className="absolute inset-0 z-50">
                    <ModeSwitchSkeleton
                        mode={activeMode === SessionMode.OPENCODE ? "opencode" : "claude"}
                    />
                </div>
            )}

            {local.showWSLAlert && (
                <WSLAlert
                    onDismiss={() => local.setShowWSLAlert(false)}
                    onConfigure={callbacks.handleWSLConfigure}
                />
            )}

            {/* Header hidden - buttons moved to VSCode title bar */}
            {/* <Header
                session={session}
                onNewChat={handleNewChatWithMode}
                onSwitchMode={handleSwitchMode}
                onSwitchToCannbot={() => {
                    postMessage({ type: "switchToCannbot" });
                }}
                onToggleHistory={callbacks.handleToggleHistory}
                isHistoryOpen={isHistoryOpen}
                // onOpenUsage={() => state.uiActions.openModal("usage")}  // 禁用 API 速率限制功能
                onShowConversationInProgressModal={(actionType) =>
                    state.uiActions.openModal("conversation_in_progress", { actionType })
                }
            /> */}

            <ConversationHistory
                isOpen={isHistoryOpen}
                onClose={handleCloseHistory}
                onConversationLoad={handleConversationLoad}
                onConversationDelete={handleConversationDelete}
                onConversationRename={handleConversationRename}
                onConversationViewDetails={handleConversationViewDetails}
                conversations={currentConversationList}
                isLoading={local.isHistoryLoading}
                activeConversationId={currentActiveConversationId}
                mode={activeMode === SessionMode.OPENCODE ? "opencode" : "claude"}
                hasMore={activeMode === SessionMode.OPENCODE ? opencodeHasMoreSessions : false}
                isLoadingMore={
                    activeMode === SessionMode.OPENCODE ? opencodeIsLoadingMoreSessions : false
                }
                onLoadMore={handleLoadMoreSessions}
            />

            {/* 条件渲染：根据模式显示不同的聊天组件 */}
            <Suspense
                fallback={
                    <ModeSwitchSkeleton
                        mode={activeMode === SessionMode.OPENCODE ? "opencode" : "claude"}
                    />
                }
            >
                {activeMode === SessionMode.OPENCODE ? (
                    <OpenCodeChatView
                        directory={undefined}
                        onConnectionChange={handleOpenCodeConnectionChange}
                    />
                ) : (
                    <ChatContainer
                        messages={chat.messages.map((msg) => {
                            return mapMessageToProps(msg);
                        })}
                        isProcessing={chat.isProcessing}
                        todos={chat.todos}
                        currentModel={settings.selectedModel}
                        planMode={settings.planMode}
                        thinkingMode={settings.thinkingMode}
                        yoloMode={settings.yoloMode}
                        sessionId={useChatStore.getState().currentSessionId}
                        requestStartTime={chat.requestStartTime}
                        totalTokens={totalTokens}
                        // sessionCostUsd={chat.costs.sessionCostUsd}  // 隐藏成本显示
                        lastDurationMs={local.lastDurationMs}
                        onSendMessage={callbacks.handleSendMessage}
                        onStop={callbacks.handleStopProcessing}
                        onModelChange={callbacks.handleModelChange}
                        onPlanModeToggle={callbacks.handlePlanModeToggle}
                        onThinkingModeToggle={callbacks.handleThinkingModeToggle}
                        onYoloModeToggle={callbacks.handleYoloModeToggle}
                        onMcpAction={callbacks.handleMcpAction}
                        claudeCliStatus={{
                            installed: claudeCliInstalled,
                            checking: claudeCliChecking,
                        }}
                        onRecheckCli={handleRecheckCli}
                    />
                )}
            </Suspense>

            {/* StatusBar hidden - processing info shown in ChatContainer instead */}
            {/* <StatusBar
                isProcessing={chat.isProcessing}
                totalTokens={totalTokens}
                requestCount={local.requestCount}
                lastDurationMs={local.lastDurationMs}
                requestStartTime={chat.requestStartTime}
                subscriptionType={local.subscriptionType}
            /> */}

            {ui.activeModal === "mcp" && (
                <MCPModal
                    isOpen={true}
                    onClose={state.uiActions.closeModal}
                    servers={callbacks.mcpServers}
                    onAddServer={callbacks.handleMcpAddServer}
                    onDeleteServer={callbacks.handleMcpDeleteServer}
                    onToggleServer={callbacks.handleMcpToggleServer}
                />
            )}

            {ui.activeModal === "model" && (
                <ModelSelectorModal
                    isOpen={true}
                    onClose={state.uiActions.closeModal}
                    selectedModel={
                        settings.selectedModel === "claude-opus-4-5-20251101"
                            ? "opus"
                            : settings.selectedModel === "claude-haiku-4-5-20251001"
                              ? "haiku"
                              : "sonnet"
                    }
                    onSelectModel={(model) => {
                        const modelMap: Record<string, string> = {
                            opus: "claude-opus-4-5-20251101",
                            sonnet: "claude-sonnet-4-5-20250929",
                            haiku: "claude-haiku-4-5-20251001",
                        };
                        callbacks.handleModelChange(
                            modelMap[model] || "claude-sonnet-4-5-20250929",
                        );
                    }}
                    onConfigure={() => state.uiActions.openModal("settings")}
                />
            )}

            {ui.activeModal === "permission" && permission.pendingPermission && (
                <PermissionModal
                    isOpen={true}
                    onClose={state.uiActions.closeModal}
                    request={{
                        id: permission.pendingPermission.requestId,
                        toolName: permission.pendingPermission.toolName,
                        description: permission.pendingPermission.description,
                        input:
                            typeof permission.pendingPermission.input === "object" &&
                            permission.pendingPermission.input !== null
                                ? (permission.pendingPermission.input as Record<string, unknown>)
                                : {},
                    }}
                    onAllow={() =>
                        callbacks.handlePermissionResponse(
                            permission.pendingPermission!.requestId,
                            "allow",
                            false,
                        )
                    }
                    onDeny={() =>
                        callbacks.handlePermissionResponse(
                            permission.pendingPermission!.requestId,
                            "deny",
                            false,
                        )
                    }
                    onAlwaysAllow={(requestId, pattern) =>
                        callbacks.handlePermissionResponse(requestId, "allow", true, pattern)
                    }
                />
            )}

            {ui.activeModal === "install" && (
                <InstallModal isOpen={true} onClose={state.uiActions.closeModal} />
            )}

            {/* {ui.activeModal === "usage" && (  // 禁用 API 速率限制功能
                <UsageModal isOpen={true} onClose={state.uiActions.closeModal} />
            )} */}

            {ui.activeModal === "conversation_in_progress" && (
                <ConversationInProgressModal
                    isOpen={true}
                    onClose={state.uiActions.closeModal}
                    actionType={
                        (ui.modalProps.actionType as "new_chat" | "open_history") || "new_chat"
                    }
                />
            )}

            {ui.activeModal === "question" && (
                <QuestionModal
                    isOpen={true}
                    onClose={state.uiActions.closeModal}
                    questions={
                        (
                            ui.modalProps as {
                                questions?: Array<{
                                    header: string;
                                    question: string;
                                    options: Array<{ label: string; description?: string }>;
                                    multiSelect?: boolean;
                                }>;
                            }
                        )?.questions || []
                    }
                    requestId={(ui.modalProps as { requestId?: string })?.requestId || ""}
                    onSubmit={(requestId, selectedOptions) => {
                        callbacks.handleQuestionResponse(requestId, selectedOptions);
                    }}
                    onDeny={(requestId) => {
                        callbacks.handleQuestionDeny(requestId);
                    }}
                />
            )}

            {/* 新建会话模式选择对话框 */}
            <NewSessionModeModal
                isOpen={showModeSelector}
                onClose={() => setShowModeSelector(false)}
                onSelectMode={handleModeSelect}
                defaultMode={activeMode}
            />

            {/* OpenCode 连接配置对话框 */}
            {ui.activeModal === "opencode_connection" && (
                <OpenCodeConnectionModal
                    isOpen={true}
                    onClose={state.uiActions.closeModal}
                    onSave={async (config) => {
                        // 保存配置并重新尝试创建会话
                        postMessage({
                            type: "opencode.saveConfig",
                            ...config,
                        });
                        state.uiActions.closeModal();
                    }}
                    onTest={async (config) => {
                        return new Promise<boolean>((resolve) => {
                            const handler = (event: MessageEvent) => {
                                const data = event.data;
                                if (data?.type === "opencode.testResult") {
                                    window.removeEventListener("message", handler);
                                    resolve(data.success ?? false);
                                }
                            };
                            window.addEventListener("message", handler);
                            postMessage({
                                type: "opencode.testConnection",
                                ...config,
                            });
                        });
                    }}
                />
            )}

            {/* Session Details Modal - OpenCode 模式专用 */}
            <SessionDetailsModal
                isOpen={sessionDetailsModal.isOpen}
                onClose={() =>
                    setSessionDetailsModal({ isOpen: false, sessionId: "", sessionTitle: "" })
                }
                sessionId={sessionDetailsModal.sessionId}
                sessionTitle={sessionDetailsModal.sessionTitle}
            />
        </div>
    );
};

export default App;
