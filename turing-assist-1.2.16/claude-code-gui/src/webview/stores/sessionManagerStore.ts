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

// ============================================================================
// Types
// ============================================================================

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

const initialState: SessionManagerState = {
    activeMode: SessionMode.CLAUDE_CODE,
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
                // 通知扩展层停止 OpenCode 会话
                if (typeof window !== "undefined" && (window as any).vscode) {
                    (window as any).vscode.postMessage({
                        type: "stopOpenCodeSession",
                    });
                }
            }

            // 切换到新模式
            set({ activeMode: mode });

            // 通知扩展层模式已切换
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "sessionModeChanged",
                    mode,
                });
            }
        } finally {
            set({ isSwitching: false });
        }
    },

    createNewSession: async (mode) => {
        const { isSwitching } = get();

        // 防止在切换过程中创建会话
        if (isSwitching) {
            return;
        }

        // 如果当前模式与目标模式不同，先切换
        const { activeMode } = get();
        if (activeMode !== mode) {
            await get().switchMode(mode);
        }

        // 对于 OpenCode 模式，先检查是否需要连接
        if (mode === SessionMode.OPENCODE) {
            // 通知扩展层先连接到 OpenCode 服务器，然后创建会话
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "opencode.connectAndCreateSession",
                });
            }
        } else {
            // Claude Code 模式直接创建会话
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
