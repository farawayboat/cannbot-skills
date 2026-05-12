/**
 * Session Manager Store
 *
 * 统一会话管理，协调 Claude Code 和 OpenCode 两种模式
 * 负责模式切换、状态隔离和会话生命周期管理
 *
 * @module stores/sessionManagerStore
 */

import { create } from "zustand";
// import { persist } from "zustand/middleware";
import { SessionMode } from "../../shared/types/session";
import { useOpenCodeStore } from "./opencodeStore";
import { useChatStore } from "./chatStore";

// ============================================================================
// Types
// ============================================================================

const MIN_SWITCH_DURATION = 300;

/**
 * 会话管理器状态
 */
export interface SessionManagerState {
    /** 当前活动的模式 */
    activeMode: SessionMode;
    /** Claude Code 会话 ID */
    claudeCodeSessionId: string | null;
    /** OpenCode 会话 ID */
    openCodeSessionId: string | null;
    /** 是否正在切换模式 */
    isSwitching: boolean;
    /** 上一次的模式（用于切换回来时恢复） */
    previousMode: SessionMode | null;
    /** 用户默认模式设置 */
    defaultMode: SessionMode;
    /** 是否显示模式切换对话框 */
    showModeSelector: boolean;
}

/**
 * 会话管理器操作
 */
export interface SessionManagerActions {
    /** 切换到指定模式 */
    switchMode: (mode: SessionMode) => Promise<void>;
    /** 创建新模式会话 */
    createNewSession: (mode: SessionMode) => Promise<void>;
    /** 获取当前活动的会话 ID */
    getCurrentSessionId: () => string | null;
    /** 获取当前活动的模式 */
    getActiveMode: () => SessionMode;
    /** 设置 Claude Code 会话 ID */
    setClaudeCodeSessionId: (sessionId: string | null) => void;
    /** 设置 OpenCode 会话 ID */
    setOpenCodeSessionId: (sessionId: string | null) => void;
    /** 显示/隐藏模式选择器 */
    setShowModeSelector: (show: boolean) => void;
    /** 设置默认模式 */
    setDefaultMode: (mode: SessionMode) => void;
    /** 由外部事件（activeModeChanged）同步模式，不触发切换副作用 */
    setModeSilently: (mode: SessionMode) => void;
    /** 重置会话管理器状态 */
    reset: () => void;
}

/**
 * 会话管理器完整类型
 */
export type SessionManagerStore = SessionManagerState & SessionManagerActions;

// ============================================================================
// Initial State
// ============================================================================

function getInitialMode(): SessionMode {
    if (typeof window !== "undefined") {
        const targetMode = (window as any).__TARGET_MODE__;
        if (targetMode === "opencode") {
            console.log("[SessionManager] 检测到目标模式: OpenCode");
            return SessionMode.OPENCODE;
        } else if (targetMode === "claude") {
            console.log("[SessionManager] 检测到目标模式: ClaudeCode");
            return SessionMode.CLAUDE_CODE;
        }
    }
    return SessionMode.CLAUDE_CODE;
}

const initialState: SessionManagerState = {
    activeMode: getInitialMode(),
    claudeCodeSessionId: null,
    openCodeSessionId: null,
    isSwitching: false,
    previousMode: null,
    defaultMode: SessionMode.CLAUDE_CODE,
    showModeSelector: false,
};

// ============================================================================
// Store Creation
// ============================================================================

/**
 * 创建会话管理器 store
 */
export const useSessionManagerStore = create<SessionManagerStore>((set, get) => ({
    ...initialState,

    // ====================================================================
    // 模式切换
    // ====================================================================

    switchMode: async (mode) => {
        const { activeMode, isSwitching } = get();

        // 防止重复切换
        if (isSwitching || activeMode === mode) {
            return;
        }

        set({ isSwitching: true, previousMode: activeMode });
        const switchStartTime = Date.now();

        try {
            // 清理当前模式的会话
            if (activeMode === SessionMode.CLAUDE_CODE) {
                // 通知扩展层停止 Claude Code 进程
                if (typeof window !== "undefined" && (window as any).vscode) {
                    (window as any).vscode.postMessage({
                        type: "stopClaudeCodeSession",
                    });
                }
            } else if (activeMode === SessionMode.OPENCODE) {
                // 清除 OpenCode 的临时会话状态（空白会话不保存）
                const store = useOpenCodeStore.getState();
                const pendingSession = useOpenCodeStore.getState().pendingSession;
                // 只有当 pendingSession 存在且没有发送过消息时才清除
                // 如果已经发送过消息，会话已经在历史列表中，不需要清除
                if (pendingSession) {
                    console.log(
                        "[SessionManager] 清除未发送消息的临时会话:",
                        pendingSession.sessionId,
                    );
                    useOpenCodeStore.getState().setPendingSession(null);
                }
                // 通知扩展层停止 OpenCode 会话
                if (typeof window !== "undefined" && (window as any).vscode) {
                    (window as any).vscode.postMessage({
                        type: "stopOpenCodeSession",
                    });
                }
            }

            // 切换到新模式
            set({ activeMode: mode });

            // 如果切换到 ClaudeCode 模式，立即清除前端消息状态
            // 这样可以避免短暂显示旧会话内容
            if (mode === SessionMode.CLAUDE_CODE) {
                useChatStore.getState().clearMessages();
                useChatStore.getState().setSessionId(null);
                console.log("[SessionManager] 切换到 ClaudeCode 模式，已清除前端消息");
            }

            // 如果切换到 OpenCode 模式，重置会话状态
            if (mode === SessionMode.OPENCODE) {
                const store = useOpenCodeStore.getState();
                const timestamp = Date.now();

                console.log("[SessionManager:switchMode] 🔵 切换到 OpenCode 模式:", {
                    timestamp,
                });

                // 清除当前会话 ID
                useOpenCodeStore.getState().setCurrentSessionId(null);

                // 【关键】从其他模式切换到 OpenCode 模式时，直接创建新会话，不加载历史会话
                // 设置 isCreatingNewChat = true，阻止 ChatView 自动加载历史会话
                useOpenCodeStore.getState().setIsCreatingNewChat(true);
                // 重置 hasRequestedSession
                useOpenCodeStore.getState().setHasRequestedSession(false);
                // 直接清空 sessions 和 messages 数据，防止旧数据被使用
                useOpenCodeStore.setState({
                    sessions: new Map(),
                    messages: new Map(),
                });

                console.log(
                    "[SessionManager:switchMode] 🟢 从其他模式切换到 OpenCode，设置 isCreatingNewChat=true，清除 sessions 和 messagesMap",
                );
            }

            // 通知扩展层模式已切换
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "sessionModeChanged",
                    mode,
                });
            }
        } finally {
            // 确保骨架屏至少显示 MIN_SWITCH_DURATION 毫秒
            const elapsed = Date.now() - switchStartTime;
            const remainingTime = Math.max(0, MIN_SWITCH_DURATION - elapsed);

            setTimeout(() => {
                set({ isSwitching: false });
            }, remainingTime);
        }
    },

    createNewSession: async (mode) => {
        // 如果当前模式与目标模式不同，先切换
        const { activeMode } = get();
        if (activeMode !== mode) {
            await get().switchMode(mode);
            // 等待模式切换完成（isSwitching 变为 false）
            await new Promise<void>((resolve) => {
                const checkSwitching = () => {
                    if (!get().isSwitching) {
                        resolve();
                    } else {
                        setTimeout(checkSwitching, 50);
                    }
                };
                // 初始检查可能已经完成
                if (!get().isSwitching) {
                    resolve();
                } else {
                    setTimeout(checkSwitching, 50);
                }
            });
        }

        // 对于 OpenCode 模式，创建空白新会话
        if (mode === SessionMode.OPENCODE) {
            // R4.5 修复：不再调用 clearAllTabs()，保留已有并行会话 tab
            // 仅清空当前活跃会话标志，让用户回到能力中心首页
            const store = useOpenCodeStore.getState();
            store.setPendingSession(null);
            store.setIsCreatingNewChat(true);
            store.setHasRequestedSession(true);
            store.setCurrentSessionId(null);
            store.setActiveTabId(null);
            console.log("[SessionManager] OpenCode 模式：创建空白新会话，回到首页（保留已有 tab）");

            // 不立即创建会话，由 handleSendMessage 在发送第一条消息时创建
        } else {
            // Claude Code 模式直接创建会话
            console.log("[SessionManager] ClaudeCode 模式：创建新会话");
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "newSession",
                });
            }
        }
    },

    // ====================================================================
    // 会话 ID 管理
    // ====================================================================

    getCurrentSessionId: () => {
        const { activeMode, claudeCodeSessionId, openCodeSessionId } = get();
        return activeMode === SessionMode.OPENCODE ? openCodeSessionId : claudeCodeSessionId;
    },

    getActiveMode: () => {
        return get().activeMode;
    },

    setClaudeCodeSessionId: (sessionId) => {
        set({ claudeCodeSessionId: sessionId });
    },

    setOpenCodeSessionId: (sessionId) => {
        set({ openCodeSessionId: sessionId });
    },

    // ====================================================================
    // UI 控制
    // ====================================================================

    setShowModeSelector: (show) => {
        set({ showModeSelector: show });
    },

    setDefaultMode: (mode) => {
        set({ defaultMode: mode });
    },

    /** 外部事件（activeModeChanged）静默同步，不触发 switchMode 的副作用 */
    setModeSilently: (mode) => {
        set({ activeMode: mode });
    },

    // ====================================================================
    // 重置
    // ====================================================================

    reset: () => {
        // 保留默认模式设置
        const { defaultMode } = get();
        set({
            ...initialState,
            defaultMode,
        });
    },
}));

// ============================================================================
// Selectors
// ============================================================================

/**
 * 选择当前活动模式的订阅钩子
 */
export const useActiveMode = () => {
    return useSessionManagerStore((state) => state.activeMode);
};

/**
 * 选择是否正在切换模式的订阅钩子
 */
export const useIsSwitchingMode = () => {
    return useSessionManagerStore((state) => state.isSwitching);
};

/**
 * 选择模式选择器显示状态的订阅钩子
 */
export const useShowModeSelector = () => {
    return useSessionManagerStore((state) => state.showModeSelector);
};

/**
 * 选择默认模式的订阅钩子
 */
export const useDefaultMode = () => {
    return useSessionManagerStore((state) => state.defaultMode);
};

// ============================================================================
// Actions
// ============================================================================

/**
 * 打开模式选择对话框
 */
export const openModeSelector = () => {
    useSessionManagerStore.getState().setShowModeSelector(true);
};

/**
 * 关闭模式选择对话框
 */
export const closeModeSelector = () => {
    useSessionManagerStore.getState().setShowModeSelector(false);
};

/**
 * 切换到 Claude Code 模式
 */
export const switchToClaudeCodeMode = () => {
    return useSessionManagerStore.getState().switchMode(SessionMode.CLAUDE_CODE);
};

/**
 * 切换到 OpenCode 模式
 */
export const switchToOpenCodeMode = () => {
    return useSessionManagerStore.getState().switchMode(SessionMode.OPENCODE);
};

/**
 * 创建新的 Claude Code 会话
 */
export const createNewClaudeCodeSession = () => {
    return useSessionManagerStore.getState().createNewSession(SessionMode.CLAUDE_CODE);
};

/**
 * 创建新的 OpenCode 会话
 */
export const createNewOpenCodeSession = () => {
    return useSessionManagerStore.getState().createNewSession(SessionMode.OPENCODE);
};

// ============================================================================
// 初始化逻辑：处理 webview 重新加载时的目标模式
// ============================================================================

/**
 * 初始化目标模式
 * 当 webview 被重新加载时（通过 reloadWebviewWithMode），__TARGET_MODE__ 会被设置
 * 此时需要同步设置 isCreatingNewChat 标志，防止 ChatView 自动加载历史会话
 */
export async function initializeTargetMode(): Promise<void> {
    if (typeof window !== "undefined") {
        const targetMode = (window as any).__TARGET_MODE__;
        if (targetMode === "opencode") {
            console.log(
                "[SessionManager:initializeTargetMode] 🔵 检测到目标模式 OpenCode，设置 isCreatingNewChat=true",
            );
            useOpenCodeStore.getState().setIsCreatingNewChat(true);
            // 清除标志，防止后续重复初始化
            delete (window as any).__TARGET_MODE__;
        }
    }
}

// 延迟到所有模块初始化完成后再执行，避免 opencodeStore TDZ 错误
// （在 Vite 打包产物中，opencodeStore 是 const 变量，定义在 sessionManagerStore 之后）
queueMicrotask(() => {
    initializeTargetMode().catch((err) => {
        console.error("[SessionManager:initializeTargetMode] 初始化失败:", err);
    });
});
