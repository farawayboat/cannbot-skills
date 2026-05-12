import {
    ArrowRightLeft,
    Bot,
    Cpu,
    History,
    MessageSquarePlus,
    X
} from "lucide-react";
import React, { useCallback } from "react";
import type { SessionInfo } from "../App";
// import { useUsageStore } from "../../stores/usageStore";  // 禁用 API 速率限制功能
import { SessionMode } from "../../../shared/types/session";
import { useTranslation } from "../../hooks/useTranslation";
import { useChatStore } from "../../stores/chatStore";
import { useActiveMode } from "../../stores/sessionManagerStore";
import { useActiveExecutionStore } from "../../stores/activeExecutionStore";

// ============================================================================
// Constants
// ============================================================================

const HEADER_CONSTANTS = {
    APP_NAME: "CANNBot",
    ICON_SIZE: "w-4 h-4",
} as const;

// ============================================================================
// Types
// ============================================================================

type ButtonClickHandler = (event: React.MouseEvent<HTMLButtonElement>) => void;

export interface HeaderProps {
    session: SessionInfo | null;
    onNewChat: ButtonClickHandler;
    onSwitchMode?: ButtonClickHandler;
    onSwitchToCannbot?: ButtonClickHandler;
    onToggleHistory: ButtonClickHandler;
    isHistoryOpen?: boolean;
    onOpenUsage?: () => void;
    onShowConversationInProgressModal?: (actionType: "new_chat" | "open_history") => void;
}

export const Header: React.FC<HeaderProps> = ({
    session: _session,
    onNewChat,
    onSwitchMode,
    onSwitchToCannbot,
    onToggleHistory,
    isHistoryOpen = false,
    onOpenUsage,
    onShowConversationInProgressModal,
}): React.JSX.Element => {
    const { t } = useTranslation();
    const { APP_NAME, ICON_SIZE } = HEADER_CONSTANTS;
    // const usageData = useUsageStore((state) => state.data);  // 禁用 API 速率限制功能
    // const isRefreshing = useUsageStore((state) => state.isRefreshing);  // 禁用 API 速率限制功能
    const isProcessing = useChatStore((state) => state.isProcessing);

    const activeMode = useActiveMode();
    // activeExecutionStore 在 HomeShell 点 Team 时 Optimistic 设值，
    // 不依赖组件的 mount 时机，永远可用
    const activeTeam = useActiveExecutionStore((s) => s.team);
    const execMode = useActiveExecutionStore((s) => s.mode);
    const isOpenCodeMode =
        activeMode === SessionMode.OPENCODE ||
        !!activeTeam ||
        execMode === "team" ||
        execMode === "agent" ||
        execMode === "ask";

    // OpenCode 模式下允许并行会话，不应被 isProcessing 阻拦
    const isDisabled = !isOpenCodeMode && isProcessing;

    // const usageRatio = ...;  // 禁用 API 速率限制功能
    // const usagePercentage = ...;  // 禁用 API 速率限制功能
    // const usagePercentageLabel = ...;  // 禁用 API 速率限制功能
    // const usagePercentageWidth = ...;  // 禁用 API 速率限制功能
    // const resetLabel = ...;  // 禁用 API 速率限制功能

    // const isLoading = ...;  // 禁用 API 速率限制功能

    const handleNewChatClick = useCallback(
        (event: React.MouseEvent<HTMLButtonElement>) => {
            if (isDisabled) {
                event.preventDefault();
                event.stopPropagation();
                onShowConversationInProgressModal?.("new_chat");
            } else {
                onNewChat(event);
            }
        },
        [isDisabled, onNewChat, onShowConversationInProgressModal],
    );

    const handleHistoryClick = useCallback(
        (event: React.MouseEvent<HTMLButtonElement>) => {
            if (!isDisabled) {
                onToggleHistory(event);
            }
        },
        [isDisabled, onToggleHistory],
    );

    return (
        <header className="relative z-50 flex flex-col glass border-b border-white/5 backdrop-blur-xl">
            <div className="flex items-center justify-between px-5 py-3">
                <div className="flex items-center gap-4">
                    <div className="flex items-center gap-3">
                        <div className="flex flex-col">
                            <div className="flex items-center gap-2">
                                <h1 className="text-sm font-bold tracking-tight text-white/90">
                                    {APP_NAME}
                                </h1>
                                {/* 模式指示器 */}
                                <div
                                    className={`mode-indicator ${isOpenCodeMode ? "bg-blue-500/20 text-blue-400" : "bg-orange-500/20 text-orange-400"}`}
                                >
                                    {isOpenCodeMode ? (
                                        <>
                                            <Bot className="w-3 h-3" />
                                            <span>OpenCode</span>
                                        </>
                                    ) : (
                                        <>
                                            <Cpu className="w-3 h-3" />
                                            <span>Claude Code</span>
                                        </>
                                    )}
                                </div>
                            </div>
                        </div>
                    </div>

                    {/* Loading spinner and Usage Progress Bar removed - API rate limit feature disabled */}
                </div>

                <div className="flex items-center gap-2 -mt-2">
                    <button
                        onClick={handleHistoryClick}
                        className={`btn-icon ${isHistoryOpen ? "bg-white/10 text-white" : ""} ${isDisabled ? "opacity-50 cursor-not-allowed pointer-events-none" : ""}`}
                        title={
                            isHistoryOpen
                                ? t("COMPONENTS.HEADER.TOOLTIPS.CLOSE_HISTORY")
                                : t("COMPONENTS.HEADER.TOOLTIPS.OPEN_HISTORY")
                        }
                        disabled={isDisabled}
                    >
                        {isHistoryOpen ? (
                            <X className={ICON_SIZE} />
                        ) : (
                            <History className={ICON_SIZE} />
                        )}
                    </button>

                    <div className="h-6 w-px bg-white/10 mx-1" />

                    {/* 模式切换按钮 */}
                    <button
                        onClick={onSwitchMode}
                        className={`btn-icon ${isDisabled ? "opacity-50 cursor-not-allowed pointer-events-none" : ""}`}
                        title={t("COMPONENTS.HEADER.TOOLTIPS.SWITCH_MODE")}
                        disabled={isDisabled}
                    >
                        <ArrowRightLeft className={ICON_SIZE} />
                    </button>

                    <div className="h-6 w-px bg-white/10 mx-1" />

                    {/* Switch Back to CANNBot Button */}
                    <button
                        onClick={onSwitchToCannbot}
                        className={`btn-icon ${isDisabled ? "opacity-50 cursor-not-allowed pointer-events-none" : ""}`}
                        title="Switch back to CANNBot"
                        disabled={isDisabled}
                    >
                        <Cpu className={ICON_SIZE} />
                    </button>

                    <div className="h-6 w-px bg-white/10 mx-1" />

                    <button
                        onClick={handleNewChatClick}
                        className="btn-icon"
                        title={t("COMPONENTS.HEADER.TOOLTIPS.NEW_CHAT")}
                    >
                        <MessageSquarePlus className={ICON_SIZE} />
                    </button>
                </div>
            </div>
        </header>
    );
};

export default Header;
