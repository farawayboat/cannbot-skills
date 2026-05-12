/**
 * OpenCode Chat View
 *
 * OpenCode 模式的主聊天视图组件
 * 从 Palot apps/desktop/src/renderer/components/chat/chat-view.tsx 适配
 *
 * @module components/OpenCode/ChatView
 */

import { AlertCircle, LayoutGrid, Loader2, X } from "lucide-react";
import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, useTransition } from "react";
import { useShallow } from "zustand/react/shallow";
import { OpenCodeConnectionStatus, OpenCodeFileAttachment, OpenCodeMessage, OpenCodePartType, OpenCodeSessionInfo, OpenCodeSessionStatus, OpenCodeTextPart, SessionMode } from "../../../shared/types/session";
import logoBlack from "../../assets/cannbot-icon-black.png";
import logoWhite from "../../assets/cannbot-icon-white.png";
import { useSessionDiff } from "../../hooks/useSessionDiff";
import { useSessionDraft } from "../../hooks/useSessionDraft";
import { useSessionRevert } from "../../hooks/useSessionRevert";
import { useTheme } from "../../hooks/useTheme";
import { computeContextUsage } from "../../lib/session-metrics";
import { useOpenCodeMCPStore } from "../../stores/opencodeMcpStore";
import {
    useOpenCodeProviders,
    useOpenCodeSelectedModel,
    useOpenCodeStore,
    useStreamingVersion,
} from "../../stores/opencodeStore";
import { getGlobalDeltaBatcher, resetGlobalDeltaBatcher } from "../../lib/event-batcher";
import {
    applyStreamingDelta,
    clearStreamingPartsForSession,
    flushStreamingParts,
    getStreamingPart,
    getStreamingPartsForSession,
    updateStreamingPart,
} from "../../stores/streaming";
import { useSessionManagerStore } from "../../stores/sessionManagerStore";
import { useChatStore } from "../../stores/chatStore";

import { HomeShell } from "../Home";
import { ModeSwitcher } from "../shared/ModeSwitcher";
import { ChatPermissionFlow } from "./ChatPermission";
import { ChatQuestionFlow } from "./ChatQuestion";
import { ChatTurn } from "./ChatTurn";
import { ConnectProviderDialog } from "./ConnectProviderDialog";
import { McpConfigDialog } from "./McpConfigDialog";
import { McpStatusPanel } from "./McpStatusPanel";
import { PromptInput, type PromptInputHandle } from "./PromptInput";
import { PromptToolbar } from "./PromptToolbar";
import { ReviewPanel } from "./Review";
import { SessionTabBar } from "./SessionTabBar";
import { SessionTaskList } from "./SessionTaskList";
import { SkillPickerDialog } from "./SkillPickerDialog";
import { TeamPickerDialog } from "./TeamPickerDialog";
import { StatusBar } from "./StatusBar";
import { SwitchingStatusBar, type SwitchingPhase } from "./SwitchingStatusBar";
import { SwitchProgressBar, type SwitchProgressPhase } from "./SwitchProgressBar";
import { ParallelRunningIndicator } from "./ParallelRunningIndicator";
import { UserAllowlistManager } from "../../components/Modals/UserAllowlistManager";
// ============================================================================
// Types
// ============================================================================

export interface ChatViewProps {
    /** 工作目录 */
    directory?: string;
    /** 连接状态变化回调 */
    onConnectionChange?: (status: string) => void;
}

// ============================================================================
// Helper Functions
// ============================================================================

/** 内置 slash command 列表（这些不是 skill） */
const BUILT_IN_SLASH_COMMANDS = new Set([
    "undo",
    "redo",
    "compact",
    "fork",
    "skills",
    "clear",
    "help",
    "init",
    "review",
    "connect",
])

/**
 * 提取项目名称
 */
function extractProjectName(directory: string): string {
    const parts = directory.split(/[/\\]/);
    return parts[parts.length - 1] || directory;
}

/**
 * 格式化错误消息
 * 将 JSON 格式的错误转为 "ErrorName: message" 形式，纯格式化不做翻译
 *
 * 示例:
 *   {"name":"MessageAbortedError","data":{"message":"The operation was aborted."}}
 *   -> "MessageAbortedError: The operation was aborted."
 */
function formatErrorMessage(error: unknown): string {
    if (error === null || error === undefined) return "Unknown error";

    // 字符串：可能是纯文本或 JSON
    if (typeof error === "string") {
        const trimmed = error.trim();
        if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
            try {
                return formatErrorObject(JSON.parse(trimmed));
            } catch {
                return trimmed;
            }
        }
        return trimmed;
    }

    // Error 实例
    if (error instanceof Error) {
        return `${error.name}: ${error.message}`;
    }

    // 普通对象
    if (typeof error === "object") {
        return formatErrorObject(error as Record<string, unknown>);
    }

    return String(error);
}

function formatErrorObject(obj: Record<string, unknown>): string {
    const name = String(obj.name || "");
    const data = obj.data as Record<string, unknown> | undefined;
    const msg =
        (typeof obj.message === "string" ? obj.message : "") ||
        (typeof data?.message === "string" ? data.message : "");

    if (name && msg) return `${name}: ${msg}`;
    if (name) return name;
    if (msg) return msg;
    return JSON.stringify(obj);
}

// ============================================================================
// Error Boundary
// ============================================================================

interface ErrorBoundaryState {
    hasError: boolean;
    error: Error | null;
}

interface ErrorBoundaryProps {
    children: React.ReactNode;
    fallback?: React.ReactNode;
}

class ChatViewErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
    private errorCountRef: { count: number; lastMessage: string } = { count: 0, lastMessage: "" };

    constructor(props: ErrorBoundaryProps) {
        super(props);
        this.state = { hasError: false, error: null };
    }

    static getDerivedStateFromError(error: Error): ErrorBoundaryState {
        // Only log if it's a different error (prevent log spam from repeated same error)
        console.error('[ChatViewErrorBoundary] 捕获到错误:', error);
        return { hasError: true, error };
    }

    componentDidCatch(error: Error, errorInfo: React.ErrorInfo) {
        // Dedup: only log detailed info if it's a new error or count is low
        if (this.errorCountRef.lastMessage !== error.message) {
            this.errorCountRef.count = 1;
            this.errorCountRef.lastMessage = error.message;
            console.error('[ChatViewErrorBoundary] 错误详情:', {
                error: error.message,
                stack: error.stack,
                componentStack: errorInfo.componentStack
            });
        } else {
            this.errorCountRef.count++;
            if (this.errorCountRef.count <= 3 || this.errorCountRef.count % 10 === 0) {
                console.warn(`[ChatViewErrorBoundary] 相同错误重复 ${this.errorCountRef.count} 次: ${error.message}`);
            }
        }
    }

    render() {
        if (this.state.hasError) {
            // If the same error repeats many times, render a minimal fallback to avoid log spam
            if (this.errorCountRef.count > 20) {
                return this.props.fallback || (
                    <div className="flex flex-col items-center justify-center h-full p-8 text-center">
                        <AlertCircle className="w-12 h-12 text-destructive mb-4" />
                        <h2 className="text-lg font-semibold mb-2">渲染出错</h2>
                        <p className="text-sm text-muted-foreground mb-4">
                            同一错误重复 {this.errorCountRef.count} 次
                        </p>
                        <button
                            onClick={() => {
                                this.errorCountRef.count = 0;
                                this.errorCountRef.lastMessage = "";
                                this.setState({ hasError: false, error: null });
                                window.location.reload();
                            }}
                            className="px-4 py-2 bg-primary text-primary-foreground rounded-md hover:bg-primary/90"
                        >
                            重新加载
                        </button>
                    </div>
                );
            }
            return this.props.fallback || (
                <div className="flex flex-col items-center justify-center h-full p-8 text-center">
                    <AlertCircle className="w-12 h-12 text-destructive mb-4" />
                    <h2 className="text-lg font-semibold mb-2">渲染出错</h2>
                    <p className="text-sm text-muted-foreground mb-4">
                        {this.state.error?.message || '未知错误'}
                    </p>
                    <button
                        onClick={() => {
                            this.errorCountRef.count = 0;
                            this.errorCountRef.lastMessage = "";
                            this.setState({ hasError: false, error: null });
                            window.location.reload();
                        }}
                        className="px-4 py-2 bg-primary text-primary-foreground rounded-md hover:bg-primary/90"
                    >
                        重新加载
                    </button>
                </div>
            );
        }

        return this.props.children;
    }
}

// ============================================================================
// Main Component
// ============================================================================

export const ChatView: React.FC<ChatViewProps> = ({ directory, onConnectionChange }) => {
    // ================================================================
    // 性能优化：使用 useShallow 合并相关的 Zustand 订阅
    // 这样可以减少不必要的重新渲染
    // ================================================================

    // 核心会话状态——分离订阅，避免不相关字段变更引发整体重渲染
    const currentSessionId = useOpenCodeStore((state) => state.currentSessionId);
    // 仅订阅 sessions 的数量（标量），session 内部状态变化不触发 ChatView 重渲染
    const sessionsSize = useOpenCodeStore((state) => state.sessions.size);
    // 仅订阅当前 session 的分页状态，避免后台 session 加载历史消息时触发 ChatView 重渲染
    const messagesPagination = useOpenCodeStore(
        useShallow((state) => {
            const sid = state.activeTabId ?? state.currentSessionId;
            if (!sid) return null;
            return state.messagesPagination.get(sid) ?? null;
        }),
    );
    // 只订阅当前 active session 的 messages 数组，其他 session 的流式更新不触发本组件重渲染
    const baseMsgsFromStore = useOpenCodeStore(
        useShallow((state) => {
            const sid = state.activeTabId ?? state.currentSessionId;
            if (!sid) return [] as OpenCodeMessage[];
            return state.messages.get(sid) ?? ([] as OpenCodeMessage[]);
        }),
    );
    // messagesMap 不再通过 selector 订阅全量 Map，避免任意 session 消息更新触发整树重渲染。
    // 需要读取非当前 session 的消息时请用 useOpenCodeStore.getState().messages.get(id)。
    // 需要响应当前 session 消息变化的效果/回调请用 baseMsgsFromStore。

    // 连接状态单独订阅，确保状态变化时能正确触发重新渲染
    // 注意：不能放在 useShallow 中，否则可能导致状态更新后组件不重新渲染
    const connectionStatus = useOpenCodeStore((state) => state.connectionStatus);

    // Stable default values to prevent useShallow from creating new references
    const EMPTY_ARRAY: never[] = useMemo(() => [], []);
    const NULL_CONFIG = useMemo(() => null, []);

    // UI 相关状态
    const {
        selectedAgent,
        selectedVariant,
        displayMode,
        vcsData,
        configData,
        agents,
        recentModels,
    } = useOpenCodeStore(
        useShallow((state) => {
            const sid = state.activeTabId ?? state.currentSessionId;
            return {
                selectedAgent: sid ? (state._selectedAgentBySession.get(sid) ?? state._globalSelectedAgent ?? null) : (state._globalSelectedAgent ?? null),
                selectedVariant: sid ? (state._selectedVariantBySession.get(sid) ?? state._globalSelectedVariant ?? undefined) : (state._globalSelectedVariant ?? undefined),
                displayMode: sid ? (state._displayModeBySession.get(sid) ?? "default") : "default",
                vcsData: sid ? (state._vcsDataBySession.get(sid) ?? state._globalVcs ?? null) : (state._globalVcs ?? null),
                configData: sid ? (state._configDataBySession.get(sid) ?? state._globalConfig ?? null) : (state._globalConfig ?? null),
                agents: sid ? (state._agentsBySession.get(sid) ?? state._globalAgents ?? EMPTY_ARRAY) : (state._globalAgents ?? EMPTY_ARRAY),
                recentModels: state.recentModels,
            };
        })
    );

    // 请求/问题相关状态
    const {
        pendingQuestions,
        pendingPermissions,
        hasRequestedSession,
        hasRequestedConnectAndCreateSession,
        isCreatingNewChat,
        sessionsLimit,
        hasMoreSessions,
        isLoadingMoreSessions,
    } = useOpenCodeStore(
        useShallow((state) => {
            const sid = state.activeTabId ?? state.currentSessionId;
            return {
                pendingQuestions: sid ? (state._pendingQuestionsBySession.get(sid) ?? EMPTY_ARRAY) : EMPTY_ARRAY,
                pendingPermissions: sid ? (state._pendingPermissionsBySession.get(sid) ?? EMPTY_ARRAY) : EMPTY_ARRAY,
                hasRequestedSession: state.hasRequestedSession,
                hasRequestedConnectAndCreateSession: state.hasRequestedConnectAndCreateSession,
                isCreatingNewChat: state.isCreatingNewChat,
                sessionsLimit: state.sessionsLimit,
                hasMoreSessions: state.hasMoreSessions,
                isLoadingMoreSessions: state.isLoadingMoreSessions,
            };
        })
    );

    // 单独订阅 providers 和 selectedModel（使用现有的 selectors）
    const providers = useOpenCodeProviders();
    const selectedModel = useOpenCodeSelectedModel();

    // 会话管理状态
    const isSwitching = useSessionManagerStore((state) => state.isSwitching);
    const activeMode = useSessionManagerStore((state) => state.activeMode);

    // Actions - 从 store 获取（actions 不会触发重新渲染）
    const setCurrentSessionId = useOpenCodeStore((state) => state.setCurrentSessionId);
    const addSession = useOpenCodeStore((state) => state.addSession);
    const updateSession = useOpenCodeStore((state) => state.updateSession);
    const updateSessionStatuses = useOpenCodeStore((state) => state.updateSessionStatuses);
    const addMessage = useOpenCodeStore((state) => state.addMessage);
    const updateMessage = useOpenCodeStore((state) => state.updateMessage);
    const replaceMessage = useOpenCodeStore((state) => state.replaceMessage);
    const deleteMessage = useOpenCodeStore((state) => state.deleteMessage);
    const deleteMessagePart = useOpenCodeStore((state) => state.deleteMessagePart);
    const restoreMessage = useOpenCodeStore((state) => state.restoreMessage);
    const restoreMessagePart = useOpenCodeStore((state) => state.restoreMessagePart);
    const setSessionMessages = useOpenCodeStore((state) => state.setSessionMessages);
    const clearSessionMessages = useOpenCodeStore((state) => state.clearSessionMessages);
    const addSkipAutoLoad = useOpenCodeStore((state) => state.addSkipAutoLoad);
    const setConnectionStatus = useOpenCodeStore((state) => state.setConnectionStatus);
    const setProviders = useOpenCodeStore((state) => state.setProviders);
    const setPendingSession = useOpenCodeStore((state) => state.setPendingSession);
    const getPendingSession = useOpenCodeStore((state) => state.getPendingSession);
    const setIsCreatingNewChat = useOpenCodeStore((state) => state.setIsCreatingNewChat);
    const setSelectedModel = useOpenCodeStore((state) => state.setSelectedModel);
    const setQuestionRequest = useOpenCodeStore((state) => state.setQuestionRequest);
    const getQuestionRequestId = useOpenCodeStore((state) => state.getQuestionRequestId);
    const addPendingQuestion = useOpenCodeStore((state) => state.addPendingQuestion);
    const removePendingQuestion = useOpenCodeStore((state) => state.removePendingQuestion);
    const getFirstPendingQuestion = useOpenCodeStore((state) => state.getFirstPendingQuestion);
    const addPendingPermission = useOpenCodeStore((state) => state.addPendingPermission);
    const removePendingPermission = useOpenCodeStore((state) => state.removePendingPermission);
    const getFirstPendingPermission = useOpenCodeStore((state) => state.getFirstPendingPermission);
    const setSelectedAgent = useOpenCodeStore((state) => state.setSelectedAgent);
    const setSelectedVariant = useOpenCodeStore((state) => state.setSelectedVariant);
    const setDisplayMode = useOpenCodeStore((state) => state.setDisplayMode);
    const setVcsData = useOpenCodeStore((state) => state.setVcsData);
    const setConfigData = useOpenCodeStore((state) => state.setConfigData);
    const setAgents = useOpenCodeStore((state) => state.setAgents);
    const addRecentModel = useOpenCodeStore((state) => state.addRecentModel);
    const setHasRequestedSession = useOpenCodeStore((state) => state.setHasRequestedSession);
    const setHasRequestedConnectAndCreateSession = useOpenCodeStore((state) => state.setHasRequestedConnectAndCreateSession);
    // 分页相关 actions
    const setIsLoadingMoreSessions = useOpenCodeStore((state) => state.setIsLoadingMoreSessions);
    const setMessagesPagination = useOpenCodeStore((state) => state.setMessagesPagination);
    const prependMessages = useOpenCodeStore((state) => state.prependMessages);

    // 输入历史记录 actions
    const addInputHistory = useOpenCodeStore((state) => state.addInputHistory);
    const getInputHistory = useOpenCodeStore((state) => state.getInputHistory);

    // ========== Tab 管理 ==========
    const openTabs = useOpenCodeStore((state) => state.openTabs);
    const activeTabId = useOpenCodeStore((state) => state.activeTabId);
    const addOpenTab = useOpenCodeStore((state) => state.addOpenTab);
    const removeOpenTab = useOpenCodeStore((state) => state.removeOpenTab);
    const closeLastTab = useOpenCodeStore((state) => state.closeLastTab);
    const setActiveTabId = useOpenCodeStore((state) => state.setActiveTabId);

    // 关闭 tab 的临时标记，防止 useEffect 自动恢复已关闭的 tab
    const isClosingTabRef = useRef<Set<string>>(new Set());
    // 记录已自动生成过标题的 session，避免重复覆盖用户手动修改的标题
    const autoTitledSessionsRef = useRef<Set<string>>(new Set());
    // 全局停止标记：用户点终止后设为 true，所有后续事件一律忽略，直到新消息发送才清除
    // 比 Set<sessionId> 更健壮：能覆盖 abort 后 LLM 创建的全新子 session（如"重试"）
    const generationStoppedRef = useRef(false);

    /** 当前渲染/交互使用的 sessionId = 激活 tab > 最后创建 */
    const activeSessionId = activeTabId || currentSessionId;

    // Streaming version 用于触发 merge 重算
    const _streamingVersion = useStreamingVersion(activeSessionId);

    // Providers loading 状态
    const isLoadingProviders = useOpenCodeStore((state) => state.isLoadingProviders);
    const setIsLoadingProviders = useOpenCodeStore((state) => state.setIsLoadingProviders);

    // 主题相关
    const { theme } = useTheme();
    const logoSrc = theme === "dark" ? logoWhite : logoBlack;

    // ========== Undo/Redo 功能（基于 activeSessionId） ==========
    const { isReverted, revertInfo, canUndo, canRedo, undo, redo, setRevertInfo } =
        useSessionRevert(activeSessionId);

    // 计算当前模型的能力（用于附件功能）
    const modelCapabilities = useMemo(() => {
        if (!providers?.providers || !selectedModel) {
            return {
                supportsImages: true,
                supportsPdf: true,
                supportsDocuments: true,
                supportsCode: true,
            };
        }

        // 查找当前选择的模型
        const provider = providers.providers.find((p) => p.id === selectedModel.providerID);
        if (!provider) {
            return {
                supportsImages: true,
                supportsPdf: true,
                supportsDocuments: true,
                supportsCode: true,
            };
        }

        const model = provider.models[selectedModel.modelID];
        if (!model || !model.capabilities) {
            return {
                supportsImages: true,
                supportsPdf: true,
                supportsDocuments: true,
                supportsCode: true,
            };
        }

        return {
            supportsImages: model.capabilities.image ?? true,
            supportsPdf: model.capabilities.pdf ?? true,
            supportsDocuments: model.capabilities.document ?? true,
            supportsCode: model.capabilities.code ?? true,
        };
    }, [providers, selectedModel]);

    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [connectionError, setConnectionError] = useState<string | null>(null);

    // 从 store 获取当前会话的生成状态（按 session 隔离）
    const isGenerating = useOpenCodeStore(
        useShallow((state) => {
            if (!currentSessionId) return false;
            return state.sessions.get(currentSessionId)?.status === OpenCodeSessionStatus.RUNNING;
        })
    );

    // 切换 tab 时重置 isLoading：只有当前 session 正在生成才保持 true
    useEffect(() => {
        setIsLoading(isGenerating);
    }, [currentSessionId, isGenerating]);

    // 从 messages 中派生排队消息（status === 'queued'）
    const queuedMessages = useMemo(() => {
        if (!currentSessionId) return [];
        const msgs = useOpenCodeStore.getState().messages.get(currentSessionId);
        return msgs?.filter(m => m.role === 'user' && m.status === 'queued') || [];
    }, [currentSessionId, baseMsgsFromStore]);

    // 过滤掉排队消息用于聊天展示
    const displayMessages = useMemo(() =>
        baseMsgsFromStore.filter(m => m.status !== 'queued'),
        [baseMsgsFromStore]
    );

    // 辅助函数：设置指定会话的运行状态到 store
    const setSessionRunning = (sessionId: string | null, running: boolean) => {
        if (sessionId) {
            useOpenCodeStore.getState().updateSession(sessionId, {
                status: running ? OpenCodeSessionStatus.RUNNING : OpenCodeSessionStatus.IDLE,
                updatedAt: Date.now(),
            });
        }
    };

    // Slash 命令相关状态
    const [serverCommands, setServerCommands] = useState<
        Array<{ name: string; description?: string; source: "command" | "mcp" | "skill" }>
    >([]);
    const [skills, setSkills] = useState<
        Array<{ name: string; description: string; location?: string }>
    >([]);
    const [skillsDialogOpen, setSkillsDialogOpen] = useState(false);

    // Team 选择器对话框状态
    const [teamDialogOpen, setTeamDialogOpen] = useState(false);

    // Connect Provider 对话框状态
    const [connectDialogOpen, setConnectDialogOpen] = useState(false);
    const [providerAuthMethods, setProviderAuthMethods] = useState<Record<string, Array<{ type: "oauth" | "api"; label: string }>>>({});

    // MCP 相关状态
    const [mcpPanelOpen, setMcpPanelOpen] = useState(false);
    const [mcpConfigOpen, setMcpConfigOpen] = useState(false);
    const [mcpConfigServerId, setMcpConfigServerId] = useState<string | undefined>(undefined);

    // Review Panel 状态
    const [reviewPanelOpen, setReviewPanelOpen] = useState(false);

    // R4.5 M4：User Allowlist Manager
    const [allowlistManagerOpen, setAllowlistManagerOpen] = useState(false);

    // R4.5 M3-2：Team Mode 状态改为从 activeSessionId 对应 session.teamName 派生。
    // 扩展侧 sessionBindingChanged / teamStarted 事件会更新 sessions Map；
    // 本 useMemo 订阅后自动重新派生，切 tab 时 UI 自动跟随。
    const activeSessionBinding = useOpenCodeStore((state) => {
        const sid = state.activeTabId ?? state.currentSessionId;
        if (!sid) return null;
        const s = state.sessions instanceof Map ? state.sessions.get(sid) : undefined;
        if (!s) return null;
        // Return stable primitive values, not a new object
        return s.teamName
            ? `${s.teamName}|${s.versionChannel ?? ''}`
            : null;
    });
    const teamModeState = useMemo<{ isTeamMode: boolean; currentTeamName?: string }>(() => {
        if (!activeSessionBinding) return { isTeamMode: false };
        const [teamName, versionChannel] = activeSessionBinding.split('|');
        return {
            isTeamMode: true,
            currentTeamName: teamName,
            versionChannel: versionChannel || undefined,
        };
    }, [activeSessionBinding]);

    // ========== R4.5 M3-2：切 tab 三阶段 UX state machine ==========
    // phase 由 elapsed 驱动：0-2s idle/switching，2-5s C-neutral，5-10s C-amber，>10s C-error
    // 收到 sessionBindingChanged/teamSwitchFailed 事件 → 回 idle
    const [switchingState, setSwitchingState] = useState<{
        phase: SwitchingPhase;
        targetSessionId: string | null;
        targetTeamName?: string;
        startedAt: number | null;
        errorReason?: string;
    }>({ phase: "idle", targetSessionId: null, startedAt: null });

    // 连点保护：_switchSeq 递增 + AbortController 终止前一次
    const switchSeqRef = useRef(0);
    const switchAbortRef = useRef<AbortController | null>(null);

    // 阶段升级定时器：2s/5s/10s 三级
    const switchingTimersRef = useRef<Array<ReturnType<typeof setTimeout>>>([]);

    // 辅助：清除所有升级定时器
    const clearSwitchingTimers = useCallback(() => {
        for (const t of switchingTimersRef.current) clearTimeout(t);
        switchingTimersRef.current = [];
    }, []);

    // 辅助：回到 idle，清所有定时器 + abort
    const resetSwitchingState = useCallback(() => {
        clearSwitchingTimers();
        switchAbortRef.current?.abort();
        switchAbortRef.current = null;
        setSwitchingState({
            phase: "idle",
            targetSessionId: null,
            startedAt: null,
        });
    }, [clearSwitchingTimers]);

    // 获取会话差异数据（使用 activeSessionId 支持多 tab）
    const { diffs: reviewDiffs, isLoading: reviewLoading, refetch: refetchReview } = useSessionDiff({
        sessionId: activeSessionId,
        enabled: !!activeSessionId && reviewPanelOpen && connectionStatus === OpenCodeConnectionStatus.CONNECTED,
    });

    // Per-session 草稿持久化（参考 Palot use-draft.ts）
    const { getDraft, setDraft, clearDraft } = useSessionDraft();
    // 当前 active session 的草稿文本（非响应式 snapshot，仅在 sessionId 变化时重新读取）
    const currentDraft = useMemo(
        () => (activeSessionId ? getDraft(activeSessionId) : ""),
        [activeSessionId, getDraft],
    );

    // PromptInput 的 ref，用于在选择 skill 后聚焦输入框
    const promptInputRef = React.useRef<PromptInputHandle>(null);

    // 消息列表容器 ref，用于自动滚动
    const messagesContainerRef = useRef<HTMLDivElement>(null);

    // 跟踪每个会话当前回复的第一条 assistant 消息 ID（用于合并多个 step 的 parts）
    // 使用 Map 支持多会话（父会话和子会话）
    // currentAssistantMessageIdRef removed — palot-aligned: each SDK message is independent

    // Step 完成超时检测（双保证机制）
    // 当收到 step-finish 后，如果 500ms 内没有新的 step-start，认为所有 step 已完成
    const stepFinishTimeoutRef = useRef<NodeJS.Timeout | null>(null);
    const [isStepActive, setIsStepActive] = useState(false);

    // 全局生成超时检测（三保证机制）
    // 当发送消息后，如果 2 分钟内没有收到 sessionIdle 事件，自动重置状态
    // 这是为了处理后端异常（如数据库错误）导致没有发送 sessionIdle 事件的情况
    const generationTimeoutRef = useRef<NodeJS.Timeout | null>(null);
    const GENERATION_TIMEOUT_MS = 2 * 60 * 1000; // 2 分钟

    // 压缩相关状态
    const { isCompacting, isAutoCompaction } = useOpenCodeStore(
        useShallow((state) => ({
            isCompacting: state.isCompacting,
            isAutoCompaction: state.isAutoCompaction,
        }))
    );

    // ESC 中断会话相关状态
    const [interruptCount, setInterruptCount] = useState(0);
    const interruptTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

    // 待发送的消息（在没有会话时先保存，等会话创建后再发送）
    const pendingSendMessageRef = useRef<{
        originalContent: string;
        processedContent: string;
        files?: OpenCodeFileAttachment[];
    } | null>(null);

    // 排队消息已改为从 messages Map 派生（status='queued'），不再使用独立队列

    // 是否正在创建会话（用于防止重复创建）
    const isCreatingSessionRef = useRef(false);

    // 存储 handleSendMessage 的引用，以便在消息监听器中访问
    const handleSendMessageRef = useRef<
        | ((
              originalContent: string,
              processedContent: string,
              files?: OpenCodeFileAttachment[],
          ) => Promise<void>)
        | null
    >(null);

    // 追踪是否曾经连接成功过（用于区分初始断开和连接后断开）
    const hadConnectedRef = useRef(false);

// mergedPartTargetRef removed — no more message merging, delta routes natively by messageID

    // 历史会话加载后滚动到底部的标记
    // 用于区分"打开历史会话"和"用户主动滚动"两种场景
    const initialScrollDoneRef = useRef(false);
    // 加载更早消息前的滚动位置（用于加载后恢复滚动位置）
    const scrollPositionBeforePrependRef = useRef<number | null>(null);

    // 智能滚动：跟踪用户是否在底部
    const [isAtBottom, setIsAtBottom] = useState(true);
    const isAtBottomRef = useRef(true); // 用于在滚动事件中访问最新值

    // 删除操作的备份缓存（用于错误回滚）
    // key: `${sessionId}:${messageId}` 或 `${sessionId}:${messageId}:${partId}`
    const deleteBackupRef = useRef<Map<string, {
        type: "message" | "part";
        sessionId: string;
        messageId?: string;
        data: any;
        messageData?: any; // 对于 part 类型，存储完整消息
        timestamp: number;
    }>>(new Map());

    // 滚动事件处理 - 将在分批渲染状态定义之后定义
    // handleScroll 需要依赖 hasMoreMessages 和 loadMoreMessages

    // 智能滚动到底部：只有用户在底部时才滚动
    // 使用双重 requestAnimationFrame + setTimeout 确保 DOM 更新后再滚动
    const smartScrollToBottom = useCallback(() => {
        // 使用 setTimeout 0 确保 React 状态更新已刷新到 DOM
        setTimeout(() => {
            requestAnimationFrame(() => {
                if (messagesContainerRef.current && isAtBottomRef.current) {
                    messagesContainerRef.current.scrollTop = messagesContainerRef.current.scrollHeight;
                }
            });
        }, 0);
    }, []);

    // 强制滚动到底部（用于用户发送消息等场景）
    const scrollToBottom = useCallback(() => {
        setTimeout(() => {
            requestAnimationFrame(() => {
                if (messagesContainerRef.current) {
                    messagesContainerRef.current.scrollTop = messagesContainerRef.current.scrollHeight;
                }
            });
        }, 0);
    }, []);

    // 刷新 providers 列表（手动刷新按钮触发）
    const handleRefreshProviders = useCallback(() => {
        console.log("[ChatView] 刷新 providers 列表");
        setIsLoadingProviders(true);
        (window as any).vscode?.postMessage({
            type: "opencode.refreshProviders",
        });
    }, [setIsLoadingProviders]);

    // 流式输出时自动滚动到底部
    // 当消息内容变化且用户在底部时，自动滚动
    useEffect(() => {
        if (!isAtBottomRef.current || !activeSessionId) return;

        // baseMsgsFromStore 已是当前激活 tab 的消息数组
        if (!baseMsgsFromStore.length) return;
        const messages = baseMsgsFromStore;

        // 检查是否有正在流式输出的消息
        const hasStreamingMessage = messages.some(
            (m) => m.role === "assistant" && m.status === "streaming"
        );

        if (hasStreamingMessage) {
            // 使用 setTimeout 确保 DOM 更新后再滚动
            const timeoutId = setTimeout(() => {
                if (messagesContainerRef.current && isAtBottomRef.current) {
                    messagesContainerRef.current.scrollTop = messagesContainerRef.current.scrollHeight;
                }
            }, 50); // 50ms 延迟确保 DOM 已更新

            return () => clearTimeout(timeoutId);
        }
    }, [baseMsgsFromStore, currentSessionId]); // 当前 session 消息变化时触发自动滚动

    // Phase 1: 历史会话加载完成后滚动到底部
    // 当用户打开一个历史会话时，页面应自动滚动到最底部（即最新消息的位置）
    // 使用 useLayoutEffect 确保在 DOM 更新前同步滚动，避免闪烁
    useLayoutEffect(() => {
        if (!currentSessionId || initialScrollDoneRef.current) return;

        // 检查消息是否已加载（baseMsgsFromStore 已是当前 session 消息）
        if (baseMsgsFromStore.length > 0) {
            const msgs = baseMsgsFromStore;
            initialScrollDoneRef.current = true;
            console.log("[ChatView] 历史会话消息已加载，准备滚动到底部，消息数:", msgs.length);
            // 使用 requestAnimationFrame 确保 DOM 已更新但浏览器还未绘制
            requestAnimationFrame(() => {
                if (messagesContainerRef.current) {
                    messagesContainerRef.current.scrollTop = messagesContainerRef.current.scrollHeight;
                    console.log("[ChatView] 历史会话滚动到底部完成");
                }
            });
        }
    }, [currentSessionId, baseMsgsFromStore]);

    // 会话切换时重置滚动标记
    useEffect(() => {
        initialScrollDoneRef.current = false;
        scrollPositionBeforePrependRef.current = null;
        console.log("[ChatView] 会话切换，重置滚动标记");
    }, [currentSessionId]);

    // Phase 2: 加载更早消息后恢复滚动位置
    // 当 prependMessages 被调用后，需要调整 scrollTop 以保持在相同的视觉位置
    useEffect(() => {
        if (scrollPositionBeforePrependRef.current && messagesContainerRef.current) {
            const newScrollHeight = messagesContainerRef.current.scrollHeight;
            const prevScrollHeight = scrollPositionBeforePrependRef.current;
            // 调整 scrollTop：新内容高度 - 旧内容高度 + 当前 scrollTop
            // 这样用户看到的视觉位置保持不变
            messagesContainerRef.current.scrollTop = newScrollHeight - prevScrollHeight;
            scrollPositionBeforePrependRef.current = null;
            console.log("[ChatView] 加载更早消息后恢复滚动位置:", {
                prevScrollHeight,
                newScrollHeight,
                newScrollTop: newScrollHeight - prevScrollHeight,
            });
        }
    }, [baseMsgsFromStore]); // 当前 session 消息变化时检查是否需要恢复滚动位置

    // 处理 step-start 事件
    const handleStepStart = useCallback((sessionId: string, partData: any) => {
        console.log("[ChatView] handleStepStart:", { sessionId, partId: partData.id });

        // 如果该 session 已被用户停止，忽略后续 step-start，防止重新激活 streaming
        if (generationStoppedRef.current) {
            return;
        }

        // 清除之前的超时计时器（如果有新的 step 开始）
        if (stepFinishTimeoutRef.current) {
            clearTimeout(stepFinishTimeoutRef.current);
            stepFinishTimeoutRef.current = null;
        }

        // 若该 sessionId 不是当前会话，将其注册为子会话，确保后续 messageDelta 能被路由
        const state = useOpenCodeStore.getState();
        const latestSessionId = state.currentSessionId;
        if (latestSessionId && sessionId !== latestSessionId && !state.subSessions.has(sessionId)) {
            console.log("[ChatView] handleStepStart 注册子会话:", { subSessionId: sessionId, parentSessionId: latestSessionId });
            state.registerSubSession(sessionId, latestSessionId);
        }

        // 标记有活动的 step
        setIsStepActive(true);

        // 激活该 session 的 RUNNING 状态（不激活 currentSession，避免子 session 重新激活父）
        setSessionRunning(sessionId, true);
    }, []);

    // 处理 step-finish 事件
    const handleStepFinish = useCallback(
        (sessionId: string, partData: any) => {
            console.log("[ChatView] handleStepFinish:", { sessionId, partId: partData.id });

            // 清除之前的超时计时器
            if (stepFinishTimeoutRef.current) {
                clearTimeout(stepFinishTimeoutRef.current);
            }

            // 设置超时计时器：如果 500ms 内没有新的 step-start，认为当前批次的 step 已完成
            // 注意：这里只更新 isStepActive，不修改消息状态
            // 消息状态只在整个 AI 回复完全结束时（handleSessionIdle 或 handleMessageComplete）才设为 completed
            // 这样思考过程不会在每个 step 结束后折叠
            stepFinishTimeoutRef.current = setTimeout(() => {
                console.log("[ChatView] step-finish 超时，当前批次 step 已完成");
                setIsStepActive(false);

                // 注意：不在这里更新消息状态为 completed
                // 消息状态应该只在整个 AI 回复完全结束时更新（由 handleSessionIdle 或 handleMessageComplete 处理）
                // 这样可以确保思考过程在整个回复期间保持展开状态

                // 注意：不在这里设置 setIsGenerating(false)
                // isGenerating 只在 handleSessionIdle 中被设为 false，确保与思考中动画同步

                // 滚动到底部
                scrollToBottom();
            }, 500);
        },
        [currentSessionId, updateMessage, scrollToBottom],
    );

    // 处理会话空闲（所有工作完成）- 主要保证机制
    const handleSessionIdle = useCallback(
        (sessionId: string, reason?: string, errorMessage?: string) => {
            // Flush delta batcher before processing idle — ensure all buffered deltas are applied
            getGlobalDeltaBatcher().flush();
            // Flush streaming buffer to store — persist accumulated text to messages
            const flushedParts = flushStreamingParts();
            if (flushedParts.length > 0) {
                console.log("[ChatView] Flushed streaming parts:", flushedParts.length);
                // Batch-upsert flushed parts into the store (palot: batchUpsertPartsAtom)
                const state = useOpenCodeStore.getState();
                const messages = state.messages;
                const partsByMsg = new Map<string, any[]>();
                for (const part of flushedParts) {
                    const mid = (part as any).messageID;
                    if (!mid) continue;
                    const arr = partsByMsg.get(mid) || [];
                    arr.push(part);
                    partsByMsg.set(mid, arr);
                }
                for (const [messageId, parts] of partsByMsg) {
                    const sessionId = (parts[0] as any).sessionID;
                    if (!sessionId) continue;
                    const sessionMsgs = messages.get(sessionId);
                    if (!sessionMsgs) continue;
                    const msgIdx = sessionMsgs.findIndex(m => m.id === messageId);
                    if (msgIdx < 0) continue;
                    const msg = sessionMsgs[msgIdx];
                    const updatedParts = [...msg.parts];
                    const existingMap = new Map(updatedParts.map(p => [p.id, p]));
                    for (const p of parts) {
                        const existing = existingMap.get(p.id);
                        if (existing) {
                            // Overwrite existing part with flushed data (REST preserves buffer content)
                            const idx = updatedParts.findIndex(x => x.id === p.id);
                            if (idx >= 0) updatedParts[idx] = p;
                        } else {
                            updatedParts.push(p);
                        }
                    }
                    state.updateMessage(sessionId, messageId, { parts: updatedParts as any });
                }
            }

            console.log(
                "[ChatView] handleSessionIdle:",
                sessionId,
                "reason:",
                reason,
                "message:",
                errorMessage,
            );

            // 清除 step 完成超时
            if (stepFinishTimeoutRef.current) {
                clearTimeout(stepFinishTimeoutRef.current);
                stepFinishTimeoutRef.current = null;
            }

            // 清除全局生成超时计时器
            if (generationTimeoutRef.current) {
                clearTimeout(generationTimeoutRef.current);
                generationTimeoutRef.current = null;
            }

            // 标记 step 不再活动
            setIsStepActive(false);

            // 无论是否是当前会话，都要清除该会话的生成状态
            setSessionRunning(sessionId, false);

            // 修复：清除 chatStore.isProcessing，防止 Header 按钮被永久禁用
            useChatStore.getState().setProcessing(false);

            // 使用 getState() 获取最新的 activeTabId/currentSessionId（R4.5 M3-3：优先 activeTabId）
            const storeSnapshot = useOpenCodeStore.getState();
            const latestSessionId = storeSnapshot.activeTabId || storeSnapshot.currentSessionId;

            // R4.5 M3-3：非 active tab 刚完成 → 打 emerald ✓ 徽章（5s 后自动消失）
            if (sessionId !== latestSessionId) {
                storeSnapshot.markRecentlyFinished(sessionId);
            }

            // 只处理当前会话的 UI 更新
            if (sessionId !== latestSessionId) {
                console.log("[ChatView] sessionIdle 不属于当前会话，忽略 UI 更新");
                return;
            }

            // 如果有错误，只记录日志
            // 错误会通过 opencode.error 事件单独处理， 这里不设置 connectionError 避免重复显示
            if (reason === "retry" || reason === "error") {
                console.log("[ChatView] 会话错误:", errorMessage);
                // 不设置 connectionError， 因为 opencode.error 事件会处理
            }

            // 使用 getState() 获取最新的 messagesMap
            const latestMessagesMap = useOpenCodeStore.getState().messages;

            // 更新当前 streaming 消息状态
            const messages = latestMessagesMap.get(sessionId) || [];
            const streamingMessage = messages.find(
                (m) => m.role === "assistant" && m.status === "streaming",
            );
            if (streamingMessage) {
                console.log(
                    "[ChatView] 更新消息状态:",
                    streamingMessage.id,
                    reason ? "stopped" : "completed",
                );

                // 检查消息中是否有 skill part 需要更新
                const skillPartIndex = streamingMessage.parts?.findIndex(
                    (p) => p.type === OpenCodePartType.SKILL,
                );

                if (skillPartIndex !== undefined && skillPartIndex >= 0) {
                    // 更新 skill part 的状态
                    const skillPart = streamingMessage.parts[skillPartIndex] as any;
                    const updatedSkillPart = {
                        ...skillPart,
                        // aborted 是用户主动取消，不算失败，使用 stopped 状态
                        status: reason === "aborted" ? "stopped" : (reason ? "failed" : "completed"),
                    };

                    // 如果有错误消息，添加到 skill part 的 content
                    // 注意：aborted 是用户主动取消，不显示错误消息
                    if (reason && errorMessage && reason !== "aborted") {
                        updatedSkillPart.content = (skillPart.content || "") + `\n\n错误: ${errorMessage}`;
                    }

                    // 更新 parts
                    const updatedParts = [...streamingMessage.parts];
                    updatedParts[skillPartIndex] = updatedSkillPart;

                    updateMessage(sessionId, streamingMessage.id, {
                        status: reason ? "stopped" : "completed",
                        parts: updatedParts,
                    });
                    console.log("[ChatView] 🔄 skill 状态更新:", updatedSkillPart.status);
                } else {
                    // 如果有错误，状态设为 stopped，否则设为 completed
                    updateMessage(sessionId, streamingMessage.id, {
                        status: reason ? "stopped" : "completed",
                    });
                }
            }

            // 停止生成状态
            setSessionRunning(sessionId, false);
            setIsLoading(false);

            // 智能滚动到底部（会话完成时滚动到底部显示最终内容)
            setTimeout(() => smartScrollToBottom(), 100);

            // ========== 自动压缩检查 ==========
            // 在 AI 回复完成后检查是否需要自动压缩
            // 仅在正常完成时检查（不处理错误情况）
            if (!reason) {
                checkAndAutoCompact(sessionId, messages);
            }

            // ========== 发送排队消息 ==========
            // 会话空闲后，将 queued 消息发给 OpenCode
            const st = useOpenCodeStore.getState();
            const sid = st.activeTabId || st.currentSessionId;
            if (sid) {
                const sessionMsgs = st.messages.get(sid) || [];
                const queued = sessionMsgs.filter(m => m.status === 'queued');
                if (queued.length > 0) {
                    console.log("[DEBUG] queue-refactor: sessionIdle, 检测到", queued.length, "条排队消息, 开始发送");
                    for (const qm of queued) {
                        // 改状态为 completed → 出现在对话流
                        st.messages.set(sid, sessionMsgs.map(m =>
                            m.id === qm.id ? { ...m, status: 'completed' as const } : m
                        ));
                        // 发到扩展层
                        if (typeof window !== "undefined" && (window as any).vscode) {
                            const textContent = qm.parts
                                .filter((p: any) => p.type === OpenCodePartType.TEXT)
                                .map((p: any) => p.text)
                                .join(' ');
                            (window as any).vscode.postMessage({
                                type: "opencode.sendMessage",
                                sessionId: sid,
                                content: textContent,
                                tempMessageId: qm.id,
                            });
                            console.log("[DEBUG] queue-refactor: 排队消息已发送, msgId:", qm.id);
                        }
                    }
                }
            }
        },
        [updateMessage, smartScrollToBottom],
    );

    /**
     * 检查并自动压缩会话
     * 当上下文使用量达到阈值时自动触发压缩
     */
    const checkAndAutoCompact = useCallback(
        (sessionId: string, messages: OpenCodeMessage[]) => {
            // 获取配置数据（per-session，global fallback）
            const state = useOpenCodeStore.getState();
            const sid = activeSessionId;
            const config = sid ? (state._configDataBySession.get(sid) ?? state._globalConfig ?? null) : (state._globalConfig ?? null);
            const providers = sid ? (state._providersBySession.get(sid) ?? state._globalProviders ?? null) : (state._globalProviders ?? null);

            // 检查自动压缩是否启用（默认启用）
            if (config?.compaction?.auto === false) {
                console.log("[ChatView] 自动压缩已禁用");
                return;
            }

            // 获取当前选择的模型
            const currentModel = useOpenCodeStore.getState()._selectedModelBySession.get(activeSessionId ?? "") ?? null;
            if (!currentModel || !providers?.providers) {
                return;
            }

            // 获取模型限制
            const getModelLimit = (providerID: string, modelID: string) => {
                const provider = providers.providers.find((p: any) => p.id === providerID);
                if (!provider) return undefined;
                const model = provider.models[modelID];
                if (!model?.limit) return undefined;
                return {
                    context: model.limit.context || 128000,
                    output: model.limit.output || 4096,
                };
            };

            // 计算上下文使用率
            const usage = computeContextUsage(
                messages,
                getModelLimit,
                config?.compaction ? { auto: config.compaction.auto, reserved: config.compaction.reserved } : undefined,
            );

            if (!usage) {
                return;
            }

            console.log("[ChatView] 上下文使用率:", {
                percentage: usage.percentage,
                compactionPercentage: usage.compactionPercentage,
                threshold: usage.compactionThreshold,
            });

            // 检查是否达到压缩阈值（compactionPercentage >= 100%）
            if (usage.compactionPercentage != null && usage.compactionPercentage >= 100) {
                console.log("[ChatView] 🔄 达到自动压缩阈值，触发压缩...");
                // 发送压缩请求
                (window as any).vscode?.postMessage({
                    type: "opencode.compactSession",
                    sessionId,
                    model: {
                        providerID: currentModel.providerID,
                        modelID: currentModel.modelID,
                    },
                });
            }
        },
        [],
    );

    // 处理 part 更新（来自 message.part.updated 或 message.part.delta 事件）
    const handlePartUpdate = useCallback(
        (sessionId: string, partData: any) => {
            // 使用 getState() 获取最新的 currentSessionId，避免闭包问题
            const latestSessionId = useOpenCodeStore.getState().currentSessionId;

            // 检测 step-start 和 step-finish 事件
            if (partData.type === OpenCodePartType.STEP_START) {
                handleStepStart(sessionId, partData);
                // step-start 不需要渲染，直接返回
                return;
            }
            if (
                partData.type === OpenCodePartType.STEP_FINISH ||
                partData.type === OpenCodePartType.STEP_FAILED
            ) {
                handleStepFinish(sessionId, partData);
                // step-finish 不需要渲染，直接返回
                return;
            }

            // 检查是否是增量事件（message.part.delta）
            // 增量事件的结构：{ messageID, partID, field, delta, sessionID }
            const isDeltaEvent =
                partData.hasOwnProperty("field") && partData.hasOwnProperty("delta");

            // 减少日志：流式更新不打印详细日志
            // console.log("[ChatView] handlePartUpdate 收到:", { sessionId, isDeltaEvent, partId: partData.partID || partData.id, partType: partData.type });

            // 检查是否是当前会话或子会话
            const isCurrentSession = sessionId === latestSessionId;
            const state = useOpenCodeStore.getState();
            const isSubSession = state.subSessions.has(sessionId);

            if (!isCurrentSession && !isSubSession) {
                // 非 current session：路由到 streaming buffer（per-session 隔离）
                if (isDeltaEvent) {
                    const { messageID, partID, field, delta } = partData;
                    applyStreamingDelta(messageID, partID, field, delta, sessionId);
                } else {
                    // 非 current session 的完整 part 更新：用较长文本防止覆盖 buffer 累积内容
                    const existingPart = getStreamingPart(partData.messageID, partData.id);
                    if (existingPart && (partData.type === "text" || partData.type === "reasoning")) {
                        const serverText = ((partData as Record<string, unknown>).text as string) || "";
                        const bufferText = ((existingPart as Record<string, unknown>).text as string) || "";
                        const serverReasoning = ((partData as Record<string, unknown>).reasoning as string) || "";
                        const bufferReasoning = ((existingPart as Record<string, unknown>).reasoning as string) || "";
                        const mergedPart = {
                            ...partData,
                            text: serverText.length >= bufferText.length ? serverText : bufferText,
                            reasoning: serverReasoning.length >= bufferReasoning.length ? serverReasoning : bufferReasoning,
                        };
                        updateStreamingPart(mergedPart as any);
                    } else {
                        updateStreamingPart(partData as any);
                    }
                }
                return;
            }

            const isChildSession = isCurrentSession || isSubSession

            // 使用 getState() 获取最新的 messagesMap
            const latestMessagesMap = useOpenCodeStore.getState().messages;

            // 获取当前会话的消息
            const currentMessages = latestMessagesMap.get(sessionId) || [];

            // 增量事件处理：所有 delta 统一走 streaming buffer
            if (isDeltaEvent) {
                const { messageID, partID, field, delta } = partData;

                if (!messageID || !partID || !field || !delta) {
                    return;
                }

                // 统一路由到 streaming buffer（单层缓冲，streamingVersion 触发渲染）
                if (!applyStreamingDelta(messageID, partID, field, delta, sessionId)) {
                    // buffer 中没有该 part，用首个 delta 创建占位 part
                    const placeholderPart: Record<string, unknown> = {
                        id: partID,
                        messageID,
                        sessionID: sessionId,
                        type: field === "reasoning" ? "reasoning" : "text",
                        [field]: delta,
                    };
                    updateStreamingPart(placeholderPart as any);
                }

                smartScrollToBottom();
                return;
            }

            // 完整 part 更新（message.part.updated）
            // 检查是否是完整消息对象（用户消息）
            if (partData.type === "message" && partData.message) {
                const messageData = partData.message;
                // 检查消息是否已存在
                const existingMessage = currentMessages.find((m) => m.id === messageData.id);

                if (!existingMessage) {
                    // 查找最近的临时用户消息（可能需要更新ID）
                    const tempUserMessage = currentMessages.find(
                        (m) => m.role === "user" && m.id.startsWith("user-msg-"),
                    );

                    if (tempUserMessage) {
                        // 临时消息已经有内容了，不需要创建新消息
                        // 只需要记录临时ID和服务器ID的映射关系（可选）
                        // console.log("[ChatView] ✅ 用户消息已存在（临时）:", tempUserMessage.id);
                    } else {
                        // 创建新用户消息
                        const newUserMessage: OpenCodeMessage = {
                            id: messageData.id,
                            sessionId: sessionId,
                            role: "user",
                            parts: [
                                {
                                    id: messageData.id + "-part",
                                    type: OpenCodePartType.TEXT,
                                    text: "", // 内容应该已经从临时消息中获取
                                } as OpenCodeTextPart,
                            ],
                            timestamp: messageData.time?.created || Date.now(),
                            status: "completed",
                        };
                        // console.log("[ChatView] ✅ 创建用户消息:", newUserMessage.id);
                        addMessage(sessionId, newUserMessage);
                    }
                }
                return;
            }

            // 流式类型先路由到 streaming buffer（覆盖占位 part，但保留已累积的文本）
            if (partData.type === "text" || partData.type === "reasoning") {
                const existingPart = getStreamingPart(partData.messageID, partData.id);
                if (existingPart) {
                    // buffer 已有占位 part（delta 提前创建），用较长文本防止部分快照覆盖累积内容
                    const serverText = ((partData as Record<string, unknown>).text as string) || "";
                    const bufferText = ((existingPart as Record<string, unknown>).text as string) || "";
                    const serverReasoning = ((partData as Record<string, unknown>).reasoning as string) || "";
                    const bufferReasoning = ((existingPart as Record<string, unknown>).reasoning as string) || "";
                    const mergedPart = {
                        ...partData,
                        text: serverText.length >= bufferText.length ? serverText : bufferText,
                        reasoning: serverReasoning.length >= bufferReasoning.length ? serverReasoning : bufferReasoning,
                    };
                    updateStreamingPart(mergedPart as any);
                } else {
                    updateStreamingPart(partData as any);
                }
            }

            let targetMessage = currentMessages.find((m) => m.id === partData.messageID);

            if (!targetMessage) {
                // 处理没有 messageID 的 part
                if (!partData.messageID) {
                    // console.log("[ChatView] ⛔ 跳过没有 messageID 的 part:", { partId: partData.id, partType: partData.type });
                    // 注意：diff 事件现在通过 sessionDiff 事件处理，不再作为消息 part
                    return;
                }

                // 检查是否有临时的 assistant 消息（状态为 streaming 且以 assistant-msg- 开头）
                const tempAssistantMessage = currentMessages.find(
                    (m) =>
                        m.role === "assistant" &&
                        m.status === "streaming" &&
                        m.id.startsWith("assistant-msg-"),
                );

                if (tempAssistantMessage) {
                    // 检查临时消息中是否有 skill part
                    const existingSkillPartIndex = tempAssistantMessage.parts.findIndex(
                        (p) => p.type === OpenCodePartType.SKILL,
                    );

                    let updatedParts: any[];
                    if (existingSkillPartIndex >= 0) {
                        // 如果有 skill part，保留它并更新状态，然后添加新的 part
                        const skillPart = tempAssistantMessage.parts[existingSkillPartIndex] as any;
                        const updatedSkillPart = {
                            ...skillPart,
                            status: "completed",
                        };

                        // 过滤掉旧的 skill part，然后添加更新后的 skill part 和新的 part
                        const otherParts = tempAssistantMessage.parts.filter(
                            (p, idx) => idx !== existingSkillPartIndex,
                        );
                        updatedParts = [...otherParts, updatedSkillPart, { ...partData }];

                        // console.log("[ChatView] ✅ 替换临时 assistant 消息（保留 skill part）:", { from: tempAssistantMessage.id, to: partData.messageID });
                    } else {
                        // 没有 skill part，直接使用新的 part
                        updatedParts = [{ ...partData }];

                        // console.log("[ChatView] ✅ 替换临时 assistant 消息:", { from: tempAssistantMessage.id, to: partData.messageID });
                    }

                    const updatedMessage: OpenCodeMessage = {
                        ...tempAssistantMessage,
                        id: partData.messageID,
                        parts: updatedParts,
                    };
                    replaceMessage(sessionId, tempAssistantMessage.id, updatedMessage);
                    return;
                }

                // 消息不存在 → 创建新消息（palot: each SDK message is independent, no merging）
                let newPartForMessage = { ...partData };
                const bufferedPart = getStreamingPart(partData.messageID, partData.id);
                if (bufferedPart) {
                    const bufferedRecord = bufferedPart as Record<string, unknown>;
                    for (const fld of ["text", "reasoning", "output"] as const) {
                        // 优先用服务器数据，buffer 数据只做补充（补丁：buffer 是乱序 delta 拼接，服务器数据才是正确顺序）
                        if (!(newPartForMessage as any)[fld] && typeof bufferedRecord[fld] === "string" && (bufferedRecord[fld] as string)) {
                            (newPartForMessage as any)[fld] = bufferedRecord[fld];
                        }
                    }
                }
                const newMessage: OpenCodeMessage = {
                    id: partData.messageID,
                    sessionId: sessionId,
                    role: "assistant",
                    parts: [newPartForMessage],
                    timestamp: Date.now(),
                    status: "streaming",
                };
                addMessage(sessionId, newMessage);
                smartScrollToBottom();
                return;
            } else {
                // 消息已存在
                // 如果是用户消息，跳过更新
                if (targetMessage.role === "user") {
                    // console.log("[ChatView] ⛔ 跳过更新用户消息");
                    return;
                }

                // 查找现有 part
                const existingPartIndex = targetMessage.parts.findIndex(
                    (p) => p.id === partData.id,
                );
                let updatedParts: any[];

                if (existingPartIndex >= 0) {
                    // 更新现有 part
                    if (partData.delta && partData.field) {
                        // 增量更新：合并字段内容（创建新对象以触发 React 重新渲染）
                        const existingPart = targetMessage.parts[existingPartIndex];
                        const fieldValue = (existingPart as any)[partData.field] || "";
                        updatedParts = [...targetMessage.parts];
                        updatedParts[existingPartIndex] = {
                            ...existingPart,
                            [partData.field]: fieldValue + partData.delta,
                        } as any;
                        // console.log("[ChatView] 🔄 增量更新 part:", partData.field);
                    } else {
                        // 完整更新
                        updatedParts = [...targetMessage.parts];
                        updatedParts[existingPartIndex] = {
                            ...updatedParts[existingPartIndex],
                            ...partData,
                        };
                        // console.log("[ChatView] 🔄 完整更新 part:", partData.type);
                    }
                } else {
                    // 添加新 part 前，验证 type 字段存在
                    if (!partData.type) {
                        // console.log("[ChatView] ⛔ 跳过没有 type 字段的 part:", partData);
                        return;
                    }

                    // 检查消息中是否有 skill part 需要更新
                    const skillPartIndex = targetMessage.parts.findIndex(
                        (p) => p.type === OpenCodePartType.SKILL,
                    );

                    // 对于 todowrite/todoread 工具，删除之前的旧 todo parts
                    // 因为每次 todowrite 调用都会覆盖整个任务列表
                    if (
                        partData.type === "tool" &&
                        (partData.tool === "todowrite" || partData.tool === "todoread")
                    ) {
                        const filteredParts = targetMessage.parts.filter(
                            (p) =>
                                !(
                                    p.type === "tool" &&
                                    ((p as any).tool === "todowrite" ||
                                        (p as any).tool === "todoread")
                                ),
                        );
                        updatedParts = [...filteredParts, { ...partData }];
                        // console.log("[ChatView] 🔄 替换旧的 todo parts，添加新的:", partData.id);
                    } else if (skillPartIndex >= 0) {
                        // 如果消息中有 skill part，更新 skill part 状态为 completed
                        // 并添加新的 part（skill 执行完成后会有新的 parts）
                        const skillPart = targetMessage.parts[skillPartIndex] as any;
                        const updatedSkillPart = {
                            ...skillPart,
                            status: "completed",
                            content: skillPart.content || "", // 保持原有内容
                        };

                        // 过滤掉旧的 skill part，添加更新后的 skill part 和新 part
                        const otherParts = targetMessage.parts.filter(
                            (p, idx) => idx !== skillPartIndex,
                        );
                        updatedParts = [...otherParts, updatedSkillPart, { ...partData }];
                        // console.log("[ChatView] 🔄 skill 执行完成，更新 skill part 并添加新 part:", partData.type, "总数:", updatedParts.length);
                    } else {
                        // 添加新 part 前，检查是否是 task 工具需要合并
                        // 场景：AI 多次调用 task 工具（可能是重试或不同 agent 类型），应该合并为一个卡片
                        if (partData.type === "tool" && partData.tool === "task") {
                            const newDescription = (partData as any).state?.input?.description;
                            const newCallID = (partData as any).callID;

                            if (newDescription && newCallID) {
                                // 查找是否有相同 description 的 task part
                                const existingTaskIndex = targetMessage.parts.findIndex(
                                    (p: any) => {
                                        if (p.type !== "tool" || p.tool !== "task") return false;
                                        const existingDescription = p.state?.input?.description;
                                        // 相同 description 的 task part
                                        return existingDescription === newDescription;
                                    }
                                );

                                if (existingTaskIndex >= 0) {
                                    const existingTask = targetMessage.parts[existingTaskIndex] as any;
                                    console.log("[ChatView] 🔄 合并相同 description 的 task part（消息已存在）:", {
                                        newCallID,
                                        existingCallID: existingTask.callID,
                                        newDescription,
                                        newStatus: (partData as any).state?.status,
                                    });

                                    // 更新现有 task part（保留原始 part.id 以保持 React key 稳定）
                                    updatedParts = [...targetMessage.parts];
                                    updatedParts[existingTaskIndex] = {
                                        ...existingTask,
                                        ...partData,
                                        id: existingTask.id, // 保留原始 ID
                                    };
                                    getGlobalDeltaBatcher().enqueueUpdate(sessionId, targetMessage.id, updatedParts);
                                    return;
                                }
                            }
                        }

                        // 添加新 part，优先用服务器数据，buffer 数据只做补充
                        let newPart = { ...partData };

                        const bufferedPart = getStreamingPart(partData.messageID, partData.id);
                        if (bufferedPart) {
                            const bufferedRecord = bufferedPart as Record<string, unknown>;
                            for (const fld of ["text", "reasoning", "output"] as const) {
                                if (!(newPart as any)[fld] && typeof bufferedRecord[fld] === "string" && (bufferedRecord[fld] as string)) {
                                    (newPart as any)[fld] = bufferedRecord[fld];
                                }
                            }
                        }

                        updatedParts = [...targetMessage.parts, newPart];
                        console.log(
                            "[ChatView] ➕ 添加新 part:",
                            partData.type,
                            "总数:",
                            updatedParts.length,
                        );
                    }
                }

                // 更新消息（通过批处理器）
                getGlobalDeltaBatcher().enqueueUpdate(sessionId, targetMessage.id, updatedParts);
            }

            // 智能滚动：有新内容时自动滚动到底部（如果用户在底部的话）
            smartScrollToBottom();
        },
        [
            addMessage,
            updateMessage,
            replaceMessage,
            handleStepStart,
            handleStepFinish,
            smartScrollToBottom,
        ],
    );

    // 处理消息完成
    const handleMessageComplete = useCallback(
        (sessionId: string, messageData: any) => {
            console.log("[ChatView] handleMessageComplete:", messageData);
            console.log("[ChatView] messageData 详细结构:", {
                id: messageData?.id,
                role: messageData?.role,
                hasTokens: !!messageData?.tokens,
                tokens: messageData?.tokens,
                providerID: messageData?.providerID,
                modelID: messageData?.modelID,
                time: messageData?.time,
                cost: messageData?.cost,
            });

            // 使用 getState() 获取最新的 currentSessionId 和 activeTabId，避免闭包问题
            const storeState = useOpenCodeStore.getState();
            const latestSessionId = storeState.activeTabId || storeState.currentSessionId;

            // 只处理当前活跃会话或 openTabs 中的会话
            if (sessionId !== latestSessionId && !storeState.openTabs.includes(sessionId)) {
                console.log("[ChatView] messageComplete 不属于当前活跃 tab，忽略:", { sessionId, latestSessionId });
                return;
            }

            // 只保存 tokens/providerID/modelID 数据，不更新消息状态
            // 消息状态只在整个 AI 回复完全结束时（handleSessionIdle）才设为 completed
            // 这样思考过程不会在每个 step 结束后折叠
            if (messageData.id) {
                const updates: any = {}; // 不设置 status

                // 保存 tokens 数据（用于上下文使用率计算）
                if (messageData.tokens) {
                    updates.tokens = {
                        input: messageData.tokens.input,
                        output: messageData.tokens.output,
                        reasoning: messageData.tokens.reasoning,
                        cache: messageData.tokens.cache
                            ? {
                                  read: messageData.tokens.cache.read,
                                  write: messageData.tokens.cache.write,
                              }
                            : undefined,
                    };
                    console.log("[ChatView] 保存 tokens 数据:", updates.tokens);
                } else {
                    console.log("[ChatView] messageData 没有 tokens 字段");
                }

                // 保存 providerID 和 modelID（用于上下文使用率计算）
                if (messageData.providerID) {
                    updates.providerID = messageData.providerID;
                }
                if (messageData.modelID) {
                    updates.modelID = messageData.modelID;
                }

                console.log("[ChatView] 更新消息:", {
                    sessionId,
                    messageId: messageData.id,
                    updates,
                });
                updateMessage(sessionId, messageData.id, updates);
            }

            // 注意：不在这里设置 setIsGenerating(false) 和 setIsLoading(false)
            // 因为会有多个 step，每个 step 完成不意味着整体完成
            // 整体完成由 sessionIdle 事件或 step-finish 超时检测来触发

            // 智能滚动到底部
            setTimeout(() => smartScrollToBottom(), 100);
        },
        [updateMessage, smartScrollToBottom],
    );

    // 当 currentSessionId 变为 null 时，重置生成状态
    // 这确保在用户点击"New Chat"或清空历史后，输入框不会被禁用
    useEffect(() => {
        if (!currentSessionId) {
            console.log("[ChatView] currentSessionId 变为 null，重置生成状态");
            setIsLoading(false);
            setIsStepActive(false);
            // 重置会话创建标志，允许创建新会话
            isCreatingSessionRef.current = false;
            // 清除待发送消息
            pendingSendMessageRef.current = null;
            if (stepFinishTimeoutRef.current) {
                clearTimeout(stepFinishTimeoutRef.current);
                stepFinishTimeoutRef.current = null;
            }
        }
    }, [currentSessionId]);

    // 组件挂载时初始化：先请求连接状态
    // NOTE: Use useEffect (not useLayoutEffect) to avoid setState-in-layout
    // causing React error #185. sessionsSize 已是标量，effect 不因 session 内部状态变化而重跑
    useEffect(() => {
        // 需要 vscode 环境
        if (typeof window === "undefined" || !(window as any).vscode) {
            return;
        }

        // 如果正在创建新会话（用户点击了 New Chat），仍需请求连接状态，但不加载历史会话
        if (isCreatingNewChat) {
            console.log("[ChatView] 正在创建新会话，请求连接状态但不加载历史会话");
            setIsLoading(false);
            // Mark as requested so that when isCreatingNewChat flips to false the
            // effect does not fire a second getConnectionStatus (double-request bug).
            setHasRequestedSession(true);

            // 【关键修复】仍需请求连接状态，确保前端知道后端已连接
            // 延迟请求，确保消息监听器已注册
            setTimeout(() => {
                if (typeof window !== "undefined" && (window as any).vscode) {
                    console.log("[ChatView] 发送 getConnectionStatus 请求（创建新会话模式）");
                    (window as any).vscode.postMessage({
                        type: "opencode.getConnectionStatus",
                    });
                }
            }, 50);
            return;
        }

        // 如果 sessions 中有数据（用 sessionsSize 而非 sessions 避免 Map 引用不稳定）
        if (sessionsSize > 0) {
            // 读取当前 sessions Map（via getState 避免进入 deps）
            const currentSessions = useOpenCodeStore.getState().sessions;
            // 如果 currentSessionId 存在且在 sessions 中，跳过初始化
            if (currentSessionId && currentSessions.has(currentSessionId)) {
                console.log("[ChatView] 已有会话且在 sessions 中，跳过初始化:", currentSessionId);
                setIsLoading(false);
                return;
            }
            // 如果 currentSessionId 为 null，选择最近的会话（但创建新会话时跳过）
            // 关键修复：当 openTabs 为空时不自动恢复（用户主动关闭了所有 tab）
            if (!currentSessionId) {
                const currentOpenTabs = useOpenCodeStore.getState().openTabs;
                if (currentOpenTabs.length === 0) {
                    console.log("[ChatView] openTabs 为空（用户关闭了所有 tab），不自动恢复会话");
                    setIsLoading(false);
                    return;
                }
                console.log("[ChatView] sessions 已有数据，currentSessionId 为 null，选择最近会话");
                const sortedSessions = Array.from(currentSessions.values()).sort(
                    (a, b) => (b.updatedAt || 0) - (a.updatedAt || 0)
                );
                if (sortedSessions.length > 0) {
                    const recentSession = sortedSessions[0];
                    console.log("[ChatView] 自动选择最近会话:", recentSession.sessionId);
                    setCurrentSessionId(recentSession.sessionId);
                    setIsLoading(false);

                    // 如果该会话没有消息，请求加载消息（via getState 避免 messagesMap 进入 deps）
                    const sessionMessages = useOpenCodeStore.getState().messages.get(recentSession.sessionId);
                    if (!sessionMessages || sessionMessages.length === 0) {
                        console.log("[ChatView] 请求加载会话消息:", recentSession.sessionId);
                        (window as any).vscode.postMessage({
                            type: "opencode.getSessionMessages",
                            sessionId: recentSession.sessionId,
                        });
                    }
                }
                return;
            }
            // currentSessionId 存在但不在 sessions 中，需要重新加载会话列表
            console.log("[ChatView] currentSessionId 存在但不在 sessions 中，重新加载:", currentSessionId);
        }

        // 如果已经请求过，避免重复请求
        if (hasRequestedSession) {
            return;
        }

        console.log("[ChatView] 初始化：请求连接状态");
        setHasRequestedSession(true);
        setIsLoading(true);

        // 延迟请求连接状态，确保消息监听器已注册
        // 这解决了从 CANNBot 直接切换到 opencode 时的竞态条件
        setTimeout(() => {
            if (typeof window !== "undefined" && (window as any).vscode) {
                console.log("[ChatView] 发送 getConnectionStatus 请求");
                (window as any).vscode.postMessage({
                    type: "opencode.getConnectionStatus",
                });
            }
        }, 50); // 50ms 延迟，确保监听器已注册
    }, [currentSessionId, sessionsSize, hasRequestedSession, setHasRequestedSession, isCreatingNewChat]);

    // 当连接状态变为 CONNECTED 且还没有加载会话时，请求会话列表
    const hasLoadedSessionsRef = useRef(false);
    useEffect(() => {
        // 需要 vscode 环境
        if (typeof window === "undefined" || !(window as any).vscode) {
            return;
        }

        // 只有在连接成功且还没有加载会话时才请求
        if (connectionStatus === OpenCodeConnectionStatus.CONNECTED && !hasLoadedSessionsRef.current && sessionsSize === 0) {
            console.log("[ChatView] 连接成功，请求会话列表");
            hasLoadedSessionsRef.current = true;

            // 请求最近会话列表（limit: 1）
            (window as any).vscode.postMessage({
                type: "opencode.listSessions",
                limit: 1,
                roots: true,
                forStartup: true,
            });
        }
    }, [connectionStatus, sessionsSize]);

    // 追踪是否已请求过工具栏数据
    const hasRequestedToolbarDataRef = useRef(false);

    // 追踪是否处于 team 模式切换中（server 重启期间）
    // 此标志不被 disconnect 重置，用于阻止 useEffect 在重启期间发送空请求
    const teamModeTransitionRef = useRef(false);

    // 追踪哪些 session 已请求过历史消息（per-session 去重）
    const hasRequestedHistoryRef = useRef<Set<string>>(new Set());

    // 记录上一次的模式，用于检测模式切换
    const prevActiveModeRef = useRef<SessionMode | null>(null);

    // 监听模式切换：当 activeMode 变为 OPENCODE 时，重置请求状态
    useEffect(() => {
        const prevMode = prevActiveModeRef.current;

        // 检测切换到 OpenCode 模式（从其他模式切换过来，或者是首次挂载时就是 OpenCode 模式）
        const isInitialMountWithOpenCode = prevMode === null && activeMode === SessionMode.OPENCODE;
        const isModeChangeToOpenCode = prevMode !== null && prevMode !== SessionMode.OPENCODE && activeMode === SessionMode.OPENCODE;

        if (isInitialMountWithOpenCode || isModeChangeToOpenCode) {
            console.log("[ChatView] 检测到 OpenCode 模式", {
                isInitialMount: isInitialMountWithOpenCode,
                isModeChange: isModeChangeToOpenCode,
                prevMode,
                activeMode
            });
            hasRequestedToolbarDataRef.current = false;
            teamModeTransitionRef.current = false;
            hasRequestedHistoryRef.current.clear();
            hasLoadedSessionsRef.current = false;  // 重置会话加载状态

            // 从其他模式切换到 OpenCode 模式时，直接创建新会话，不加载历史会话
            if (isModeChangeToOpenCode) {
                console.log("[ChatView] 从其他模式切换到 OpenCode 模式，设置 isCreatingNewChat=true（创建新会话）");
                setIsCreatingNewChat(true);
            }

            // 重置 hasRequestedSession — 但如果 isCreatingNewChat 已为 true，
            // useEffect 1687 已经设置了 hasRequestedSession=true，这里不能再重置为 false，
            // 否则两个 useEffect 会互相打架导致 React error #185（Maximum update depth exceeded）。
            const currentIsCreatingNewChat = useOpenCodeStore.getState().isCreatingNewChat;
            if (!currentIsCreatingNewChat) {
                setHasRequestedSession(false);
            }
        }

        // 更新 ref（在检测之后）
        prevActiveModeRef.current = activeMode;
    }, [activeMode, setHasRequestedSession, setIsCreatingNewChat]);

    // 当 selectedModel 变化时，保存到后端 globalState（以便在 webview 重新加载时恢复）
    useEffect(() => {
        // 只在 OpenCode 模式下保存
        if (activeMode !== SessionMode.OPENCODE) {
            return;
        }

        if (selectedModel && typeof window !== "undefined" && (window as any).vscode) {
            console.log("[ChatView] 保存 selectedModel 到后端:", selectedModel);
            (window as any).vscode.postMessage({
                type: "opencode.setSelectedModel",
                model: selectedModel,
            });
        }
    }, [selectedModel, activeMode]);

    // 当连接成功或已有 session 时，请求工具栏相关数据
    // 注意：activeMode 用于检测模式切换，当切换到 OpenCode 模式时需要重新请求数据
    useEffect(() => {
        // 只在 OpenCode 模式下请求工具栏数据
        if (activeMode !== SessionMode.OPENCODE) {
            console.log("[ChatView] 非 OpenCode 模式，跳过工具栏数据请求");
            return;
        }

        // 只请求一次，且需要 vscode 环境
        // 如果处于 team 切换中，跳过（数据将由 teamModeReady 填充）
        if (
            hasRequestedToolbarDataRef.current ||
            teamModeTransitionRef.current ||
            typeof window === "undefined" ||
            !(window as any).vscode
        ) {
            console.log("[ChatView] 跳过工具栏数据请求", {
                hasRequested: hasRequestedToolbarDataRef.current,
                hasVscode: !!(window as any).vscode,
            });
            return;
        }

        // 条件: 必须连接成功才请求工具栏数据
        const isConnected = connectionStatus === OpenCodeConnectionStatus.CONNECTED;

        console.log("[ChatView] 检查是否请求工具栏数据:", { isConnected, connectionStatus, activeMode });

        if (isConnected) {
            hasRequestedToolbarDataRef.current = true;
            console.log("[ChatView] 请求工具栏数据，连接状态:", isConnected);

            // 请求 providers 列表
            console.log("[ChatView] 发送 getProviders 请求");
            (window as any).vscode.postMessage({
                type: "opencode.getProviders",
            });
            // 请求 agents 列表
            console.log("[ChatView] 发送 getAgents 请求");
            (window as any).vscode.postMessage({
                type: "opencode.getAgents",
            });
            // 请求命令列表
            console.log("[ChatView] 发送 getCommands 请求");
            (window as any).vscode.postMessage({
                type: "opencode.getCommands",
            });
            // 请求skills列表
            console.log("[ChatView] 发送 getSkills 请求");
            (window as any).vscode.postMessage({
                type: "opencode.getSkills",
            });
            // 请求 config 数据
            console.log("[ChatView] 发送 getConfig 请求");
            (window as any).vscode.postMessage({
                type: "opencode.getConfig",
            });
            // 请求 vcsInfo 数据
            console.log("[ChatView] 发送 getVcsInfo 请求");
            (window as any).vscode.postMessage({
                type: "opencode.getVcsInfo",
            });
            // 请求 MCP 配置文件（用于前端 UI 配置）
            // 注意：loadMcpConfig 会在 MCP 服务器连接后自动发送 mcpStatus 更新
            // 所以不需要单独调用 getMcpStatus，否则会在 MCP 服务器连接前返回空状态
            console.log("[ChatView] 发送 loadMcpConfig 请求");
            (window as any).vscode.postMessage({
                type: "opencode.loadMcpConfig",
            });
            // 请求会话状态（用于会话列表显示状态）
            console.log("[ChatView] 发送 getSessionStatuses 请求");
            (window as any).vscode.postMessage({
                type: "opencode.getSessionStatuses",
            });
            // 请求历史会话列表（用于 Chat History 显示）
            console.log("[ChatView] 发送 listSessions 请求, limit:", sessionsLimit);
            (window as any).vscode.postMessage({
                type: "opencode.listSessions",
                limit: sessionsLimit,  // 使用分页状态中的 limit
                roots: true,  // 只加载根会话
            });
        }
    }, [connectionStatus, sessionsLimit, activeMode]);

    // 页面刷新恢复：当连接成功且有 sessionId 时，请求历史消息
    useEffect(() => {
        // 只请求一次，且需要 vscode 环境
        if (
            typeof window === "undefined" ||
            !(window as any).vscode
        ) {
            return;
        }

        // 【关键】如果是创建新会话模式，不请求历史消息
        if (isCreatingNewChat) {
            console.log("[ChatView] isCreatingNewChat=true，跳过历史消息请求");
            return;
        }

        // 条件: 必须连接成功且有激活的会话
        const isConnected = connectionStatus === OpenCodeConnectionStatus.CONNECTED;
        const hasSession = !!activeSessionId;

        if (isConnected && hasSession) {
            // 检查是否已有消息（避免重复请求）
            const existingMessages = baseMsgsFromStore;
            if (existingMessages.length > 0) {
                console.log("[ChatView] 已有消息，跳过历史消息请求");
                return;
            }
            // per-session 去重：只对没请求过的 session 发请求
            if (hasRequestedHistoryRef.current.has(activeSessionId)) {
                console.log("[ChatView] 已请求过历史消息，跳过:", activeSessionId?.slice(0, 8));
                return;
            }
            hasRequestedHistoryRef.current.add(activeSessionId);
            console.log("[ChatView] 请求历史消息，sessionId:", activeSessionId);
            (window as any).vscode.postMessage({
                type: "opencode.getSessionMessages",
                sessionId: activeSessionId,
                limit: 30,  // 初始加载 30 条消息
            });
        }
    }, [connectionStatus, activeSessionId, baseMsgsFromStore, isCreatingNewChat]);

    // 添加系统消息的辅助函数（使用 activeSessionId 支持多 tab）
    const addSystemMessage = useCallback(
        (text: string) => {
            const sId = useOpenCodeStore.getState().activeTabId || useOpenCodeStore.getState().currentSessionId;
            if (!sId) return;

            const systemMessageId = `system-msg-${Date.now()}`;
            const systemMessage: OpenCodeMessage = {
                id: systemMessageId,
                role: "system",
                parts: [
                    {
                        id: `part-text-${systemMessageId}`,
                        type: OpenCodePartType.TEXT,
                        text,
                    } as OpenCodeTextPart,
                ],
                timestamp: Date.now(),
                sessionId: sId,
                status: "completed",
            };

            addMessage(sId, systemMessage);
            scrollToBottom();
        },
        [currentSessionId, addMessage, scrollToBottom],
    );

    // 使用 ref 存储消息处理器回调，避免依赖变化导致监听器重新注册
    // 初始化为一个空函数，确保永远不为 null
    const handleMessageRef = useRef<((event: MessageEvent) => void)>((event: MessageEvent) => {
        console.log("[ChatView] 消息处理器尚未初始化，消息将被忽略:", event.data?.type);
    });

    // 更新消息处理器回调（当依赖变化时更新 ref，但不重新注册监听器）
    useEffect(() => {
        handleMessageRef.current = (event: MessageEvent) => {
            const message = event.data;
            // 仅关键事件打日志，流式 delta 不打印避免日志爆炸

            // 处理会话创建结果
            if (message && message.type === "opencode.sessionCreated") {
                // 用户已停止生成后，LLM 可能创建新子 session（如"重试"），忽略
                if (generationStoppedRef.current) {
                    return;
                }
                console.log("[ChatView] 处理 sessionCreated 消息:", message);
                if (message.error) {
                    // 会话创建失败，显示错误
                    console.log("[ChatView] 会话创建失败:", message.error);
                    setConnectionError(message.error);
                    setIsLoading(false);
                } else if (message.sessionId) {
                    // 会话创建成功，更新 store
                    console.log("[ChatView] 会话创建成功，sessionId:", message.sessionId);
                    const sessionInfo: OpenCodeSessionInfo = {
                        sessionId: message.sessionId,
                        status: OpenCodeSessionStatus.IDLE,
                        directory: message.directory || directory || "",
                        projectName: message.directory ? extractProjectName(message.directory) : "",
                        createdAt: Date.now(),
                        updatedAt: Date.now(),
                    };
                    // 不立即添加到历史列表，而是存储为临时会话
                    console.log("[ChatView] 设置 pendingSession（不添加到历史）, sessionInfo:", sessionInfo);
                    setPendingSession(sessionInfo);
                    console.log("[ChatView] 调用 setCurrentSessionId:", message.sessionId);
                    setCurrentSessionId(message.sessionId);
                    console.log("[ChatView] 设置 isLoading = false");
                    setIsLoading(false);
                    setConnectionError(null);
                    console.log("[ChatView] 会话状态更新完成");

                    // 连接成功后获取 providers 列表（仅当 useEffect 尚未请求过时）
                    if (typeof window !== "undefined" && (window as any).vscode) {
                        if (!hasRequestedToolbarDataRef.current) {
                            console.log("[ChatView] sessionCreated: 请求获取 providers 列表");
                            (window as any).vscode.postMessage({
                                type: "opencode.getProviders",
                            });
                            console.log("[ChatView] sessionCreated: 请求获取 agents 列表");
                            (window as any).vscode.postMessage({
                                type: "opencode.getAgents",
                            });
                            console.log("[ChatView] sessionCreated: 请求获取 config 数据");
                            (window as any).vscode.postMessage({
                                type: "opencode.getConfig",
                            });
                            console.log("[ChatView] sessionCreated: 请求获取 vcsInfo 数据");
                            (window as any).vscode.postMessage({
                                type: "opencode.getVcsInfo",
                            });
                            // 标记工具栏数据已请求，防止 useEffect 重复发送
                            hasRequestedToolbarDataRef.current = true;
                        } else {
                            console.log("[ChatView] sessionCreated: 工具栏数据已由 useEffect 请求过，跳过");
                        }
                    }

                    // 检查是否有待发送的消息（用户在没有会话时点击发送）
                    console.log("[ChatView] sessionCreated 处理完成，检查待发送消息...");
                    console.log("[ChatView] pendingSendMessageRef.current:", pendingSendMessageRef.current ? "存在" : "null");
                    console.log("[ChatView] handleSendMessageRef.current:", handleSendMessageRef.current ? "存在" : "null");
                    if (pendingSendMessageRef.current) {
                        console.log("[ChatView] 发送待发送的消息");
                        const { originalContent, processedContent, files } = pendingSendMessageRef.current;
                        pendingSendMessageRef.current = null;
                        isCreatingSessionRef.current = false;
                        // 使用 setTimeout 确保状态更新完成后再发送
                        // 使用 handleSendMessageRef.current 获取最新的函数引用
                        setTimeout(() => {
                            console.log("[ChatView] setTimeout 回调执行，handleSendMessageRef.current:", handleSendMessageRef.current ? "存在" : "null");
                            if (handleSendMessageRef.current) {
                                console.log("[ChatView] 通过 ref 发送待发送消息");
                                handleSendMessageRef.current(originalContent, processedContent, files);
                            } else {
                                console.error("[ChatView] handleSendMessageRef.current 为空，无法发送消息");
                            }
                        }, 100);
                    } else {
                        console.log("[ChatView] 没有待发送的消息，pendingSendMessageRef.current 为空");
                        isCreatingSessionRef.current = false;
                    }
                }
            }

            // 处理消息增量更新
            if (message && message.type === "opencode.messageDelta") {
                const { sessionId, data } = message;
                // 用户已停止生成，忽略所有后续 delta（包括 abort 后 LLM 创建的新子 session）
                if (generationStoppedRef.current) {
                    return;
                }
                if (sessionId && data) {
                    // 将 Part 数据添加到消息列表
                    handlePartUpdate(sessionId, data);
                }
            }

            // 处理消息完成
            if (message && message.type === "opencode.messageComplete") {
                const { sessionId, data } = message;
                if (generationStoppedRef.current) {
                    return;
                }
                if (sessionId && data) {
                    handleMessageComplete(sessionId, data);
                }
            }

            // 处理会话状态变化
            if (message && message.type === "opencode.sessionStatusChanged") {
                // 用户已停止生成，忽略后端异步状态事件，防止覆盖本地 IDLE 状态
                if (generationStoppedRef.current) {
                    return;
                }
                console.log("[ChatView] 处理 sessionStatusChanged:", message);
                if (message.sessionInfo && message.sessionInfo.sessionId) {
                    updateSession(message.sessionInfo.sessionId, message.sessionInfo);
                }
            }

            // 处理 session idle 事件
            if (message && message.type === "opencode.sessionIdle") {
                console.log("[ChatView] 处理 sessionIdle:", message);
                if (message.sessionId) {
                    handleSessionIdle(message.sessionId, message.reason, message.message);
                }
            }

            // 处理压缩开始事件
            if (message && message.type === "opencode.compactionStarted") {
                console.log("[ChatView] 处理 compactionStarted:", message);
                const { setIsCompacting } = useOpenCodeStore.getState();
                setIsCompacting(true, message.auto ?? false);
            }

            // 处理压缩完成事件
            if (message && message.type === "opencode.compactionCompleted") {
                console.log("[ChatView] 处理 compactionCompleted:", message);
                const { setIsCompacting } = useOpenCodeStore.getState();
                setIsCompacting(false, false);
            }

            // 处理工具执行超时事件
            if (message && message.type === "opencode.toolTimeout") {
                console.log("[ChatView] ⚠️ 工具执行超时:", message);
                const { toolName, elapsed, callID } = message;
                const elapsedSeconds = Math.round((elapsed || 0) / 1000);
                console.warn(
                    `[ChatView] 工具 ${toolName} (${callID}) 已执行 ${elapsedSeconds} 秒，可能已卡住。` +
                    `请检查 OpenCode 后端日志，或尝试终止当前会话。`
                );
                // 可选：显示一个警告提示给用户
                // setConnectionError(`工具 ${toolName} 执行超时 (${elapsedSeconds}秒)`);
            }

            // 处理权限请求
            if (message && message.type === "opencode.permissionRequested") {
                console.log("[ChatView] 处理 permissionRequested:", message);
                const { sessionId, permission } = message;
                if (sessionId && permission) {
                    // permission 结构（来自 OpenCode SDK v2）：
                    // - permission.permission: 权限类型名称（如 "bash", "edit", "read"）
                    // - permission.tool: { messageID, callID } - 工具调用引用
                    // - permission.metadata: { tool, command, path 等 }
                    addPendingPermission({
                        id: permission.id || permission.requestID,
                        sessionId,
                        requestID: permission.requestID,
                        // 权限类型名称（如 "bash", "edit", "read"）
                        permissionName: permission.permission,
                        // 工具调用引用（用于响应时定位）
                        toolCallRef: permission.tool,
                        // 从 metadata 中提取详细信息
                        tool: permission.metadata?.tool,
                        path: permission.metadata?.path || permission.path,
                        command: permission.metadata?.command || permission.command,
                        message: permission.message || permission.metadata?.message,
                        suggestions: permission.suggestions || permission.metadata?.suggestions,
                    });
                }
            }

            // 处理权限已响应（SDK 的 permission.replied 事件）
            if (message && message.type === "opencode.permissionReplied") {
                console.log("[ChatView] 处理 permissionReplied:", message);
                const { requestID } = message;
                if (requestID) {
                    removePendingPermission(requestID);
                }
            }

            // 处理权限已响应（旧消息类型，保持兼容）
            if (message && message.type === "opencode.permissionResolved") {
                console.log("[ChatView] 处理 permissionResolved:", message);
                const { permissionId } = message;
                if (permissionId) {
                    removePendingPermission(permissionId);
                }
            }

            // 处理会话状态列表
            if (message && message.type === "opencode.sessionStatuses") {
                // 用户已停止生成，忽略后端批量状态更新，防止覆盖本地 IDLE 状态
                if (generationStoppedRef.current) {
                    return;
                }
                console.log("[ChatView] 处理 sessionStatuses:", message.statuses);
                if (message.statuses && !message.error) {
                    updateSessionStatuses(message.statuses);
                } else if (message.error) {
                    console.warn("[ChatView] sessionStatuses 错误:", message.error);
                }
            }

            // 处理会话历史消息
            if (message && message.type === "opencode.sessionMessages") {
                console.log("[ChatView] 处理 sessionMessages:", {
                    sessionId: message.sessionId,
                    messageCount: message.messages?.length || 0,
                    error: message.error,
                    prepend: message.prepend
                });
                if (message.sessionId && message.messages && !message.error) {
                    // 打印前 3 条消息的结构用于调试
                    console.log("[ChatView] sessionMessages 原始数据结构示例:");
                    message.messages.slice(0, 3).forEach((msg: any, index: number) => {
                        const info = msg.info || msg;
                        console.log(`[ChatView] 消息 ${index}:`, {
                            id: info.id,
                            role: info.role,
                            parentID: info.parentID,
                            finish: info.finish,
                            partsCount: msg.parts?.length,
                            partsTypes: msg.parts?.map((p: any) => p.type),
                            time: info.time,
                        });
                    });

                    // 将原始消息转换为 OpenCodeMessage 格式
                    // SDK 返回格式: { info: { id, role, time, parentID, finish, ... }, parts: [...] }
                    // 注意：服务器可能为每个 step 返回独立的 assistant 消息，需要合并具有相同 parentID 的消息
                    const rawMessages = message.messages.map((msg: any) => {
                        const info = msg.info || msg;
                        return {
                            id: info.id || `msg-${Date.now()}-${Math.random()}`,
                            role: info.role || "assistant",
                            parentID: info.parentID,
                            finish: info.finish,
                            parts: msg.parts || [],
                            timestamp: info.time?.created || info.time || Date.now(),
                            sessionId: message.sessionId,
                            status: info.status || "completed",
                            providerID: info.providerID,
                            modelID: info.modelID,
                            tokens: info.tokens,
                        };
                    });

                    // palot-aligned: keep each SDK message independent, group into turns at render time
                    // No merging — turn grouping via groupMessagesIntoTurns() handles display
                    const filteredMessages = rawMessages.map((msg: any) => ({
                        ...msg,
                        parts: (msg.parts || []).filter((p: any) =>
                            p.type !== "step-start" && p.type !== "step-finish"
                        ),
                    }));

                    if (message.prepend) {
                        prependMessages(message.sessionId, filteredMessages);
                        console.log("[ChatView] 更早消息已加载并追加到前面:", filteredMessages.length, "条");
                    } else {
                        setSessionMessages(message.sessionId, filteredMessages);
                        console.log(`[ChatView] 历史消息已加载: ${filteredMessages.length} 条`);
                    }
                } else if (message.error) {
                    console.warn("[ChatView] sessionMessages 错误:", message.error);
                    // 如果是 prepend 模式，重置加载状态
                    if (message.prepend && message.sessionId) {
                        setMessagesPagination(message.sessionId, true, false);
                    }
                }
            }

            // 处理会话列表（来自 listSessions 请求）
            if (message && message.type === "opencode.sessions") {
                console.log("[ChatView] 处理 sessions:", message.sessions?.length || 0, "个会话", "forStartup:", message.forStartup, "append:", message.append, "isLoadMore:", message.isLoadMore);
                if (message.sessions && !message.error) {
                    // 将会话列表转换为 OpenCodeSessionInfo 格式并更新到 store
                    const sessionInfos = message.sessions.map((s: any) => ({
                        sessionId: s.id,
                        status: (() => {
                            const statusMap: Record<string, any> = {
                                "idle": OpenCodeSessionStatus.IDLE,
                                "running": OpenCodeSessionStatus.RUNNING,
                                "waiting": OpenCodeSessionStatus.WAITING,
                                "completed": OpenCodeSessionStatus.COMPLETED,
                                "error": OpenCodeSessionStatus.ERROR,
                            };
                            return statusMap[s.status || "idle"] || OpenCodeSessionStatus.IDLE;
                        })(),
                        title: s.title || "Chat",
                        directory: s.directory || "",
                        createdAt: s.time?.created || Date.now(),
                        updatedAt: s.time?.updated || Date.now(),
                    }));

                    // 如果是追加模式（旧逻辑，保留兼容性）
                    if (message.append) {
                        useOpenCodeStore.getState().appendSessions(sessionInfos);
                        console.log("[ChatView] 追加会话到列表:", sessionInfos.length, "个");
                        setIsLoadingMoreSessions(false);
                    }
                    // 如果是加载更多模式（参考 palot：替换会话列表并更新 limit）
                    else if (message.isLoadMore) {
                        const newLimit = message.sessions.length;
                        const hasMore = sessionInfos.length >= newLimit;
                        useOpenCodeStore.getState().setSessionsWithLimit(sessionInfos, newLimit, hasMore);
                        console.log("[ChatView] 加载更多完成，更新会话列表:", sessionInfos.length, "个，新 limit:", newLimit, "hasMore:", hasMore);
                        setIsLoadingMoreSessions(false);
                    }
                    // 如果是启动时的请求（forStartup: true）且有会话
                    // 使用 getState() 获取最新的 currentSessionId，避免闭包问题
                    else if (message.forStartup) {
                        const latestSessionId = useOpenCodeStore.getState().currentSessionId;
                        const currentSessions = useOpenCodeStore.getState().sessions;

                        // 无论是否有 currentSessionId，都要更新会话列表
                        if (sessionInfos.length > 0) {
                            // 添加到历史列表
                            sessionInfos.forEach((s: OpenCodeSessionInfo) => addSession(s));
                            console.log("[ChatView] 启动时加载会话列表:", sessionInfos.length, "个");
                        }

                        // 检查是否需要设置当前会话
                        if (!latestSessionId) {
                            // 【关键】如果是创建新会话模式，不自动选择历史会话
                            const isCreatingNew = useOpenCodeStore.getState().isCreatingNewChat;
                            if (isCreatingNew) {
                                console.log("[ChatView] 启动时 isCreatingNewChat=true，跳过自动选择最近会话");
                                setIsLoading(false);
                            }
                            // 没有 currentSessionId，使用最近的会话
                            else if (sessionInfos.length > 0) {
                                const recentSession = sessionInfos[0];
                                console.log("[ChatView] 启动时找到最近会话，使用它:", recentSession.sessionId);
                                setCurrentSessionId(recentSession.sessionId);
                                setIsLoading(false);

                                // 加载该会话的消息
                                if (typeof window !== "undefined" && (window as any).vscode) {
                                    console.log("[ChatView] 请求加载最近会话的消息:", recentSession.sessionId);
                                    (window as any).vscode.postMessage({
                                        type: "opencode.getSessionMessages",
                                        sessionId: recentSession.sessionId,
                                    });
                                }

                                // 检查是否有待发送的消息
                                if (pendingSendMessageRef.current) {
                                    console.log("[ChatView] 发现待发送消息，使用已加载的会话发送:", recentSession.sessionId);
                                    const { originalContent, processedContent, files } = pendingSendMessageRef.current;
                                    pendingSendMessageRef.current = null;
                                    isCreatingSessionRef.current = false;
                                    setTimeout(() => {
                                        if (handleSendMessageRef.current) {
                                            handleSendMessageRef.current(originalContent, processedContent, files);
                                        }
                                    }, 100);
                                }
                            } else {
                                // 没有会话，可能是服务器还没加载完，尝试重试
                                console.log("[ChatView] 启动时没有最近会话，等待后重试");

                                // 重试获取会话列表
                                // 允许重试 3 次，每次间隔 1 秒
                                const startupRetryCountRef = (window as any).__startupRetryCountRef || { count: 0 };
                                (window as any).__startupRetryCountRef = startupRetryCountRef;

                                if (startupRetryCountRef.count < 3) {
                                    startupRetryCountRef.count++;
                                    console.log(`[ChatView] 启动时获取会话列表为空，重试 (${startupRetryCountRef.count}/3)`);

                                    // 重置 hasLoadedSessionsRef，允许再次请求
                                    hasLoadedSessionsRef.current = false;
                                    setHasRequestedSession(false);

                                    // 等待 1 秒后重试
                                    setTimeout(() => {
                                        if (typeof window !== "undefined" && (window as any).vscode) {
                                            (window as any).vscode.postMessage({
                                                type: "opencode.listSessions",
                                                limit: 1,
                                                roots: true,
                                                forStartup: true,
                                            });
                                        }
                                    }, 1000);
                                } else {
                                    // 重试次数用完，显示空状态
                                    console.log("[ChatView] 启动时获取会话列表重试失败，显示空状态");
                                    startupRetryCountRef.count = 0; // 重置计数器
                                    setIsLoading(false);
                                }
                            }
                        } else {
                            // currentSessionId 存在，检查是否在 sessions 中
                            const sessionExists = currentSessions.has(latestSessionId) ||
                                sessionInfos.some((s: OpenCodeSessionInfo) => s.sessionId === latestSessionId);

                            if (sessionExists) {
                                console.log("[ChatView] currentSessionId 存在且在会话列表中:", latestSessionId);
                                // 如果该会话没有消息，请求加载消息（via getState 避免订阅全量 Map）
                                const msgs = useOpenCodeStore.getState().messages;
                                const sessionMessages = msgs.get(latestSessionId);
                                if ((!sessionMessages || sessionMessages.length === 0) &&
                                    typeof window !== "undefined" && (window as any).vscode) {
                                    console.log("[ChatView] 请求加载会话消息:", latestSessionId);
                                    (window as any).vscode.postMessage({
                                        type: "opencode.getSessionMessages",
                                        sessionId: latestSessionId,
                                    });
                                }
                            } else {
                                // currentSessionId 不在服务器返回的会话列表中
                                // 但本地 store 中可能仍有该会话（比如删除所有消息后会话变为空但仍存在）
                                // 检查两个地方：sessions Map 和 store.messages（store.messages 包含空会话）
                                const msgs = useOpenCodeStore.getState().messages;
                                const localSessionExists = currentSessions.has(latestSessionId) ||
                                    msgs.has(latestSessionId);

                                if (localSessionExists) {
                                    // 本地仍有该会话，保持在当前会话（不自动切换）
                                    console.log("[ChatView] currentSessionId 不在服务器返回的列表中，但本地存在，保持当前会话:", latestSessionId);
                                    // 如果该会话没有消息，可能是刚删除完所有消息，不请求加载历史
                                    const sessionMessages = msgs.get(latestSessionId);
                                    if (sessionMessages && sessionMessages.length > 0 &&
                                        typeof window !== "undefined" && (window as any).vscode) {
                                        console.log("[ChatView] 请求加载会话消息:", latestSessionId);
                                        (window as any).vscode.postMessage({
                                            type: "opencode.getSessionMessages",
                                            sessionId: latestSessionId,
                                        });
                                    }
                                } else if (sessionInfos.length > 0) {
                                    // 本地也没有该会话，使用最近的会话
                                    const recentSession = sessionInfos[0];
                                    console.log("[ChatView] currentSessionId 本地和服务器都不存在，使用最近的会话:", recentSession.sessionId);
                                    setCurrentSessionId(recentSession.sessionId);

                                    // 加载该会话的消息
                                    if (typeof window !== "undefined" && (window as any).vscode) {
                                        (window as any).vscode.postMessage({
                                            type: "opencode.getSessionMessages",
                                            sessionId: recentSession.sessionId,
                                        });
                                    }
                                } else {
                                    // 没有会话，清空 currentSessionId
                                    console.log("[ChatView] 没有会话，清空 currentSessionId");
                                    setCurrentSessionId(null);
                                }
                            }
                            setIsLoading(false);
                        }
                    } else {
                        // 非启动时的请求，正常更新会话列表
                        useOpenCodeStore.getState().setSessions(sessionInfos);
                        console.log("[ChatView] 会话列表已更新到 store:", sessionInfos.length, "个");
                    }
                } else if (message.error) {
                    console.warn("[ChatView] 获取会话列表失败:", message.error);
                    // 获取失败时，显示空状态，不自动创建会话，只在用户发送第一条消息时才创建会话
                    if (message.forStartup) {
                        console.log("[ChatView] 启动时获取会话列表失败，显示空状态");
                        setIsLoading(false);
                    }
                    // 如果是加载更多或追加模式，重置加载状态
                    if (message.append || message.isLoadMore) {
                        setIsLoadingMoreSessions(false);
                    }
                }
            }

            // 处理会话删除结果
            if (message && message.type === "opencode.sessionDeleted") {
                console.log("[ChatView] 处理 sessionDeleted:", message.sessionId);
                if (message.sessionId && !message.error) {
                    // 从 store 中移除会话（如果还没有被移除）
                    const currentSessions = useOpenCodeStore.getState().sessions;
                    if (currentSessions.has(message.sessionId)) {
                        useOpenCodeStore.getState().removeSession(message.sessionId);
                        console.log("[ChatView] 会话已从 store 删除:", message.sessionId);
                    }
                } else if (message.error) {
                    console.warn("[ChatView] 删除会话失败:", message.error);
                }
            }

            // 处理会话清空结果（删除旧会话并创建新会话）
            if (message && message.type === "opencode.sessionCleared") {
                console.log("[ChatView] 处理 sessionCleared:", message);
                if (message.error) {
                    // 清空失败，显示错误
                    console.error("[ChatView] 清空会话失败:", message.error);
                    addSystemMessage(`❌ 清空会话失败: ${message.error}`);
                } else if (message.sessionId) {
                    // 清空成功
                    console.log("[ChatView] 会话清空成功，新会话 ID:", message.sessionId);

                    // 1. 移除旧会话（如果存在）
                    if (message.oldSessionId) {
                        const currentSessions = useOpenCodeStore.getState().sessions;
                        if (currentSessions.has(message.oldSessionId)) {
                            useOpenCodeStore.getState().removeSession(message.oldSessionId);
                        }
                    }

                    // 2. 创建新会话信息（与 sessionCreated 保持一致）
                    const sessionInfo: OpenCodeSessionInfo = {
                        sessionId: message.sessionId,
                        status: OpenCodeSessionStatus.IDLE,
                        directory: message.directory || "",
                        projectName: message.directory ? extractProjectName(message.directory) : "",
                        createdAt: Date.now(),
                        updatedAt: Date.now(),
                    };

                    // 3. 使用 pendingSession 存储新会话（不添加到历史列表，与 sessionCreated 一致）
                    console.log("[ChatView] 设置 pendingSession（不添加到历史）, sessionInfo:", sessionInfo);
                    setPendingSession(sessionInfo);
                    setCurrentSessionId(message.sessionId);

                    // 4. 清空新会话的消息列表
                    useOpenCodeStore.getState().clearSessionMessages(message.sessionId);

                    // 5. 显示成功消息
                    addSystemMessage("✅ 会话已清空，新会话已创建");
                }
            }

            // 处理会话重命名结果
            if (message && message.type === "opencode.sessionRenamed") {
                console.log("[ChatView] 处理 sessionRenamed:", message.sessionId, "新标题:", message.title);
                if (message.sessionId && message.title && !message.error) {
                    // 更新 store 中的会话标题
                    useOpenCodeStore.getState().updateSession(message.sessionId, {
                        title: message.title,
                        updatedAt: Date.now(),
                    });
                    console.log("[ChatView] 会话已重命名:", message.sessionId, "新标题:", message.title);
                } else if (message.error) {
                    console.warn("[ChatView] 重命名会话失败:", message.error);
                }
            }

            // 处理单个会话信息（从历史列表点击会话时使用）
            if (message && message.type === "opencode.sessionInfo") {
                console.log("[ChatView] 处理 sessionInfo:", message.sessionId, "error:", message.error);
                if (message.session && !message.error) {
                    // 会话存在，添加到 store
                    const s = message.session;
                    const sessionInfo: OpenCodeSessionInfo = {
                        sessionId: s.id,
                        status: (() => {
                            const statusMap: Record<string, any> = {
                                "idle": OpenCodeSessionStatus.IDLE,
                                "running": OpenCodeSessionStatus.RUNNING,
                                "waiting": OpenCodeSessionStatus.WAITING,
                                "completed": OpenCodeSessionStatus.COMPLETED,
                                "error": OpenCodeSessionStatus.ERROR,
                            };
                            return statusMap[s.status || "idle"] || OpenCodeSessionStatus.IDLE;
                        })(),
                        title: s.title || "Chat",
                        directory: s.directory || "",
                        createdAt: s.time?.created || Date.now(),
                        updatedAt: s.time?.updated || Date.now(),
                    };
                    addSession(sessionInfo);
                    setCurrentSessionId(s.id);
                    setIsLoading(false);
                    console.log("[ChatView] 会话信息已添加到 store:", sessionInfo.sessionId);

                    // 加载该会话的消息
                    if (typeof window !== "undefined" && (window as any).vscode) {
                        (window as any).vscode.postMessage({
                            type: "opencode.getSessionMessages",
                            sessionId: s.id,
                        });
                    }
                }
            }

            // 处理通用错误
            if (message && message.type === "opencode.error") {
                console.log("[ChatView] 处理 opencode.error:", message.error);
                setConnectionError(formatErrorMessage(message.error));
                setIsLoading(false);
            }

            // 处理连接状态变化
            if (message && message.type === "opencode.connectionStatusChanged") {
                console.log("[ChatView] 处理 connectionStatusChanged:", message.status);
                setConnectionStatus(message.status);
            }

            // 处理模式切换确认（包含连接状态，解决竞态条件）
            if (message && message.type === "sessionModeChanged") {
                console.log("[ChatView] 处理 sessionModeChanged:", message.mode, "connectionStatus:", message.connectionStatus);
                // 如果切换到 opencode 模式且携带了连接状态，直接设置
                if (message.mode === "opencode" && message.connectionStatus !== undefined) {
                    console.log("[ChatView] 从 sessionModeChanged 获取连接状态:", message.connectionStatus);
                    setConnectionStatus(message.connectionStatus);
                }
            }

            // 处理 providers 列表
            if (message && message.type === "opencode.providers") {
                // 清除 loading 状态
                setIsLoadingProviders(false);

                // Debug: 打印完整消息内容
                console.log("[ChatView] 收到 opencode.providers 消息，完整内容:", JSON.stringify(message));
                console.log("[ChatView] savedSelectedModel 值:", message.savedSelectedModel, "类型:", typeof message.savedSelectedModel);
                console.log("[ChatView] savedSelectedModel 是否为真:", !!message.savedSelectedModel);
                if (message.savedSelectedModel) {
                    console.log("[ChatView] savedSelectedModel 详细内容:", JSON.stringify(message.savedSelectedModel));
                }

                if (message.providers) {
                    setProviders({
                        providers: message.providers,
                        defaults: message.defaults || {},
                    });

                    // 如果后端返回了保存的 selectedModel，则恢复它
                    // 无论当前是否有 selectedModel，都使用后端保存的值（因为 localStorage 可能不可靠）
                    if (message.savedSelectedModel) {
                        console.log("[ChatView] 从后端恢复 selectedModel:", message.savedSelectedModel);
                        setSelectedModel(message.savedSelectedModel);
                    } else {
                        // 使用 getState() 获取最新的 selectedModel，避免闭包问题
                        const currentSelectedModel = activeSessionId ? (useOpenCodeStore.getState()._selectedModelBySession.get(activeSessionId) ?? null) : null;
                        console.log("[ChatView] 后端未返回 savedSelectedModel，当前 store selectedModel:", currentSelectedModel);
                    }
                } else if (message.error) {
                    console.error("[ChatView] 获取 providers 失败:", message.error);
                }
            }

            // 处理 config 数据
            if (message && message.type === "opencode.config") {
                console.log("[ChatView] 处理 config:", message.config);
                if (message.config) {
                    setConfigData(message.config);
                }
            }

            // 处理 vcsInfo 数据
            if (message && message.type === "opencode.vcsInfo") {
                console.log("[ChatView] 处理 vcsInfo:", message);
                if (message.vcs) {
                    console.log("[ChatView] 设置 vcsData:", message.vcs);
                    setVcsData(message.vcs);
                } else if (message.error) {
                    console.warn("[ChatView] vcsInfo 错误:", message.error);
                } else {
                    console.warn("[ChatView] vcsInfo 没有 vcs 数据");
                }
            }

            // 处理 agents 列表
            if (message && message.type === "opencode.agents") {
                console.log("[ChatView] 处理 agents:", message.agents);
                if (message.agents) {
                    setAgents(message.agents);
                }
            }

            // 处理命令列表
            if (message && message.type === "opencode.commands") {
                console.log("[ChatView] 处理命令列表:", message.commands);
                console.log("[ChatView] 命令数量:", message.commands?.length || 0);
                if (message.commands) {
                    setServerCommands(message.commands);
                    console.log(
                        "[ChatView] 服务器命令已设置:",
                        message.commands.map((c: any) => c.name),
                    );
                }
            }

            // 处理skills列表
            if (message && message.type === "opencode.skills") {
                console.log("[ChatView] 处理skills列表:", message.skills);
                if (message.skills) {
                    setSkills(message.skills);
                }
            }

            // 处理 provider 认证方法
            if (message && message.type === "opencode.providerAuthMethods") {
                console.log("[ChatView] 处理 provider 认证方法:", message.authMethods);
                if (message.authMethods) {
                    setProviderAuthMethods(message.authMethods);
                }
            }

            // 处理 MCP 状态
            if (message && message.type === "opencode.mcpStatus") {
                console.log("[ChatView] 处理 MCP 状态:", message.status);
                if (message.status && !message.error) {
                    // 将后端 MCP 状态同步到本地 store
                    const { setServerStatus } = useOpenCodeMCPStore.getState();
                    const statusData = message.status as Record<string, any>;

                    // 如果状态为空对象，跳过更新（服务器可能还在连接中）
                    const statusEntries = Object.entries(statusData);
                    if (statusEntries.length === 0) {
                        console.log("[ChatView] MCP 状态为空对象，跳过更新（服务器可能还在连接中）");
                    } else {
                        // 只更新现有服务器的状态，不清空服务器
                        statusEntries.forEach(([name, statusInfo]: [string, any]) => {
                            // 将后端状态映射到前端状态
                            let status: "connected" | "disconnected" | "connecting" | "error" | "disabled" = "disconnected";
                            const backendStatus = statusInfo.status as string;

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

                            console.log(`[ChatView] 设置 MCP 服务器 ${name} 状态: ${status}${statusInfo.error ? ` (错误: ${statusInfo.error})` : ""}`);
                            setServerStatus(name, status, statusInfo.error);
                        });
                    }
                }
            }

            // MCP 配置加载结果已在 useMessageHandlers.ts 中处理
            // 这里不再重复处理，避免重复导入

            // 处理 sessionForked 事件
            if (message && message.type === "opencode.sessionForked") {
                console.log("[ChatView] 处理会话 fork:", message);
                if (message.newSessionId && message.newSession) {
                    // Fork 成功，使用服务器返回的完整会话信息
                    const serverSession = message.newSession as any;
                    const newSession: OpenCodeSessionInfo = {
                        sessionId: message.newSessionId,
                        status: OpenCodeSessionStatus.IDLE,
                        directory: serverSession.directory || directory || "",
                        projectName: serverSession.directory
                            ? extractProjectName(serverSession.directory)
                            : directory
                              ? extractProjectName(directory)
                              : "",
                        createdAt: serverSession.createdAt || Date.now(),
                        updatedAt: serverSession.updatedAt || Date.now(),
                    };
                    addSession(newSession);

                    // 将新会话添加到跳过自动加载列表，防止 App.tsx 中的 useEffect 自动加载历史消息
                    // fork 后的新会话应该有 AI 记忆但 UI 不显示历史消息
                    addSkipAutoLoad(message.newSessionId);

                    // 为新会话初始化空消息数组
                    setSessionMessages(message.newSessionId, []);

                    // 然后切换会话 ID（这会触发 useEffect）
                    setCurrentSessionId(message.newSessionId);

                    // 重置生成状态，确保新会话不显示"正在生成"
                    setSessionRunning(message.newSessionId, false);
                    setIsLoading(false);
                    setIsStepActive(false);

                    // 清除超时计时器
                    if (stepFinishTimeoutRef.current) {
                        clearTimeout(stepFinishTimeoutRef.current);
                        stepFinishTimeoutRef.current = null;
                    }

                    // 添加系统提示消息到旧会话（被 fork 的会话），告知用户 fork 成功
                    const originalSessionId = message.sessionId; // 旧会话 ID
                    const newSessionIdShort = message.newSessionId.slice(0, 16);
                    const originalSystemMessageId = `system-msg-fork-${Date.now()}`;
                    const originalSystemMessage: OpenCodeMessage = {
                        id: originalSystemMessageId,
                        sessionId: originalSessionId,
                        role: "system",
                        parts: [
                            {
                                id: `part-text-${originalSystemMessageId}`,
                                type: OpenCodePartType.TEXT,
                                text: `✅ 会话已 fork 到新会话: ${newSessionIdShort}...`,
                            } as OpenCodeTextPart,
                        ],
                        timestamp: Date.now(),
                        status: "completed",
                    };
                    addMessage(originalSessionId, originalSystemMessage);

                    console.log("[ChatView] 已切换到 fork 的新会话:", message.newSessionId);
                }
                if (message.error) {
                    console.error("[ChatView] Fork 失败:", message.error);
                    addSystemMessage(`⚠️ Fork 失败: ${message.error}`);
                }
            }

            // 处理 sessionCompacted 事件
            if (message && message.type === "opencode.sessionCompacted") {
                console.log("[ChatView] 处理会话压缩:", message);
                const sessionId = message.sessionId || currentSessionId;
                if (message.error) {
                    console.error("[ChatView] 压缩失败:", message.error);
                    addSystemMessage(`⚠️ 压缩会话失败: ${message.error}`);
                } else if (sessionId) {
                    addSystemMessage("✅ 会话已压缩");
                }
            }

            // 处理 sessionReverted 事件 (undo)
            if (message && message.type === "opencode.sessionReverted") {
                console.log("[ChatView] 处理会话撤销:", message);
                const sessionId = message.sessionId || currentSessionId;
                if (message.error) {
                    console.error("[ChatView] 撤销失败:", message.error);
                    addSystemMessage(`⚠️ 撤销失败: ${message.error}`);
                } else if (sessionId && message.revertToMessageId) {
                    // 更新 revert 状态
                    setRevertInfo(sessionId, {
                        messageID: message.revertToMessageId,
                        timestamp: Date.now(),
                    });
                    addSystemMessage("✅ 已撤销上一条消息，使用 /redo 可恢复");
                }
            }

            // 处理 sessionUnreverted 事件 (redo)
            if (message && message.type === "opencode.sessionUnreverted") {
                console.log("[ChatView] 处理会话重做:", message);
                const sessionId = message.sessionId || currentSessionId;
                if (message.error) {
                    console.error("[ChatView] 重做失败:", message.error);
                    addSystemMessage(`⚠️ 重做失败: ${message.error}`);
                } else if (sessionId) {
                    // 清除 revert 状态
                    setRevertInfo(sessionId, undefined);
                    addSystemMessage("✅ 已重做上一条消息");
                }
            }

            // 处理 mcpConnected 事件
            if (message && message.type === "opencode.mcpConnected") {
                console.log("[ChatView] 处理 MCP 连接:", message);
                if (!message.error) {
                    // 更新 MCP store 中的服务器状态
                    const { setServerStatus } = useOpenCodeMCPStore.getState();
                    setServerStatus(message.name, "connected");
                }
            }

            // 处理 mcpDisconnected 事件
            if (message && message.type === "opencode.mcpDisconnected") {
                console.log("[ChatView] 处理 MCP 断开:", message);
                if (!message.error) {
                    const { setServerStatus } = useOpenCodeMCPStore.getState();
                    setServerStatus(message.name, "disconnected");
                }
            }

            // 处理 commandExecuted 事件（仅错误情况）
            if (message && message.type === "opencode.commandExecuted") {
                console.log("[ChatView] 处理命令执行:", message);
                if (message.error) {
                    console.error("[ChatView] 命令执行失败:", message.error);
                    addSystemMessage(`⚠️ 命令执行失败: ${message.error}`);
                }
                // 成功时不显示消息，命令的实际效果会通过 SSE 事件流反映在对话中
            }

            // 处理 questionAsked 事件
            if (message && message.type === "opencode.questionAsked") {
                console.log("[ChatView] 处理 questionAsked:", message.data);
                // data 是 QuestionRequest 对象，包含 id, tool.callID, questions 等
                const questionRequest = message.data;
                if (questionRequest?.id && questionRequest?.tool?.callID) {
                    // 存储 callID -> requestID 的映射
                    setQuestionRequest(questionRequest.tool.callID, questionRequest.id);
                    console.log("[ChatView] 存储问题映射:", {
                        callId: questionRequest.tool.callID,
                        requestId: questionRequest.id,
                    });
                    // 添加到待处理问题列表
                    addPendingQuestion({
                        id: questionRequest.id,
                        questions: questionRequest.questions || [],
                        toolCallId: questionRequest.tool.callID,
                    });
                }
            }

            // 处理消息删除事件（SSE 服务器确认删除成功）
            if (message && message.type === "opencode.messageRemoved") {
                console.log("[ChatView] 处理 messageRemoved:", message);
                const { sessionId, messageID } = message;
                if (sessionId && messageID) {
                    deleteMessage(sessionId, messageID);
                    // 删除成功，清除备份
                    deleteBackupRef.current.delete(`${sessionId}:${messageID}`);
                }
            }

            // 处理消息删除失败事件（后端返回错误）
            if (message && message.type === "opencode.messageDeleted" && (message as any).error) {
                console.log("[ChatView] 处理 messageDeleted 错误:", message);
                const { sessionId, messageId } = message as any;
                const backup = deleteBackupRef.current.get(`${sessionId}:${messageId}`);
                if (backup && backup.type === "message") {
                    console.log("[ChatView] 恢复已删除的消息:", backup.data.id);
                    restoreMessage(sessionId, backup.data);
                    deleteBackupRef.current.delete(`${sessionId}:${messageId}`);
                }
            }

            // 处理消息部分删除事件（SSE 服务器确认删除成功）
            if (message && message.type === "opencode.messagePartRemoved") {
                console.log("[ChatView] 处理 messagePartRemoved:", message);
                const { sessionId, messageID, partID } = message;
                if (sessionId && messageID && partID) {
                    deleteMessagePart(sessionId, messageID, partID);
                    // 删除成功，清除备份
                    deleteBackupRef.current.delete(`${sessionId}:${messageID}:${partID}`);
                }
            }

            // 处理消息部分删除失败事件（后端返回错误）
            if (message && message.type === "opencode.messagePartDeleted" && (message as any).error) {
                console.log("[ChatView] 处理 messagePartDeleted 错误:", message);
                const { sessionId, messageId, partId } = message as any;
                const backup = deleteBackupRef.current.get(`${sessionId}:${messageId}:${partId}`);
                if (backup && backup.type === "part") {
                    console.log("[ChatView] 恢复已删除的消息部分:", backup.data?.id);
                    restoreMessagePart(sessionId, messageId, backup.data);
                    deleteBackupRef.current.delete(`${sessionId}:${messageId}:${partId}`);
                }
            }

            // 处理 Team 模式服务器重启事件
            // 标记 team 切换进行中，阻止 useEffect 在 server 重启期间发送空请求
            if (message && message.type === "opencode.teamModeServerRestarted") {
                console.log("[ChatView] 处理 teamModeServerRestarted: 标记切换中，等待 teamModeReady");
                teamModeTransitionRef.current = true;
                hasRequestedToolbarDataRef.current = true; // 阻止 useEffect

                // 清空本地 skills 状态（skills 与 team 强相关）
                setSkills([]);
            }

            // 处理 Team 模式就绪事件：使用后端已确认的就绪数据填充工具栏
            // 这个事件在 server 重启完成且 API 就绪后发射，数据是有效的
            if (message && message.type === "opencode.teamModeReady") {
                console.log("[ChatView] 处理 teamModeReady: agents =", message.agents?.length || 0);

                setAgents(message.agents || []);
                setConfigData(message.config || null);
                setVcsData(message.vcs || null);
                setSkills(message.skills || []);

                // 如果后端已预取 providers，直接使用，避免二次请求的竞态
                if (message.providers && message.providers.providers && message.providers.providers.length > 0) {
                    console.log("[ChatView] teamModeReady 携带 providers:", message.providers.providers.length);
                    setProviders({
                        providers: message.providers.providers,
                        defaults: message.providers.defaults || {},
                    });
                } else {
                    // providers 为空时才回退到单独请求
                    console.log("[ChatView] teamModeReady 无 providers，发送 getProviders 请求");
                    if (typeof window !== "undefined" && (window as any).vscode) {
                        (window as any).vscode.postMessage({
                            type: "opencode.getProviders",
                        });
                    }
                }

                // 标记 team 切换完成，允许后续正常的工具栏请求
                hasRequestedToolbarDataRef.current = true;
                teamModeTransitionRef.current = false;
            }

            // 处理 Team 启动成功事件：将后端创建的 sessionId 同步到 store。
            // R4.5 M3-2：同时把 teamName 写到 session.teamName 字段，teamModeState 靠派生自动更新。
            // 这替代了旧的 `setTeamModeState` 直接写。
            if (message && message.type === "teamStarted" && (message as any).ok) {
                const sessionId = (message as any).sessionId as string | undefined;
                const teamName = (message as any).teamName as string | undefined;
                const versionChannel = (message as any).versionChannel as
                    | "stable"
                    | "latest"
                    | "user"
                    | undefined;
                console.log("[ChatView] 处理 teamStarted: sessionId =", sessionId, "teamName =", teamName);
                if (sessionId) {
                    setCurrentSessionId(sessionId);
                    navToChat(); // P1: 底部 Teams 按钮启动后导航到聊天界面
                    setIsCreatingNewChat(false);
                    setIsLoading(false);
                    setConnectionError(null);
                    // 关键修复：team 切换成功，重置 switching 状态，防止超时显示"切换失败"
                    resetSwitchingState();
                    console.log("[ChatView] teamStarted: currentSessionId 已设为", sessionId);
                    // R4.5 M3-2：把 teamName/versionChannel 写进 session 对象，teamModeState 自动派生
                    if (teamName) {
                        updateSession(sessionId, {
                            teamName,
                            versionChannel: versionChannel ?? "stable",
                        });
                    }
                    // P3: 显示初始 prompt 为用户消息
                    const initialPrompt = (message as any).initialPrompt as string | undefined;
                    if (initialPrompt && initialPrompt.trim()) {
                        addMessage(sessionId, {
                            id: `user-init-${sessionId}`,
                            sessionId,
                            role: "user",
                            parts: [{ id: `part-init-${sessionId}`, type: OpenCodePartType.TEXT, text: initialPrompt.trim() } as OpenCodeTextPart],
                            timestamp: Date.now(),
                            status: "completed",
                        });
                    }
                }
            }

            // R4.5 M3-2：extension 推 sessionBindingChanged 时把 teamName 写入 session 对象
            // （teamModeState 派生自 session.teamName）
            if (message && message.type === "sessionBindingChanged") {
                const sessionId = (message as any).sessionId as string | undefined;
                const teamName = (message as any).teamName as string | undefined;
                const versionChannel = (message as any).versionChannel as
                    | "stable"
                    | "latest"
                    | "user"
                    | undefined;
                const sessionDirectory = (message as any).sessionDirectory as
                    | string
                    | undefined;
                if (sessionId) {
                    updateSession(sessionId, {
                        teamName,
                        versionChannel: versionChannel ?? "stable",
                        ...(sessionDirectory ? { sessionDirectory } : {}),
                    });
                }
            }

            // 退出 team：清除 session 的 teamName，teamModeState 自动派生为 false
            if (message && message.type === "teamExited" && !(message as any).error) {
                if (currentSessionId) {
                    updateSession(currentSessionId, {
                        teamName: undefined,
                        versionChannel: undefined,
                    });
                }
            }
        };
    }, [
        directory,
        addSession,
        setCurrentSessionId,
        updateSession,
        handlePartUpdate,
        handleMessageComplete,
        handleSessionIdle,
        setProviders,
        setQuestionRequest,
        setConfigData,
        setVcsData,
        setAgents,
        addSystemMessage,
        currentSessionId,
        setRevertInfo,
        setPendingSession,
        pendingSendMessageRef,
        isCreatingSessionRef,
        handleSendMessageRef,
        setSessionMessages,
        updateSessionStatuses,
        setConnectionStatus,
        setServerCommands,
        setSkills,
        setConnectionError,
        setIsLoading,
        setIsStepActive,
        stepFinishTimeoutRef,
        smartScrollToBottom,
        scrollToBottom,
        addPendingQuestion,
        connectionStatus,
        setSelectedModel,
        deleteMessage,
        deleteMessagePart,
        restoreMessage,
        restoreMessagePart,
    ]);

    // 只在组件挂载时注册一次消息监听器（使用 ref 获取最新的处理器）
    useEffect(() => {
        const handleWindowMessage = (event: MessageEvent) => {
            // handleMessageRef 永远不为 null（初始化时已设置默认函数）
            handleMessageRef.current(event);
        };

        console.log("[ChatView] 注册消息监听器 (stable - 只注册一次)");
        window.addEventListener("message", handleWindowMessage);
        return () => {
            console.log("[ChatView] 移除消息监听器 (stable)");
            window.removeEventListener("message", handleWindowMessage);
        };
    }, []); // 空依赖数组 - 只在挂载时执行一次

    // 组件卸载时清理超时计时器和 delta 批处理器
    useEffect(() => {
        return () => {
            if (stepFinishTimeoutRef.current) {
                clearTimeout(stepFinishTimeoutRef.current);
            }
            if (generationTimeoutRef.current) {
                clearTimeout(generationTimeoutRef.current);
            }
            resetGlobalDeltaBatcher();
        };
    }, []);

    // 获取当前会话（per-session 订阅，仅当前 session 变更时重渲染）
    const session = useOpenCodeStore(
        useShallow((state) => {
            const sid = state.activeTabId ?? state.currentSessionId;
            if (!sid) return null;
            return state.sessions.get(sid) ?? null;
        }),
    );

    // 合并 store.messages + streaming buffer（非 current session 的 delta 缓存）
    // 使用 displayMessages（已过滤 status=queued）作为基础
    const messages = useMemo(() => {
        if (!activeSessionId || _streamingVersion === 0) return displayMessages;
        const buffered = getStreamingPartsForSession(activeSessionId);
        const msgIds = Object.keys(buffered);
        if (msgIds.length === 0) return displayMessages;

        const result = [...displayMessages];
        const existingIds = new Set(result.map((m) => m.id));
        for (const messageId of msgIds) {
            const overlayParts = Object.values(buffered[messageId]);
            if (existingIds.has(messageId)) {
                const idx = result.findIndex((m) => m.id === messageId);
                if (idx < 0) continue;
                const baseParts = result[idx].parts as Array<{ id: string }>;
                const overlayMap = new Map(overlayParts.map((p) => [p.id, p]));
                const merged = baseParts.map((p) => {
                    const o = overlayMap.get(p.id);
                    if (!o) return p;
                    if ((p as any).type === OpenCodePartType.TEXT || (o as any)?.type === OpenCodePartType.TEXT) {
                        const storeLen = ((p as any)?.text as string)?.length ?? 0;
                        const bufLen = ((o as any)?.text as string)?.length ?? 0;
                    }
                    return o;
                });
                const baseIds = new Set(baseParts.map((p) => p.id));
                for (const p of overlayParts) { if (!baseIds.has(p.id)) merged.push(p as any); }
                result[idx] = { ...result[idx], parts: merged as OpenCodeMessage["parts"] };
            } else {
                result.push({
                    id: messageId, role: "assistant", parts: overlayParts as any,
                    timestamp: Date.now(), sessionId: (overlayParts[0] as any)?.sessionID ?? "",
                    status: "streaming",
                });
            }
        }
        return result;
    }, [displayMessages, _streamingVersion, activeSessionId]);

    // 流式渲染策略：
    //   - ChatTurn 已通过 React.memo + areEqual 跳过非流式消息的重复渲染
    //   - 流式 tick 期间仅当前生成中的消息会重渲染，主线程不阻塞
    //   - useTransition 将流式状态更新标记为低优先级，用户点击按钮时 React 可中断渲染
    const [, startTransition] = useTransition();

    // 直接使用 messages（不再使用 useDeferredValue），流式内容实时显示
    // ========== 分批渲染状态 ==========
    const [visibleCount, setVisibleCount] = useState(10);
    const lastSessionIdRef = useRef<string | null>(null);
    const isInitialScrollingRef = useRef(false);

    const calculateInitialVisibleCount = useCallback(() => {
        const container = messagesContainerRef.current;
        if (!container) return 10;
        const containerHeight = container.clientHeight;
        const averageMessageHeight = 80;
        const count = Math.ceil(containerHeight / averageMessageHeight) + 2;
        return Math.max(count, 5);
    }, []);

    useEffect(() => {
        if (activeSessionId !== lastSessionIdRef.current) {
            lastSessionIdRef.current = activeSessionId;
            const initialCount = calculateInitialVisibleCount();
            setVisibleCount(initialCount);
            isInitialScrollingRef.current = true;
            console.log("[ChatView] 会话切换，重置可见数量:", initialCount);
        }
    }, [activeSessionId, calculateInitialVisibleCount]);

    // 将扁平消息列表分组为 turn（palot: groupMessagesIntoTurns）
    const turns = useMemo(() => {
        const result: { id: string; userMessage: OpenCodeMessage; assistantMessages: OpenCodeMessage[] }[] = [];
        for (let i = 0; i < messages.length; i++) {
            const msg = messages[i];
            if (msg.role !== "user") continue;
            const assistants: OpenCodeMessage[] = [];
            for (let j = i + 1; j < messages.length; j++) {
                if (messages[j].role === "user") break;
                if (messages[j].role === "assistant") {
                    assistants.push(messages[j]);
                }
            }
            result.push({ id: msg.id, userMessage: msg, assistantMessages: assistants });
        }
        return result;
    }, [messages]);

    const visibleTurns = useMemo(() => {
        if (turns.length <= visibleCount) {
            return turns;
        }
        return turns.slice(-visibleCount);
    }, [turns, visibleCount]);

    const visibleMessages = useMemo(() => {
        if (messages.length <= visibleCount) {
            return messages;
        }
        return messages.slice(-visibleCount);
    }, [messages, visibleCount]);

    const hasMoreMessages = messages.length > visibleCount;

    const loadMoreMessages = useCallback(() => {
        if (!hasMoreMessages) return;
        setVisibleCount(prev => Math.min(prev + 10, messages.length));
        console.log("[ChatView] 加载更多旧消息，当前可见:", Math.min(visibleCount + 10, messages.length));
    }, [hasMoreMessages, messages.length, visibleCount]);

    const handleScroll = useCallback(() => {
        if (!messagesContainerRef.current) return;

        const { scrollTop, scrollHeight, clientHeight } = messagesContainerRef.current;
        const atBottom = scrollHeight - scrollTop - clientHeight < 100;

        isAtBottomRef.current = atBottom;
        setIsAtBottom(atBottom);

        if (scrollTop < 50 && hasMoreMessages) {
            console.log("[ChatView] 滚动到顶部，加载更多本地消息");
            scrollPositionBeforePrependRef.current = scrollHeight;
            loadMoreMessages();
        }

        const pagination = messagesPagination;
        const hasEarlier = pagination?.hasEarlier ?? false;
        const isLoadingEarlier = pagination?.isLoadingEarlier ?? false;

        if (scrollTop < 50 && !hasMoreMessages && hasEarlier && !isLoadingEarlier && activeSessionId) {
            console.log("[ChatView] 本地消息已全部显示，从后端加载更早消息");
            scrollPositionBeforePrependRef.current = scrollHeight;
            setMessagesPagination(activeSessionId, true, true);
            (window as any).vscode?.postMessage({
                type: "opencode.getSessionMessages",
                sessionId: activeSessionId,
                limit: 30,
                prepend: true,
            });
        }
    }, [activeSessionId, messagesPagination, setMessagesPagination, hasMoreMessages, loadMoreMessages]);

    // 检查会话状态
    const showLoading =
        (isLoading || (session?.status === OpenCodeSessionStatus.RUNNING && messages.length === 0)) &&
        messages.length === 0;
    const showError = error !== null;
    const showConnectionError = connectionError !== null;
    const hasMessages = messages.length > 0;

    // 一旦消息到达立即退出 loading 状态，让聊天区域可见
    // 防止 isLoading 卡在 true 导致整个生成期间只显示 spinner
    useEffect(() => {
        if (hasMessages && isLoading) {
            setIsLoading(false);
        }
    }, [hasMessages, isLoading]);

    // manualShowHome: 用户主动点"能力中心"进入首页
    const [manualShowHome, setManualShowHome] = React.useState(false);
    // forceChat: 用户主动点"查看会话/启动任务"，强制显示会话区（覆盖 !hasMessages 的默认首页逻辑）
    const [forceChat, setForceChat] = React.useState(false);

    const navToHome = React.useCallback(() => {
        setManualShowHome(true);
        setForceChat(false);
    }, []);
    // 导航到会话视图（即使尚无消息也立即生效）
    const navToChat = React.useCallback(() => {
        setManualShowHome(false);
        setForceChat(true);
    }, []);

    // ========== Tab 管理回调 ==========
    /**
     * 切换激活 tab —— R4.5 M3-2 三阶段 UX 实现。
     *
     * 阶段 A（0-200ms）：前端立即切 activeTabId + 消息列表 + 输入框 focus。
     *   团队指示依赖 session.teamName，会从骨架态过渡到实值（由 session 信息派生，
     *   teamStarted/sessionBindingChanged 事件到达时自动刷新）。
     *
     * 阶段 B/C（2s+/5s+/10s+）：渲染 SwitchingStatusBar 兜底反馈。
     *   若同 team 切 tab：extension 侧 handleSwitchSession 会 sub-10ms 回推 bindingChanged，
     *   三阶段 UX 不会触发（phase 保持 idle）。
     *
     * 连点保护：_switchSeq + AbortController 保证只有最后一次点击生效。
     */
    const handleTabClick = useCallback(
        (sessionId: string) => {
            // 1. 终止前一次进行中的 switch
            switchAbortRef.current?.abort();
            switchAbortRef.current = new AbortController();
            const mySeq = ++switchSeqRef.current;
            const signal = switchAbortRef.current.signal;

            // 2. 阶段 A：立即切前端（store 同步更新 activeTabId + currentSessionId）
            setActiveTabId(sessionId);
            // 离开首页，显示目标 tab 的聊天记录
            setManualShowHome(false);
            setForceChat(true);
            // 切到已有 tab 时，清除 isCreatingNewChat，允许加载历史消息
            setIsCreatingNewChat(false);

            // 3. 读取目标 session 的 teamName（从 store 快照；可能 undefined，因为 binding 还未推）
            const storeSnapshot = useOpenCodeStore.getState();
            const targetSession = storeSnapshot.sessions.get(sessionId);
            const targetTeamName = targetSession?.teamName;

            // 4. 清除上一次的阶段升级定时器
            clearSwitchingTimers();

            // 5. 启动 switching 进入阶段 B（不渲染 SwitchingStatusBar，仅内部计时）
            const startedAt = Date.now();
            setSwitchingState({
                phase: "switching",
                targetSessionId: sessionId,
                targetTeamName,
                startedAt,
                errorReason: undefined,
            });

            // 6. 注册三级降级定时器（C-neutral 2s / C-amber 5s / C-error 10s）
            const scheduleTimer = (delay: number, nextPhase: SwitchingPhase) => {
                const timer = setTimeout(() => {
                    if (signal.aborted || switchSeqRef.current !== mySeq) return;
                    setSwitchingState((prev) =>
                        prev.targetSessionId === sessionId
                            ? { ...prev, phase: nextPhase }
                            : prev,
                    );
                }, delay);
                switchingTimersRef.current.push(timer);
            };
            scheduleTimer(2000, "C-neutral");
            scheduleTimer(5000, "C-amber");
            scheduleTimer(10000, "C-error");

            // 7. 发送 switchSession postMessage（附 HMAC 签名，R4.5 M3-6 §3.7）
            if (typeof window !== "undefined" && (window as any).vscode) {
                const ts = Date.now();
                (async () => {
                    const { hasSessionHmacKey, signSessionSwitchClient } = await import(
                        "../../utils/sessionHmacClient"
                    );
                    let hmac = "";
                    if (hasSessionHmacKey()) {
                        try {
                            hmac = await signSessionSwitchClient(sessionId, ts);
                        } catch (err) {
                            console.warn(
                                "[ChatView] signSessionSwitch 失败，降级为无 hmac 发送",
                                err,
                            );
                        }
                    } else {
                        console.warn(
                            "[ChatView] HMAC key 尚未握手，switchSession 发送时无签名（M3 灰度兼容）",
                        );
                    }
                    // 若连点时被 abort（switchSeq 递增），则不再发送过期请求
                    if (switchSeqRef.current !== mySeq) return;
                    (window as any).vscode.postMessage({
                        type: "switchSession",
                        sessionId,
                        timestamp: ts,
                        hmac,
                        seq: mySeq,
                    });
                })();
            }
        },
        [setActiveTabId, clearSwitchingTimers, setManualShowHome, setForceChat, setIsCreatingNewChat],
    );

    /** 关闭 tab（不 kill server 端，仅从 UI 移除） */
    const handleTabClose = useCallback(
        (sessionId: string) => {
            console.log("[ChatView] 关闭 tab:", sessionId);
            // 标记正在关闭，防止 useEffect 自动恢复
            isClosingTabRef.current.add(sessionId);
            setTimeout(() => {
                isClosingTabRef.current.delete(sessionId);
            }, 500); // 500ms 后清除标记

            // 清除该 tab 的 pending 状态（权限/问题）
            const state = useOpenCodeStore.getState();
            // 关键修复：如果关闭的是最后一个 tab，使用原子操作（一次 set() 完成）
            if (state.openTabs.length === 1 && state.openTabs[0] === sessionId) {
                closeLastTab();
                // 参照 palot：SDK session.delete 优雅停止，无 MessageAbortedError
                if (typeof window !== "undefined" && (window as any).vscode) {
                    (window as any).vscode.postMessage({
                        type: "opencode.deleteSession",
                        sessionId,
                    });
                }
                // 一次性设置所有 UI 状态，避免多个 setState 触发多次重渲染
                setManualShowHome(true);
                setForceChat(false);
                return;
            }
            // 如果关闭的是当前激活 tab，切到最后一个
            removeOpenTab(sessionId);
            // 参照 palot：SDK session.delete 优雅停止，无 MessageAbortedError
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "opencode.deleteSession",
                    sessionId,
                });
            }
            // 清理该 session 的 streaming buffer 残留
            clearStreamingPartsForSession(sessionId);
            // 清理该 session 的草稿
            clearDraft(sessionId);
            // 如果 activeTabId 被清空了（没有 tab 了），切回 Home
            const newState = useOpenCodeStore.getState();
            if (!newState.activeTabId && !newState.currentSessionId) {
                // 清除 currentSessionId，防止自动恢复
                setCurrentSessionId(null);
                setActiveTabId(null);
                setManualShowHome(true);
                setForceChat(false);
            } else if (newState.activeTabId === sessionId || newState.currentSessionId === sessionId) {
                // 关闭的正是当前活跃的 tab，需要切到另一个
                setCurrentSessionId(newState.activeTabId || newState.openTabs[newState.openTabs.length - 1] || null);
            }
        },
        [removeOpenTab, setCurrentSessionId, setActiveTabId, clearDraft],
    );

    /** 新建 session tab */
    const handleNewTab = useCallback(() => {
        console.log("[ChatView] 新建 session tab");
        // 标记正在创建新会话，防止 useEffect 自动选择最近会话
        setIsCreatingNewChat(true);
        // 标记已请求过 session，阻止初始化 useEffect 重复请求
        setHasRequestedSession(true);
        // 清除当前会话 ID，让用户点击发送时自动创建新 session
        setCurrentSessionId(null);
        setActiveTabId(null);
        // 清空消息，显示 Home
        setManualShowHome(true);
        setForceChat(false);
    }, [setIsCreatingNewChat, setCurrentSessionId, setActiveTabId, setHasRequestedSession]);

    /** 软告警阈值 */
    const tabLimitWarning = openTabs.length > 10;

    /** R4.5 M3-2：切 tab 取消按钮 —— 通知扩展侧中止切换，隐藏 SwitchingStatusBar */
    const handleSwitchCancel = useCallback(() => {
        const target = switchingState.targetSessionId;
        const seq = switchSeqRef.current;
        resetSwitchingState();
        if (target && typeof window !== "undefined" && (window as any).vscode) {
            (window as any).vscode.postMessage({
                type: "abortSwitchSession",
                sessionId: target,
                seq,
            });
        }
    }, [resetSwitchingState, switchingState.targetSessionId]);

    /** R4.5 M3-2：切 tab 重试 —— 重发 switchSession */
    const handleSwitchRetry = useCallback(() => {
        const target = switchingState.targetSessionId;
        if (!target) return;
        handleTabClick(target);
    }, [switchingState.targetSessionId, handleTabClick]);

    /** R4.5 M3-2：收到 extension 侧 sessionBindingChanged/teamSwitchFailed 时重置 switching 状态 */
    useEffect(() => {
        const onMessage = (event: MessageEvent) => {
            const msg = event.data;
            if (!msg || typeof msg !== "object") return;

            if (msg.type === "sessionBindingChanged") {
                // 仅当是本次 switching 的目标 session 才 reset
                if (
                    switchingState.targetSessionId &&
                    msg.sessionId === switchingState.targetSessionId
                ) {
                    resetSwitchingState();
                }
            } else if (msg.type === "teamSwitchFailed") {
                if (msg.sessionId === switchingState.targetSessionId) {
                    clearSwitchingTimers();
                    setSwitchingState((prev) => ({
                        ...prev,
                        phase: "C-error",
                        errorReason: typeof msg.reason === "string" ? msg.reason : undefined,
                    }));
                }
            } else if (msg.type === "teamSwitchProgress") {
                // 进度事件（预留给 determinate 进度条用；M3-4 会消费）
            }
        };
        window.addEventListener("message", onMessage);
        return () => window.removeEventListener("message", onMessage);
    }, [
        switchingState.targetSessionId,
        resetSwitchingState,
        clearSwitchingTimers,
    ]);

    /** 当 activeTabId 变化时清除 switching 状态（用户切到其他 tab）。
     *  防止用户离开当前 tab 后 switching 状态永远不清除。 */
    useEffect(() => {
        if (switchingState.phase !== "idle" && switchingState.phase !== "switching") {
            resetSwitchingState();
        }
    }, [activeTabId]);

    /** 组件卸载时清理 switching 定时器/AbortController */
    useEffect(() => {
        return () => {
            clearSwitchingTimers();
            switchAbortRef.current?.abort();
        };
    }, [clearSwitchingTimers]);

    /** 当有新 session 时，自动添加到 open tabs。
     *  防御性检查，防止与 removeOpenTab 清 currentSessionId 竞争。 */
    useEffect(() => {
        // 关键修复：防止自动恢复用户已关闭的 tab
        if (currentSessionId && isClosingTabRef.current.has(currentSessionId)) return;
        if (currentSessionId && !openTabs.includes(currentSessionId)) {
            addOpenTab(currentSessionId);
            setActiveTabId(currentSessionId);
        }
    }, [currentSessionId, openTabs, addOpenTab, setActiveTabId]);

    // Skill invocation: add optimistic user message before SSE messages arrive.
    // Uses the skill's title + icon from the backend response to render a
    // human-readable prompt (not the raw /skill-invoke protocol format).
    useEffect(() => {
        const onMessage = (event: MessageEvent) => {
            const msg = event.data;
            if (!msg || typeof msg !== "object" || msg.type !== "skillInvoked") return;
            if (!msg.ok || !msg.sessionId || !msg.skillName) return;

            const sessionId: string = msg.sessionId;
            const skillName: string = msg.skillName;
            const args: Record<string, unknown> = msg.args ?? {};

            // Human-readable prompt
            const skillTitle = (msg.lastSkill as { skillTitle?: string } | undefined)?.skillTitle ?? skillName;
            const skillIcon = (msg.lastSkill as { skillIcon?: string } | undefined)?.skillIcon ?? "🧩";

            // Format args as a clean list, skipping empty / default values
            const argLines: string[] = [];
            for (const [key, value] of Object.entries(args)) {
                if (value === "" || value === null || value === undefined) continue;
                argLines.push(`- **${key}**: \`${value}\``);
            }

            const promptText = argLines.length > 0
                ? `${skillIcon} 启动 Skill：${skillTitle}\n\n${argLines.join("\n")}`
                : `${skillIcon} 启动 Skill：${skillTitle}`;

            const userMessageId = `user-msg-${Date.now()}`;
            const userMessage: OpenCodeMessage = {
                id: userMessageId,
                sessionId,
                role: "user",
                parts: [{
                    id: `${userMessageId}-part`,
                    type: OpenCodePartType.TEXT,
                    text: promptText,
                } as OpenCodeTextPart],
                timestamp: Date.now(),
                status: "completed",
            };
            console.log("[ChatView] Skill invocation: adding optimistic user message:", skillName);
            addMessage(sessionId, userMessage);

            // Ensure session is current (in case sessionCreatedFromSSE hasn't fired yet)
            setCurrentSessionId(sessionId);
        };
        window.addEventListener("message", onMessage);
        return () => window.removeEventListener("message", onMessage);
    }, [addMessage, setCurrentSessionId]);

    const showHome = !forceChat && !showLoading && !showError && !showConnectionError && (!hasMessages || manualShowHome);
    // 当消息首次到来时自动清除 forceChat（消息已在，不再需要强制）
    const prevHasMessagesRef = React.useRef(hasMessages);
    React.useEffect(() => {
        if (!prevHasMessagesRef.current && hasMessages) {
            setManualShowHome(false);
            setForceChat(false);
        }
        prevHasMessagesRef.current = hasMessages;
    }, [hasMessages]);
    // 兼容旧逻辑用到的 showEmpty 名称
    const showEmpty = showHome;
    const hasSession = !!currentSessionId;
    const isSessionRunning = session?.status === OpenCodeSessionStatus.RUNNING;

    // 监听连接状态变化
    useEffect(() => {
        if (session) {
            onConnectionChange?.(session.status);
        }
    }, [session, onConnectionChange]);

    // 自动重连逻辑
    const reconnectAttemptsRef = useRef(0);
    const maxReconnectAttempts = 3;

    useEffect(() => {
        // 如果连接成功，标记为已连接过
        if (connectionStatus === OpenCodeConnectionStatus.CONNECTED) {
            hadConnectedRef.current = true;
            reconnectAttemptsRef.current = 0;
        }

        // 只有曾经连接成功过，现在断开或出错，才尝试重连
        // 初始状态的 DISCONNECTED 不触发重连
        if (
            hadConnectedRef.current && (
                connectionStatus === OpenCodeConnectionStatus.DISCONNECTED ||
                connectionStatus === OpenCodeConnectionStatus.ERROR
            )
        ) {
            // 连接断开时，重置请求状态，以便重连后能重新请求数据
            // 但如果处于 team 切换中，保持标志不变，等 teamModeReady 来填充数据
            if (!teamModeTransitionRef.current) {
                console.log("[ChatView] 连接断开，重置请求状态");
                hasRequestedToolbarDataRef.current = false;
                hasRequestedHistoryRef.current.clear();
            } else {
                console.log("[ChatView] 连接断开，但处于 team 切换中，保持请求标志");
            }

            if (reconnectAttemptsRef.current < maxReconnectAttempts) {
                const delay = Math.pow(2, reconnectAttemptsRef.current) * 1000; // 指数退避: 1s, 2s, 4s
                console.log(
                    `[ChatView] 连接断开，${delay}ms 后尝试自动重连 (尝试 ${reconnectAttemptsRef.current + 1}/${maxReconnectAttempts})`,
                );

                const timer = setTimeout(() => {
                    reconnectAttemptsRef.current++;
                    console.log("[ChatView] 发起重连请求（只连接，不创建会话）");
                    if (typeof window !== "undefined" && (window as any).vscode) {
                        (window as any).vscode.postMessage({
                            type: "opencode.reconnect",
                        });
                    }
                }, delay);

                return () => clearTimeout(timer);
            } else {
                console.log("[ChatView] 已达到最大重连次数，请手动刷新");
                setConnectionError("连接失败，请刷新页面重试");
            }
        }
    }, [connectionStatus]);

    // originalContent: 用户输入的原始内容（用于显示）
    // processedContent: 处理后的内容（包含文件内容，用于发送给 AI）
    // files: 附件列表（图片、PDF 等）
    const handleSendMessage = useCallback(
        async (
            originalContent: string,
            processedContent: string,
            files?: OpenCodeFileAttachment[],
        ) => {
            console.log("[ChatView] ===== handleSendMessage 被调用 =====");
            console.log("[ChatView] originalContent:", originalContent?.substring(0, 50));
            console.log("[ChatView] isSwitching:", isSwitching);

            // 如果正在切换模式，不处理
            if (isSwitching) {
                console.log("[ChatView] 正在切换模式，跳过发送");
                return;
            }

            // 使用 getState() 获取最新的 currentSessionId，避免闭包问题
            const latestSessionId = useOpenCodeStore.getState().currentSessionId;
            console.log("[ChatView] latestSessionId:", latestSessionId);

            // 新一轮对话开始，清除全局停止标记
            generationStoppedRef.current = false;

            // 如果没有 currentSessionId，先创建会话
            if (!latestSessionId) {
                // 检查是否已经在创建会话
                if (isCreatingSessionRef.current) {
                    console.log("[ChatView] 正在创建会话，跳过重复请求");
                    return;
                }

                console.log("[ChatView] 没有会话，先创建会话再发送消息");
                console.log("[ChatView] 设置 pendingSendMessageRef.current");
                // 保存待发送的消息
                pendingSendMessageRef.current = { originalContent, processedContent, files };
                isCreatingSessionRef.current = true;
                console.log("[ChatView] pendingSendMessageRef.current 已设置:", !!pendingSendMessageRef.current);

                // 发送创建会话请求
                if (typeof window !== "undefined" && (window as any).vscode) {
                    const activeWs = useOpenCodeStore.getState().activeWorkspaceUri;
                    (window as any).vscode.postMessage({
                        type: "opencode.connectAndCreateSession",
                        workspaceUri: activeWs ?? undefined,
                    });
                }
                return;
            }

            console.log("[ChatView] 有会话 ID，继续发送消息");
            // 使用 getState() 获取最新的 sessions
            const latestSessions = useOpenCodeStore.getState().sessions;

            // 检查会话是否正在运行
            const currentSession = latestSessions.get(latestSessionId);

            // 检查会话是否正在运行，决定消息初始状态
            const isSessionRunning = currentSession?.status === OpenCodeSessionStatus.RUNNING;
            const messageStatus: OpenCodeMessage['status'] = isSessionRunning ? 'queued' : 'completed';
            if (isSessionRunning) {
            }

            // 重置 isCreatingNewChat 状态（因为已经有会话了）
            if (isCreatingNewChat) {
                console.log("[ChatView] 重置 isCreatingNewChat 状态");
                setIsCreatingNewChat(false);
            }

            // 检查是否需要将临时会话添加到历史列表
            // 如果当前会话不在历史列表中，且有对应的 pendingSession，则添加到历史
            const sessionExists = latestSessions.has(latestSessionId);
            const pendingSession = getPendingSession();
            console.log("[ChatView] sessionExists:", sessionExists, "pendingSession:", !!pendingSession);

            if (!sessionExists && pendingSession && pendingSession.sessionId === latestSessionId) {
                console.log("[ChatView] 第一次发送消息，将会话添加到历史列表:", latestSessionId);
                addSession(pendingSession);
                setPendingSession(null);
            }

            // 自动根据首条用户消息生成会话标题（只对尚未有过用户消息的会话生效）
            if (!autoTitledSessionsRef.current.has(latestSessionId)) {
                autoTitledSessionsRef.current.add(latestSessionId);
                const session = latestSessions.get(latestSessionId);
                const currentTitle = session?.title ?? "";
                // 已知的 SDK/默认 fallback 标题
                const DEFAULT_TITLES = new Set(["", "Chat", "OpenCode Chat"]);
                // 只覆盖默认标题（SDK fallback、目录名等）
                const isDefaultTitle = DEFAULT_TITLES.has(currentTitle) ||
                    // 目录名特征：不含中文、不含空格、短
                    (!/[一-鿿]/.test(currentTitle) && !/\s/.test(currentTitle) && currentTitle.length <= 30);
                if (isDefaultTitle && originalContent.trim()) {
                    const firstLine = originalContent.trim().split(/\n/)[0].trim();
                    const maxLen = 12;
                    const autoTitle = firstLine.length > maxLen
                        ? firstLine.slice(0, maxLen) + "…"
                        : firstLine;
                    console.log("[ChatView] 自动设置会话标题:", autoTitle);
                    updateSession(latestSessionId, { title: autoTitle });
                    if (typeof window !== "undefined" && (window as any).vscode) {
                        (window as any).vscode.postMessage({
                            type: "opencode.renameSession",
                            sessionId: latestSessionId,
                            title: autoTitle,
                        });
                    }
                }
            }

            // 检测 slash 命令
            // 如果输入以 / 开头且没有附件，则作为命令处理
            const trimmedContent = originalContent.trim();
            if (trimmedContent.startsWith("/") && (!files || files.length === 0)) {
                const handled = await handleSlashCommand(trimmedContent);
                if (handled) {
                    return; // 命令已处理，不发送消息
                }
                // 如果命令未被识别，继续作为普通消息发送
            }

            // 清除之前的超时计时器
            if (stepFinishTimeoutRef.current) {
                clearTimeout(stepFinishTimeoutRef.current);
                stepFinishTimeoutRef.current = null;
            }

            // 清除之前的全局超时计时器
            if (generationTimeoutRef.current) {
                clearTimeout(generationTimeoutRef.current);
                generationTimeoutRef.current = null;
            }

            // 仅非排队消息才设置 loading 状态和超时（排队消息 session 已在运行中）
            if (!isSessionRunning) {
                setIsLoading(true);
                setSessionRunning(latestSessionId, true);
                setIsStepActive(false);
                setError(null);

                // 设置全局超时计时器：如果 2 分钟内没有收到 sessionIdle 事件，自动重置状态
                generationTimeoutRef.current = setTimeout(() => {
                    console.warn("[ChatView] ⚠️ 全局超时触发：2 分钟内未收到响应，自动重置生成状态");
                    const currentSId = useOpenCodeStore.getState().currentSessionId;
                    if (currentSId === latestSessionId) {
                        setSessionRunning(latestSessionId, false);
                        setIsLoading(false);
                        setIsStepActive(false);
                        // 添加系统消息提示用户
                        addSystemMessage("⚠️ 响应超时，可能是后端服务异常。已自动重置状态，请尝试重新发送消息。");
                    }
                }, GENERATION_TIMEOUT_MS);
            }

            // 生成临时的用户消息 ID
            const tempUserMessageId = `user-msg-${Date.now()}`;

            // 构建用户消息的 parts
            const userParts: any[] = [];

            // 添加文本 part（如果有内容）
            if (originalContent.trim()) {
                userParts.push({
                    id: `part-text-${tempUserMessageId}`,
                    type: OpenCodePartType.TEXT,
                    text: originalContent,
                } as OpenCodeTextPart);
            }

            if (files && files.length > 0) {
                files.forEach((file, index) => {
                    // 判断是否为图片类型
                    const isImage = file.mediaType?.startsWith("image/");
                    userParts.push({
                        id: `part-file-${tempUserMessageId}-${index}`,
                        type: isImage ? OpenCodePartType.IMAGE : OpenCodePartType.FILE,
                        url: file.url,
                        mime: file.mediaType || "application/octet-stream", // FilePart 期望 mime 字段
                        filename: file.filename,
                    });
                });
                console.log("[ChatView] 添加了", files.length, "个附件 parts");
            }

            // 立即添加用户消息到 store（乐观更新）- 使用原始内容和附件显示
            const userMessage: OpenCodeMessage = {
                id: tempUserMessageId,
                sessionId: latestSessionId,
                role: "user",
                parts: userParts,
                timestamp: Date.now(),
                status: messageStatus,
            };
            addMessage(latestSessionId, userMessage);

            // 不再预先创建空的 assistant 消息
            // 等到收到实际内容后再由消息处理逻辑创建消息
            // 这样可以避免显示空的气泡，而是显示"正在执行"的指示器

            // 滚动到底部
            setTimeout(() => scrollToBottom(), 0);

            try {
                // 使用 getState() 获取最新的模型、Agent 和变体，避免闭包问题
                const state = useOpenCodeStore.getState();
                const sid = activeSessionId;
                const latestModel = sid
                    ? (state._selectedModelBySession.get(sid) ?? state._globalSelectedModel ?? null)
                    : (state._globalSelectedModel ?? null);
                const latestAgent = sid
                    ? (state._selectedAgentBySession.get(sid) ?? state._globalSelectedAgent ?? null)
                    : (state._globalSelectedAgent ?? null);
                const latestVariant = sid
                    ? (state._selectedVariantBySession.get(sid) ?? state._globalSelectedVariant ?? null)
                    : (state._globalSelectedVariant ?? null);

                console.log("[ChatView] 发送消息时使用的模型:", latestModel);
                console.log("[ChatView] 发送消息时使用的 Agent:", latestAgent);
                console.log("[ChatView] 发送消息时使用的变体:", latestVariant);

                // 排队消息不立即发送，等 sessionIdle 后再发
                // （OpenCode promptAsync 在 session RUNNING 时不排队，消息会丢失）
                if (!isSessionRunning) {
                    if (typeof window !== "undefined" && (window as any).vscode) {
                        const msg = {
                            type: "opencode.sendMessage" as const,
                            sessionId: latestSessionId,
                            content: processedContent,
                            files: files,
                            tempMessageId: tempUserMessageId,
                            model: latestModel,
                            agent: latestAgent,
                            variant: latestVariant,
                        };
                        console.log("[ChatView] 准备发送 opencode.sendMessage:", {
                            sessionId: latestSessionId?.slice(0, 16),
                            content: processedContent?.slice(0, 50),
                            hasModel: !!latestModel,
                            hasFiles: !!(files?.length),
                            hasVSCode: !!(window as any).vscode,
                            vscodeType: typeof (window as any).vscode?.postMessage,
                        });
                        try {
                            (window as any).vscode.postMessage(msg);
                            console.log("[ChatView] opencode.sendMessage 已调用 postMessage");
                        } catch (err) {
                            console.error("[ChatView] opencode.sendMessage postMessage 异常:", err);
                        }
                        clearDraft(latestSessionId);
                    }
                } else {
                    console.log("[DEBUG] queue-refactor: session RUNNING, 消息仅标记 queued 不发送, 等 sessionIdle 时发");
                }
            } catch (err) {
                // 发送失败时清除超时计时器并重置状态
                if (generationTimeoutRef.current) {
                    clearTimeout(generationTimeoutRef.current);
                    generationTimeoutRef.current = null;
                }
                setSessionRunning(latestSessionId, false);
                setError(err instanceof Error ? err.message : String(err));
            } finally {
                setIsLoading(false);
            }
        },
        [isSwitching, addMessage, scrollToBottom, getPendingSession, setPendingSession, clearDraft],
    );

    /**
     * 立即发送排队消息：abort 当前 session + 重新发送
     * 点击排队消息触发，将 abort + send 请求发给扩展层处理
     */
    const handleSendNow = useCallback((msgId: string, originalContent: string, processedContent: string, files?: OpenCodeFileAttachment[]) => {
        console.log("[DEBUG] queue-refactor: handleSendNow, msgId:", msgId);
        if (!currentSessionId) return;

        const state = useOpenCodeStore.getState();

        // 1. 从 messages 中移除 queued 消息
        const msgs = state.messages.get(currentSessionId) || [];
        state.messages.set(currentSessionId, msgs.filter(m => m.id !== msgId));

        // 2. 创建新的用户消息（status='completed'）让它出现在对话流中
        const newTempId = `user-msg-${Date.now()}`;
        const userParts: any[] = [];
        if (originalContent.trim()) {
            userParts.push({
                id: `part-text-${newTempId}`,
                type: OpenCodePartType.TEXT,
                text: originalContent,
            });
        }
        const userMessage: OpenCodeMessage = {
            id: newTempId,
            sessionId: currentSessionId,
            role: "user",
            parts: userParts,
            timestamp: Date.now(),
            status: "completed",
        };
        state.addMessage(currentSessionId, userMessage);
        console.log("[DEBUG] queue-refactor: 已添加新用户消息到对话流, newTempId:", newTempId);

        // 3. 发到扩展层执行 abort + re-send
        if (typeof window !== "undefined" && (window as any).vscode) {
            (window as any).vscode.postMessage({
                type: "opencode.sendNow",
                sessionId: currentSessionId,
                tempMessageId: newTempId,
                content: processedContent,
                files,
            });
            console.log("[DEBUG] queue-refactor: sendNow postMessage 已发送, sessionId:", currentSessionId);
        }
    }, [currentSessionId]);

    // 立即更新 handleSendMessageRef，确保 ref 始终指向最新的 handleSendMessage
    // 使用 layoutEffect 确保在 DOM 更新后同步执行，比 useEffect 更早
    useLayoutEffect(() => {
        handleSendMessageRef.current = handleSendMessage;
        console.log("[ChatView] handleSendMessageRef.current 已更新");
    }, [handleSendMessage]);

    // 处理 slash 命令（使用 activeTabId 支持多 tab）
    const handleSlashCommand = useCallback(
        async (text: string): Promise<boolean> => {
            const state = useOpenCodeStore.getState();
            const latestSessionId = state.activeTabId || state.currentSessionId;
            if (!latestSessionId || !text.trim().startsWith("/")) {
                return false;
            }

            const trimmed = text.trim();
            const spaceIndex = trimmed.indexOf(" ");
            const cmdName = spaceIndex === -1 ? trimmed.slice(1) : trimmed.slice(1, spaceIndex);
            const cmdArgs = spaceIndex === -1 ? "" : trimmed.slice(spaceIndex + 1).trim();

            console.log("[ChatView] 处理 slash 命令:", { cmdName, cmdArgs, sessionId: latestSessionId });

            // 添加用户消息显示命令输入
            const userMessageId = `user-msg-${Date.now()}`;
            const userMessage: OpenCodeMessage = {
                id: userMessageId,
                role: "user",
                parts: [
                    {
                        id: `part-text-${userMessageId}`,
                        type: OpenCodePartType.TEXT,
                        text: trimmed,
                    } as OpenCodeTextPart,
                ],
                timestamp: Date.now(),
                sessionId: latestSessionId,
                status: "completed",
            };
            console.log("[ChatView] slash 命令：添加用户消息:", { messageId: userMessageId, text: trimmed });
            addMessage(latestSessionId, userMessage);
            scrollToBottom();

            // 处理内置客户端命令
            switch (cmdName.toLowerCase()) {
                case "undo":
                    // 撤销 - 使用 useSessionRevert hook
                    if (!canUndo) {
                        addSystemMessage("⚠️ 没有可撤销的消息");
                        return true;
                    }
                    {
                        const restoredText = await undo();
                        if (restoredText) {
                            // 将文本恢复到输入框（通过 ref.setValue）
                            console.log(
                                "[ChatView] 撤销成功，可恢复文本:",
                                restoredText.substring(0, 50),
                            );
                        }
                    }
                    return true;

                case "redo":
                    // 重做 - 使用 useSessionRevert hook
                    if (!canRedo) {
                        addSystemMessage("⚠️ 没有可重做的消息");
                        return true;
                    }
                    await redo();
                    return true;

                case "compact":
                    // 压缩会话 - 参照 palot 需要传递 providerID 和 modelID
                    // 使用 getState() 获取最新的 selectedModel，避免闭包问题
                    {
                        const compactModel = useOpenCodeStore.getState()._selectedModelBySession.get(latestSessionId) ?? null;
                        if (typeof window !== "undefined" && (window as any).vscode) {
                            (window as any).vscode.postMessage({
                                type: "opencode.compactSession",
                                sessionId: latestSessionId,
                                model: compactModel ? {
                                    providerID: compactModel.providerID,
                                    modelID: compactModel.modelID,
                                } : undefined,
                            });
                        }
                    }
                    return true;

                case "clear":
                    // 清空会话：删除当前会话并创建新会话
                    try {
                        if (typeof window !== "undefined" && (window as any).vscode) {
                            (window as any).vscode.postMessage({
                                type: "opencode.clearSession",
                                sessionId: latestSessionId,
                            });
                        }
                        addSystemMessage("🔄 正在清空会话...");
                    } catch (err) {
                        addSystemMessage(`❌ 清空会话失败: ${err instanceof Error ? err.message : String(err)}`);
                    }
                    return true;

                case "skills":
                    // skills命令打开skills选择器
                    setSkillsDialogOpen(true);
                    return true;

                case "team":
                    // team命令打开team选择器
                    setTeamDialogOpen(true);
                    return true;

                case "connect":
                    // connect命令打开provider连接对话框
                    setConnectDialogOpen(true);
                    return true;

                case "fork":
                    // Fork 命令 - 从当前会话创建副本
                    // 支持可选的 messageId 参数：/fork 或 /fork <messageId>
                    try {
                        if (typeof window !== "undefined" && (window as any).vscode) {
                            (window as any).vscode.postMessage({
                                type: "opencode.forkSession",
                                sessionId: latestSessionId,
                                messageId: cmdArgs || undefined, // 如果有参数则作为 messageId
                            });
                        }
                        if (cmdArgs) {
                            addSystemMessage(`✅ 正在从消息 ${cmdArgs} 创建会话副本...`);
                        } else {
                            addSystemMessage("✅ 正在创建会话副本...");
                        }
                    } catch (err) {
                        addSystemMessage(`❌ 创建会话副本失败: ${err instanceof Error ? err.message : String(err)}`);
                    }
                    return true;

                default:
                    // 服务器命令 / skill 命令 - 通过 SDK 发送
                    // 注意：用户消息已在上方添加，这里只发送命令到后端
                    // 后端会通过 SSE 事件返回 AI 回复
                    console.log("[ChatView] 发送服务器命令:", cmdName, "args:", cmdArgs, "sessionId:", latestSessionId);

                    // 设置正在执行状态，显示"正在执行"指示器
                    setSessionRunning(latestSessionId, true);

                    // 检查是否是 skill 命令（非内置命令）
                    // 为 skill 命令创建一个临时的 assistant 消息来显示 skill 调用的 UI
                    const isSkillCommand = !BUILT_IN_SLASH_COMMANDS.has(cmdName.toLowerCase());
                    if (isSkillCommand) {
                        // 创建临时的 assistant 消息，包含一个 skill part
                        const tempAssistantMessageId = `assistant-msg-${Date.now()}`;
                        const skillPartId = `skill-part-${Date.now()}`;

                        // 创建 skill part 用于显示 skill 调用状态
                        const skillPart = {
                            id: skillPartId,
                            type: OpenCodePartType.SKILL,
                            skillName: cmdName,
                            args: cmdArgs || undefined,
                            status: "running" as const,
                            description: `正在执行 /${cmdName}`,
                        };

                        const assistantMessage: OpenCodeMessage = {
                            id: tempAssistantMessageId,
                            role: "assistant",
                            parts: [skillPart as any],
                            timestamp: Date.now(),
                            sessionId: latestSessionId,
                            status: "streaming",
                        };

                        console.log("[ChatView] skill 命令：添加临时 assistant 消息:", tempAssistantMessageId);
                        addMessage(latestSessionId, assistantMessage);

                        scrollToBottom();
                    }

                    if (typeof window !== "undefined" && (window as any).vscode) {
                        // 使用 getState() 获取最新的 selectedAgent，避免闭包问题
                        const latestAgent = useOpenCodeStore.getState()._selectedAgentBySession.get(latestSessionId) ?? null;
                        // 根据 selectedAgent 推断 promptMode
                        const effectivePromptMode = (latestAgent || "").toLowerCase().includes("plan") ? "plan" : "build";
                        (window as any).vscode.postMessage({
                            type: "opencode.executeCommand",
                            sessionId: latestSessionId,
                            command: cmdName,
                            args: cmdArgs,
                            isSkill: isSkillCommand, // 为 skill 命令添加系统提示词
                            promptMode: effectivePromptMode, // 根据 agent 推断的 promptMode
                        });
                    }
                    return true;
            }
        },
        [
            addMessage,
            scrollToBottom,
            addSystemMessage,
            canUndo,
            canRedo,
            undo,
            redo,
            clearSessionMessages,
            setSkillsDialogOpen,
            // 移除 selectedModel 和 selectedAgent，因为现在使用 getState() 获取最新值
        ],
    );

    // 处理停止生成（使用 activeSessionId 支持多 tab）
    const handleStop = useCallback(() => {
        const sId = useOpenCodeStore.getState().activeTabId || useOpenCodeStore.getState().currentSessionId;
        if (!sId) {
            return;
        }

        // 标记全局生成已停止，所有后续事件一律忽略（包括 abort 后 LLM 可能创建的新子 session）
        generationStoppedRef.current = true;

        // 清除超时计时器
        if (stepFinishTimeoutRef.current) {
            clearTimeout(stepFinishTimeoutRef.current);
            stepFinishTimeoutRef.current = null;
        }

        // 查找 ALL streaming 消息并批量更新为 stopped
        // 使用 filter() 而非 find()：一个 session 可能有多条 streaming 消息
        //（如主 agent + 多个 sub-agent 同时输出），只更新第一条会导致
        // ChatTurn.isStreaming 仍为 true → "正在执行" 继续显示。
        const latestMessagesMap = useOpenCodeStore.getState().messages;
        const messages = latestMessagesMap.get(sId) || [];
        const streamingMessages = messages.filter(
            (m) => m.role === "assistant" && m.status === "streaming",
        );

        if (streamingMessages.length > 0) {
            for (const streamingMessage of streamingMessages) {

                // 更新 todos 状态：将 in_progress 的 todos 改为 cancelled
                const updatedParts = streamingMessage.parts?.map(part => {
                    if (part.type === OpenCodePartType.TOOL) {
                        const toolPart = part as any;
                        if (toolPart.tool === "todowrite" && toolPart.state?.input?.todos) {
                            const todos = toolPart.state.input.todos as Array<{ content: string; status: string }>;
                            const hasInProgress = todos.some(t => t.status === "in_progress");
                            if (hasInProgress) {
                                return {
                                    ...part,
                                    state: {
                                        ...toolPart.state,
                                        input: {
                                            ...toolPart.state.input,
                                            todos: todos.map(t =>
                                                t.status === "in_progress"
                                                    ? { ...t, status: "cancelled" }
                                                    : t
                                            ),
                                        },
                                    },
                                };
                            }
                        }
                    }
                    return part;
                });

                updateMessage(sId, streamingMessage.id, {
                    status: "stopped",
                    parts: updatedParts,
                });
            }
        } else {
            const stoppedMessage: OpenCodeMessage = {
                id: `assistant-stopped-${Date.now()}`,
                sessionId: sId,
                role: "assistant",
                parts: [], // 空的 parts，ChatTurn 会显示 "(已停止生成)"
                timestamp: Date.now(),
                status: "stopped",
            };
            addMessage(sId, stoppedMessage);
        }

        setSessionRunning(sId, false);
        setIsLoading(false);
        setIsStepActive(false);

        // 停止生成时清除 chatStore.isProcessing，防止 Header 按钮被禁用
        useChatStore.getState().setProcessing(false);

        // 通知后端停止会话
        if (typeof window !== "undefined" && (window as any).vscode) {
            (window as any).vscode.postMessage({
                type: "opencode.stopGeneration",
                sessionId: sId,
            });
        }
    }, [updateMessage]);

    // 处理权限响应（使用权限对象自身的 sessionId，确保多 tab 隔离）
    const handlePermissionResponse = useCallback(
        async (permissionId: string, decision: "once" | "always" | "reject", toolName?: string, pattern?: string) => {
            // 从 store 中查找权限对象，使用其 sessionId 响应
            const allPerms = Array.from(useOpenCodeStore.getState()._pendingPermissionsBySession.values()).flat();
            const permission = allPerms.find((p: any) => p.id === permissionId);
            const sId = permission?.sessionId;
            if (!sId) return;

            try {
                if (typeof window !== "undefined" && (window as any).vscode) {
                    (window as any).vscode.postMessage({
                        type: "opencode.respondPermission",
                        sessionId: sId,
                        permissionId,
                        decision,
                        toolName,
                        pattern,
                    });
                }
            } catch (err) {
                console.error("Failed to respond to permission:", err);
            }
        },
        [],
    );

    // 处理问题响应（使用 activeSessionId 支持多 tab）
    const handleQuestionResponse = useCallback(
        async (questionId: string, answers: Array<{ question: string; answer: string }>) => {
            const sId = useOpenCodeStore.getState().activeTabId || useOpenCodeStore.getState().currentSessionId;
            if (!sId) return;

            try {
                if (typeof window !== "undefined" && (window as any).vscode) {
                    (window as any).vscode.postMessage({
                        type: "opencode.respondQuestion",
                        sessionId: sId,
                        questionId,
                        answers,
                    });
                }
            } catch (err) {
                console.error("Failed to respond to question:", err);
            }
        },
        [],
    );

    // 处理工具中的问题回答（来自 ToolPart 组件，使用 activeSessionId 支持多 tab）
    const handleToolAnswerQuestion = useCallback(
        async (toolCallId: string, answers: string[][]) => {
            const sId = useOpenCodeStore.getState().activeTabId || useOpenCodeStore.getState().currentSessionId;
            if (!sId) return;

            // 获取正确的 requestID
            const requestId = getQuestionRequestId(toolCallId);
            console.log("[ChatView] 回答工具问题:", { toolCallId, requestId, answers });

            if (!requestId) {
                console.error(
                    "[ChatView] 未找到 question request ID，使用 toolCallId 作为 fallback",
                );
            }

            // 注意：不设置 isLoading，因为消息列表已存在，不应该显示"正在连接"
            // 只设置 isGenerating，用于显示"思考中"动画
            setSessionRunning(activeSessionId, true);

            try {
                if (typeof window !== "undefined" && (window as any).vscode) {
                    (window as any).vscode.postMessage({
                        type: "opencode.answerToolQuestion",
                        sessionId: activeSessionId,
                        toolCallId,
                        requestId: requestId || toolCallId, // 使用 requestID，如果没有则使用 toolCallId
                        answers,
                    });
                }
            } catch (err) {
                console.error("Failed to answer tool question:", err);
                // 发送失败时重置状态
                setSessionRunning(activeSessionId, false);
            }
        },
        [activeSessionId, getQuestionRequestId],
    );

    // 处理 Fork 操作（从指定消息处创建会话分支）
    const handleForkFromMessage = useCallback(
        (messageId: string) => {
            console.log("[ChatView] Fork from message:", messageId);
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "opencode.forkSession",
                    sessionId: activeSessionId,
                    messageId: messageId,
                });
            }
        },
        [activeSessionId],
    );

    // 处理删除消息
    const handleDeleteMessage = useCallback(
        (messageId: string) => {
            if (!activeSessionId) {
                console.warn("[ChatView] Cannot delete message: no active session");
                return;
            }

            // 获取要删除的消息备份（用于错误回滚）
            const messageBackup = baseMsgsFromStore.find((m) => m.id === messageId);

            console.log("[ChatView] Delete message:", messageId);
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "opencode.deleteMessage",
                    sessionId: activeSessionId,
                    messageId: messageId,
                });
            }

            // 乐观更新：立即从 store 中删除
            deleteMessage(activeSessionId, messageId);

            // 存储备份用于回滚（存储在 ref 中，避免状态更新）
            if (messageBackup) {
                deleteBackupRef.current.set(`${activeSessionId}:${messageId}`, {
                    type: "message",
                    sessionId: activeSessionId,
                    data: messageBackup,
                    timestamp: Date.now(),
                });
            }
        },
        [activeSessionId, deleteMessage, baseMsgsFromStore],
    );

    // 处理删除消息部分
    const handleDeleteMessagePart = useCallback(
        (messageId: string, partId: string) => {
            if (!activeSessionId) {
                console.warn("[ChatView] Cannot delete message part: no active session");
                return;
            }

            // 获取要删除的消息部分备份（用于错误回滚）
            const message = baseMsgsFromStore.find((m) => m.id === messageId);
            const partBackup = message?.parts.find((p) => p.id === partId);

            console.log("[ChatView] Delete message part:", { messageId, partId });
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "opencode.deleteMessagePart",
                    sessionId: activeSessionId,
                    messageId: messageId,
                    partId: partId,
                });
            }

            // 乐观更新：立即从 store 中删除
            deleteMessagePart(activeSessionId, messageId, partId);

            // 存储备份用于回滚
            if (partBackup && message) {
                deleteBackupRef.current.set(`${activeSessionId}:${messageId}:${partId}`, {
                    type: "part",
                    sessionId: activeSessionId,
                    messageId: messageId,
                    data: partBackup,
                    messageData: message, // 存储完整消息以便恢复时知道插入位置
                    timestamp: Date.now(),
                });
            }
        },
        [currentSessionId, deleteMessagePart, baseMsgsFromStore],
    );

    // ESC 中断会话处理（双击 ESC 在 3 秒内）
    const isWorking = isGenerating || isSessionRunning;

    const handleEscapeAbort = useCallback(() => {
        if (!isWorking) return;

        setInterruptCount((prev) => {
            const next = prev + 1;
            if (next >= 2) {
                // 第二次按下 ESC，执行中断
                handleStop();
                if (interruptTimerRef.current) clearTimeout(interruptTimerRef.current);
                return 0;
            }
            // 第一次按下 ESC，设置 3 秒超时
            if (interruptTimerRef.current) clearTimeout(interruptTimerRef.current);
            interruptTimerRef.current = setTimeout(() => setInterruptCount(0), 3000);
            return next;
        });
    }, [isWorking, handleStop]);

    // 全局键盘监听 ESC 中断
    useEffect(() => {
        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.key === "Escape") {
                handleEscapeAbort();
            }
        };

        document.addEventListener("keydown", handleKeyDown);
        return () => document.removeEventListener("keydown", handleKeyDown);
    }, [handleEscapeAbort]);

    // 注：showLoading, showError, showEmpty, hasSession, isSessionRunning 已在上方定义

    return (
        <ChatViewErrorBoundary>
            <div className="opencode-chat-view flex h-full min-w-0 flex-col overflow-hidden bg-background text-foreground">
                {/* 连接错误提示 */}
            {showConnectionError && (
                <div className="flex items-center justify-between gap-2 px-4 py-3 bg-destructive/10 border border-destructive/20 text-destructive">
                    <div className="flex items-center gap-2 min-w-0">
                        <AlertCircle className="w-4 h-4 flex-shrink-0" />
                        <span className="text-sm truncate">{connectionError}</span>
                    </div>
                    <button
                        onClick={() => setConnectionError(null)}
                        className="flex-shrink-0 p-1 hover:bg-destructive/20 rounded transition-colors"
                        title="关闭"
                    >
                        <X className="w-4 h-4" />
                    </button>
                </div>
            )}

            {/* 其他错误提示 */}
            {showError && (
                <div className="flex items-center justify-between gap-2 px-4 py-3 bg-destructive/10 border border-destructive/20 text-destructive">
                    <div className="flex items-center gap-2 min-w-0">
                        <AlertCircle className="w-4 h-4 flex-shrink-0" />
                        <span className="text-sm truncate">{error}</span>
                    </div>
                    <button
                        onClick={() => setError(null)}
                        className="flex-shrink-0 p-1 hover:bg-destructive/20 rounded transition-colors"
                        title="关闭"
                    >
                        <X className="w-4 h-4" />
                    </button>
                </div>
            )}

            {/* 多 Session Tab 栏 */}
            <SessionTabBar
                openTabs={openTabs}
                activeTabId={activeTabId}
                sessionsCount={sessionsSize}
                onTabClick={handleTabClick}
                onTabClose={handleTabClose}
                tabLimitWarning={tabLimitWarning}
            />

            {/* R4.5 M3-4：底部 4px 切换进度条（切 tab 期间显示） */}
            {(() => {
                const phase: SwitchProgressPhase =
                    switchingState.phase === "idle"
                        ? "idle"
                        : switchingState.phase === "switching"
                          ? "indeterminate"
                          : "indeterminate"; // 阶段 C 尚无 determinate 数据，继续 indeterminate
                return <SwitchProgressBar phase={phase} />;
            })()}

            {/* R4.5 M3-2/M3-5：切换阶段 C 行内状态条（≥ 2s 未 ack 时可见） */}
            <SwitchingStatusBar
                phase={switchingState.phase}
                startedAt={switchingState.startedAt}
                teamDisplayName={switchingState.targetTeamName}
                errorReason={switchingState.errorReason}
                onCancel={handleSwitchCancel}
                onRetry={handleSwitchRetry}
            />

            {/* 聊天消息区域 */}
            <div
                ref={messagesContainerRef}
                className="relative min-h-0 min-w-0 flex-1 overflow-y-auto"
                onScroll={handleScroll}
            >
                {showEmpty && (
                    connectionStatus !== OpenCodeConnectionStatus.CONNECTED ? (
                        <div className="flex flex-col items-center justify-center h-full text-center p-8">
                            <img
                                src={logoSrc}
                                alt="CANNBot"
                                className="w-60 h-auto object-contain mb-6"
                            />
                            <p className="text-base text-muted-foreground mb-2">
                                您好，我是您的智能编码助手
                            </p>
                            <p className="text-sm text-muted-foreground max-w-md">
                                {isLoading ? "正在连接 OpenCode 服务器..." : "未连接到 OpenCode 服务器"}
                            </p>
                            {!isLoading && (
                                <div className="mt-4 text-xs text-muted-foreground">
                                    <p>如果长时间未连接，请确保已安装 OpenCode CLI：</p>
                                    <code className="mt-2 block bg-muted px-2 py-1 rounded">
                                        npm i -g opencode-ai
                                    </code>
                                </div>
                            )}
                        </div>
                    ) : (
                        <div className="flex flex-col h-full">
                            <div className="flex-1 min-h-0 overflow-y-auto">
                                <HomeShell
                                    onRequestLaunch={() => {
                                        navToChat();
                                    }}
                                    onTeamStarted={(teamName, sessionId) => {
                                        console.log("[ChatView] Team started:", teamName, sessionId);
                                        if (sessionId) {
                                            setDraft(sessionId, ""); // 确保 draft key 存在
                                        }
                                        navToChat();
                                    }}
                                    onSelectSkill={(skillName) => {
                                        console.log("[ChatView] HomePage select skill:", skillName);
                                        // Don't navToChat here — HomeShell opens the SkillForm modal.
                                        // Navigation happens after skill invocation via onSkillInvoked.
                                    }}
                                    onSkillInvoked={(skillName) => {
                                        console.log("[ChatView] Skill invoked:", skillName);
                                        navToChat();
                                    }}
                                />
                            </div>
                        </div>
                    )
                )}

                {showLoading && (
                    <div className="flex items-center justify-center h-full">
                        <div className="flex flex-col items-center gap-3">
                            <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
                            <span className="text-sm text-muted-foreground">正在连接...</span>
                        </div>
                    </div>
                )}

                {/* 消息列表 */}
                {!showEmpty && !showLoading && (
                    <div className="py-4 px-4 md:px-6 space-y-6">
                        {/* 能力中心入口：有消息时在顶部显示，点击返回首页 */}
                        <div className="flex justify-start pb-1">
                            <button
                                onClick={navToHome}
                                className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-muted-foreground hover:text-foreground hover:bg-white/5 rounded-lg transition-colors border border-white/10 hover:border-white/20"
                                title="返回能力中心"
                            >
                                <LayoutGrid size={12} aria-hidden="true" />
                                能力中心
                            </button>
                        </div>
                        {/* 加载更早消息按钮 */}
                        {(() => {
                            const pagination = messagesPagination;
                            const hasEarlier = pagination?.hasEarlier ?? false;
                            const isLoadingEarlier = pagination?.isLoadingEarlier ?? false;

                            if (hasEarlier && messages.length > 0) {
                                return (
                                    <div className="flex justify-center pb-2">
                                        <button
                                            onClick={() => {
                                                if (activeSessionId && !isLoadingEarlier) {
                                                    console.log("[ChatView] 加载更早消息");
                                                    setMessagesPagination(activeSessionId, true, true);
                                                    (window as any).vscode?.postMessage({
                                                        type: "opencode.getSessionMessages",
                                                        sessionId: activeSessionId,
                                                        limit: 30,
                                                        prepend: true,
                                                    });
                                                }
                                            }}
                                            disabled={isLoadingEarlier}
                                            className="px-4 py-2 text-sm text-muted-foreground hover:text-foreground hover:bg-white/5 rounded-lg transition-colors flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
                                        >
                                            {isLoadingEarlier ? (
                                                <>
                                                    <Loader2 className="w-4 h-4 animate-spin" />
                                                    <span>加载中...</span>
                                                </>
                                            ) : (
                                                <span>↑ 加载更早消息</span>
                                            )}
                                        </button>
                                    </div>
                                );
                            }
                            return null;
                        })()}
                        {/* Turn 列表渲染（palot: groupMessagesIntoTurns 分组后按 turn 渲染） */}
                        {visibleTurns.map((turn, index) => (
                            <ChatTurn
                                key={turn.id}
                                turn={turn}
                                isLast={index === visibleTurns.length - 1}
                                onAnswerQuestion={handleToolAnswerQuestion}
                                onFork={handleForkFromMessage}
                                onDeleteMessage={handleDeleteMessage}
                                onDeletePart={handleDeleteMessagePart}
                            />
                        ))}
                        {/* AI 正在执行但还没收到内容时，显示加载指示器 */}
                        {(isGenerating || isSessionRunning) &&
                         !visibleMessages.some(m => m.role === 'assistant' && m.status === 'streaming') && (
                            <div className="flex w-full items-start">
                                <div className="flex items-center gap-2 text-orange-400 text-sm">
                                    <span className="flex items-center gap-1">
                                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }}></span>
                                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }}></span>
                                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }}></span>
                                    </span>
                                    <span className="animate-pulse">正在执行</span>
                                </div>
                            </div>
                        )}

                        {/* 压缩会话时显示提示 */}
                        {isCompacting && (
                            <div className="flex w-full items-start">
                                <div className="flex items-center gap-2 text-blue-400 text-sm">
                                    <span className="flex items-center gap-1">
                                        <span className="w-1.5 h-1.5 bg-blue-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }}></span>
                                        <span className="w-1.5 h-1.5 bg-blue-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }}></span>
                                        <span className="w-1.5 h-1.5 bg-blue-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }}></span>
                                    </span>
                                    <span className="animate-pulse">
                                        {isAutoCompaction ? "正在自动压缩会话..." : "正在压缩会话..."}
                                    </span>
                                </div>
                            </div>
                        )}
                    </div>
                )}
            </div>

            {/* 输入区域 */}
            <div className="min-w-0 px-0 pb-0 pt-1 sm:px-4 sm:pb-4 sm:pt-2">
                {/* 任务列表 - 仅在当前查看的会话中显示 */}
                {connectionStatus === OpenCodeConnectionStatus.CONNECTED && currentSessionId && !showEmpty && (
                    <SessionTaskList
                        messages={messages}
                        isGenerating={isGenerating || isSessionRunning}
                        isStopped={messages.length > 0 && messages[messages.length - 1]?.status === 'stopped'}
                    />
                )}

                {/* 模式切换 - 与 ClaudeCode 模式保持一致 */}
                <div className="flex items-center justify-end gap-2 flex-wrap px-0 sm:px-0">
                    <ModeSwitcher currentMode="opencode" />
                </div>

                {/* 当有待处理权限请求时，显示权限组件替换输入框 */}
                {pendingPermissions.length > 0 ? (
                    <ChatPermissionFlow
                        permissions={pendingPermissions}
                        onRespond={async (permissionId, decision) => {
                            console.log("[ChatView] 响应权限:", { permissionId, decision });
                            const permission = getFirstPendingPermission();
                            if (permission) {
                                // 优先使用 permissionName（权限类型，如 "bash", "edit"），
                                // 这是要持久化到配置文件的值
                                // 如果没有，再回退到 tool 字段
                                const toolName = permission.permissionName || permission.tool;
                                // 获取 pattern（用于会话级缓存）
                                // 对于 Bash 权限，使用 command
                                // 对于文件操作权限，使用 path
                                const pattern = permission.command || permission.path;
                                handlePermissionResponse(permissionId, decision, toolName, pattern);
                            }
                            removePendingPermission(permissionId);
                        }}
                        disabled={connectionStatus !== OpenCodeConnectionStatus.CONNECTED}
                    />
                ) : pendingQuestions.length > 0 ? (
                    <ChatQuestionFlow
                        questions={pendingQuestions}
                        onReply={async (requestId, answers) => {
                            console.log("[ChatView] 回答问题:", { requestId, answers });
                            const question = getFirstPendingQuestion();
                            if (question?.toolCallId) {
                                handleToolAnswerQuestion(question.toolCallId, answers);
                            }
                            removePendingQuestion(requestId);
                        }}
                        onReject={async (requestId) => {
                            console.log("[ChatView] 跳过问题:", requestId);
                            const question = getFirstPendingQuestion();
                            if (question?.toolCallId) {
                                handleToolAnswerQuestion(question.toolCallId, []);
                            }
                            removePendingQuestion(requestId);
                        }}
                        disabled={connectionStatus !== OpenCodeConnectionStatus.CONNECTED}
                    />
                ) : (
                    <>
                        {/* 排队消息预览 - 显示等待发送的消息 */}
                        {queuedMessages.length > 0 && (
                            <div className="px-2 pb-1 space-y-1">
                                {queuedMessages.map((msg: OpenCodeMessage) => {
                                    const textContent = msg.parts
                                        .filter((p: any) => p.type === OpenCodePartType.TEXT)
                                        .map((p: any) => p.text)
                                        .join(' ');
                                    const processedContent = textContent;
                                    return (
                                        <div
                                            key={msg.id}
                                            className="flex items-start gap-2 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm"
                                        >
                                            <span className="text-orange-400/60 text-xs mt-0.5 shrink-0">等待中</span>
                                            <span className="text-white/60 flex-1 line-clamp-2 break-all">
                                                {textContent}
                                            </span>
                                            <button
                                                type="button"
                                                onClick={() => handleSendNow(msg.id, textContent, processedContent)}
                                                className="text-orange-400 hover:text-orange-300 shrink-0 text-xs font-medium"
                                                title="立即发送（将打断当前 AI 回复）"
                                            >
                                                立即发送
                                            </button>
                                            <button
                                                type="button"
                                                onClick={() => {
                                                    if (currentSessionId) {
                                                        const st = useOpenCodeStore.getState();
                                                        const msgs = st.messages.get(currentSessionId) || [];
                                                        st.messages.set(currentSessionId, msgs.filter(m => m.id !== msg.id));
                                                        console.log("[DEBUG] queue-refactor: 取消排队消息, msgId:", msg.id);
                                                    }
                                                }}
                                                className="text-white/30 hover:text-white/60 shrink-0 text-xs"
                                                title="取消发送"
                                            >
                                                &times;
                                            </button>
                                        </div>
                                    );
                                })}
                            </div>
                        )}
                        <PromptInput
                            key={activeSessionId}
                            ref={promptInputRef}
                            disabled={
                                isSwitching ||
                                connectionStatus === OpenCodeConnectionStatus.CONNECTING
                            }
                            sendDisabled={connectionStatus !== OpenCodeConnectionStatus.CONNECTED}
                            onSend={handleSendMessage}
                            isGenerating={isGenerating}
                            onStop={handleStop}
                            initialValue={currentDraft}
                            onValueChange={(text) => {
                                if (activeSessionId) {
                                    setDraft(activeSessionId, text);
                                }
                            }}
                            supportsImages={modelCapabilities.supportsImages}
                            supportsPdf={modelCapabilities.supportsPdf}
                            supportsDocuments={modelCapabilities.supportsDocuments}
                            supportsCode={modelCapabilities.supportsCode}
                            onSkillsOpen={() => setSkillsDialogOpen(true)}
                            onConnectOpen={() => setConnectDialogOpen(true)}
                            onTeamOpen={() => setTeamDialogOpen(true)}
                            serverCommands={serverCommands}
                            sessionId={activeSessionId}
                            onAddInputHistory={(input) => {
                                addInputHistory(input);
                            }}
                            getInputHistory={() => {
                                return getInputHistory();
                            }}
                            placeholder={
                                connectionStatus !== OpenCodeConnectionStatus.CONNECTED
                                    ? "正在连接 OpenCode 服务器..."
                                    : isSessionRunning
                                      ? "正在处理..."
                                      : isGenerating
                                        ? "正在生成回复..."
                                        : "有什么可以帮助你的？输入@选择项目文件，输入/调用命令..."
                            }
                            tools={
                                connectionStatus === OpenCodeConnectionStatus.CONNECTED && (
                                    <PromptToolbar
                                        agents={agents}
                                        selectedAgent={selectedAgent}
                                        defaultAgent={configData?.defaultAgent}
                                        onSelectAgent={(agentName) => {
                                            console.log("[ChatView] 选择 Agent:", agentName);
                                            setSelectedAgent(agentName);
                                        }}
                                        providers={providers}
                                        effectiveModel={selectedModel}
                                        onSelectModel={(model) => {
                                            console.log("[ChatView] 选择模型:", model);
                                            if (model) {
                                                setSelectedModel(model);
                                                // 添加到最近使用列表
                                                addRecentModel(model);
                                                // 注意：保存到后端的逻辑已移到 useEffect 中处理
                                            }
                                        }}
                                        recentModels={recentModels}
                                        selectedVariant={selectedVariant}
                                        onSelectVariant={(variant) => {
                                            console.log("[ChatView] 选择变体:", variant);
                                            setSelectedVariant(variant);
                                        }}
                                        disabled={isGenerating || isSessionRunning}
                                        isLoadingProviders={isLoadingProviders}
                                        onRefreshProviders={handleRefreshProviders}
                                    />
                                )
                            }
                        />
                    </>
                )}

            </div>

            {/* 对话框和面板 - 在主容器内但输入区域外 */}

                {/* skills选择器对话框 */}
                <SkillPickerDialog
                    open={skillsDialogOpen}
                    onOpenChange={setSkillsDialogOpen}
                    directory={directory || null}
                    skills={skills}
                    onSelect={(skillName) => {
                        // 将技能命令插入到输入框，而不是自动发送
                        // 格式为 `/skillName`（斜杠后直接跟技能名）
                        const commandText = `/${skillName}`;
                        promptInputRef.current?.setValue(commandText);
                        console.log("[ChatView] 技能已插入输入框:", commandText);
                        // 聚焦到输入框
                        setTimeout(() => {
                            promptInputRef.current?.focus();
                        }, 100);
                    }}
                />

                {/* Team 选择器对话框 */}
                <TeamPickerDialog
                    open={teamDialogOpen}
                    onOpenChange={setTeamDialogOpen}
                    onSelect={(teamName) => {
                        setTeamDialogOpen(false);
                        (window as any).vscode?.postMessage({
                            type: "startTeam",
                            teamName,
                            workspaceUri: useOpenCodeStore.getState().activeWorkspaceUri,
                        });
                        setTimeout(() => {
                            promptInputRef.current?.focus();
                        }, 100);
                    }}
                    onExit={() => {
                        setTeamDialogOpen(false);
                        (window as any).vscode?.postMessage({ type: "exitTeam" });
                    }}
                    currentTeamName={teamModeState.currentTeamName}
                    isTeamMode={teamModeState.isTeamMode}
                />

                {/* Provider 连接对话框 */}
                <ConnectProviderDialog
                    open={connectDialogOpen}
                    onOpenChange={setConnectDialogOpen}
                    providers={providers?.providers?.map((p) => ({
                        id: p.id,
                        name: p.name,
                        source: p.source,
                        models: Object.fromEntries(
                            Object.entries(p.models || {}).map(([modelId, model]) => [
                                modelId,
                                { name: model.name, capabilities: model.capabilities },
                            ])
                        ),
                    })) || []}
                    authMethods={providerAuthMethods}
                    isLoading={false}
                    onRefresh={useCallback(() => {
                        (window as any).vscode?.postMessage({
                            type: "opencode.getProviders",
                        });
                    }, [])}
                    onGetAuthMethods={useCallback(() => {
                        (window as any).vscode?.postMessage({
                            type: "opencode.getProviderAuthMethods",
                        });
                    }, [])}
                    onSetApiKey={useCallback((providerId: string, apiKey: string) => {
                        (window as any).vscode?.postMessage({
                            type: "opencode.setProviderApiKey",
                            providerId,
                            apiKey,
                        });
                    }, [])}
                    onStartOAuth={useCallback((providerId: string, methodIndex: number) => {
                        (window as any).vscode?.postMessage({
                            type: "opencode.startProviderOAuth",
                            providerId,
                            methodIndex,
                        });
                    }, [])}
                    onSetProviderConfig={useCallback((providerId: string, config: Record<string, unknown>) => {
                        (window as any).vscode?.postMessage({
                            type: "opencode.updateProviderConfig",
                            providerId,
                            config,
                        });
                    }, [])}
                />

                {/* MCP 配置对话框 */}
                <McpConfigDialog
                    open={mcpConfigOpen}
                    onClose={() => {
                        setMcpConfigOpen(false);
                        setMcpConfigServerId(undefined);
                    }}
                    serverId={mcpConfigServerId}
                />

                {/* 状态栏和 MCP 面板容器 */}
                {connectionStatus === OpenCodeConnectionStatus.CONNECTED && (
                    <div className="relative">
                        {/* MCP 状态面板 - 显示在状态栏上方 */}
                        <McpStatusPanel
                            open={mcpPanelOpen}
                            onOpenChange={(open) => setMcpPanelOpen(open)}
                            onOpenConfig={(serverId) => {
                                setMcpConfigServerId(serverId);
                                setMcpConfigOpen(true);
                                setMcpPanelOpen(false);
                            }}
                            onClose={() => setMcpPanelOpen(false)}
                        />
                        <StatusBar
                            vcsData={vcsData}
                            isConnected={connectionStatus === OpenCodeConnectionStatus.CONNECTED}
                            isWorking={isGenerating || isSessionRunning}
                            interruptCount={interruptCount}
                            sessionId={currentSessionId || undefined}
                            providers={providers}
                            compaction={configData?.compaction}
                            messages={messages}
                            selectedModel={selectedModel}
                            skillsDialogOpen={skillsDialogOpen}
                            onOpenSkillsDialog={() => {
                                // 如果 MCP 面板是打开的，关闭它并打开 Skill 弹窗
                                if (mcpPanelOpen) {
                                    setMcpPanelOpen(false);
                                    setSkillsDialogOpen(true);
                                    return;
                                }
                                setSkillsDialogOpen((v) => !v);
                            }}
                            mcpPanelOpen={mcpPanelOpen}
                            onOpenMcpPanel={() => {
                                // 如果 Skill 弹窗是打开的，关闭它并在下一帧打开 MCP 面板
                                // 这是因为 Dialog 的 backdrop 会捕获点击事件，
                                // 需要先让 Dialog 完全关闭后再打开 MCP 面板
                                if (skillsDialogOpen) {
                                    setSkillsDialogOpen(false);
                                    requestAnimationFrame(() => {
                                        setMcpPanelOpen(true);
                                    });
                                    return;
                                }
                                setMcpPanelOpen((v) => !v);
                            }}
                            onOpenReviewPanel={() => setReviewPanelOpen((v) => !v)}
                            reviewPanelOpen={reviewPanelOpen}
                            onSwitchTo={handleTabClick}
                            onOpenAllowlistManager={() => setAllowlistManagerOpen(true)}
                            vscode={(window as any).vscode}
                            isTeamMode={teamModeState.isTeamMode}
                            currentTeamName={teamModeState.currentTeamName}
                            // R4.5 M3-2：teamModeState 改为从 session.teamName 派生；
                            // enterTeam/exitTeam 成功后 extension 会推 teamStarted/
                            // sessionBindingChanged，派生自动更新。无需 optimistic set。
                            onTeamModeChange={undefined}
                        />
                    </div>
                )}
            </div>

            {/* Review Panel - 代码审查面板 */}
            <ReviewPanel
                sessionId={currentSessionId}
                directory={directory || null}
                isOpen={reviewPanelOpen}
                onClose={() => setReviewPanelOpen(false)}
                diffs={reviewDiffs}
                isLoading={reviewLoading}
                onRefresh={refetchReview}
            />

            {/* R4.5 M4：User Allowlist Manager */}
            <UserAllowlistManager
                isOpen={allowlistManagerOpen}
                onClose={() => setAllowlistManagerOpen(false)}
                vscode={(window as any).vscode}
            />
        </ChatViewErrorBoundary>
    );
};

// App.tsx 订阅了 full sessions/messages Map，任何 session 的更新都会触发 App 重渲染。
// memo 确保 ChatView 仅在自身关心的 props（directory）变化时才重渲染。
export default React.memo(ChatView);
