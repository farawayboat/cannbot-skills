import React from "react";
import type { Message } from "../App";
import { ModeSwitcher } from "../shared/ModeSwitcher";
import type { TodoItem } from "../Tools";
import { TodoDisplay } from "../Tools";
import { JourneyTimeline } from "./JourneyTimeline";
import { MessageInput } from "./MessageInput";
import { ModeTag } from "./ModeTag";
import { TeamProgressBar } from "./TeamProgressBar";

interface ChatContainerProps {
    messages: Message[];
    isProcessing: boolean;
    todos: TodoItem[];
    currentModel: string;
    planMode: boolean;
    thinkingMode: boolean;
    yoloMode: boolean;
    sessionId?: string | null;
    // Processing stats
    requestStartTime?: number | null;
    totalTokens?: number;
    // sessionCostUsd?: number;  // 隐藏成本显示
    lastDurationMs?: number | null;
    onSendMessage: (content: string, attachments?: unknown[]) => void;
    onStop: () => void;
    onModelChange: (model: string) => void;
    onPlanModeToggle: () => void;
    onThinkingModeToggle: () => void;
    onYoloModeToggle: () => void;
    onMcpAction: () => void;
    // Claude CLI 状态
    claudeCliStatus?: {
        installed: boolean | null;
        checking: boolean;
    };
    onRecheckCli?: () => void;
}

export const ChatContainer: React.FC<ChatContainerProps> = ({
    messages,
    isProcessing,
    todos,
    currentModel,
    planMode,
    thinkingMode,
    yoloMode,
    onSendMessage,
    onStop,
    onModelChange,
    onPlanModeToggle,
    onThinkingModeToggle,
    onYoloModeToggle,
    onMcpAction,
    sessionId,
    requestStartTime,
    totalTokens = 0,
    // sessionCostUsd = 0,  // 隐藏成本显示
    lastDurationMs,
    claudeCliStatus,
    onRecheckCli,
}) => {
    const showEmptyState = messages.length === 0;

    // Storage key for persisting duration
    const DURATION_STORAGE_KEY = sessionId
        ? `claude-code-gui-duration-${sessionId}`
        : "claude-code-gui-duration-global";

    // Track the request start time when it begins processing
    const [savedStartTime, setSavedStartTime] = React.useState<number | null>(null);

    // Initialize local duration from localStorage
    const [localDurationMs, setLocalDurationMs] = React.useState<number | null>(null);

    // Track elapsed time while processing
    const [elapsedMs, setElapsedMs] = React.useState(0);

    // Reload duration when session changes or when sessionId becomes available
    React.useEffect(() => {
        try {
            const saved = localStorage.getItem(DURATION_STORAGE_KEY);
            // Reset to the saved value (or null if no saved value)
            setLocalDurationMs(saved ? parseInt(saved, 10) : null);
        } catch {
            setLocalDurationMs(null);
        }
    }, [DURATION_STORAGE_KEY]);

    // Track elapsed time while processing
    React.useEffect(() => {
        if (!isProcessing || !requestStartTime) {
            setElapsedMs(0);
            return;
        }

        const tick = () => {
            setElapsedMs(Date.now() - requestStartTime);
        };

        tick();
        const interval = setInterval(tick, 200);
        return () => clearInterval(interval);
    }, [isProcessing, requestStartTime]);

    // When processing starts, save the start time
    React.useEffect(() => {
        if (isProcessing && requestStartTime) {
            setSavedStartTime(requestStartTime);
            setLocalDurationMs(null);
        } else if (!isProcessing && savedStartTime) {
            // When processing ends, calculate the duration
            const duration = Date.now() - savedStartTime;
            setLocalDurationMs(duration);
            // Persist to localStorage
            try {
                localStorage.setItem(DURATION_STORAGE_KEY, duration.toString());
            } catch {
                // Ignore localStorage errors
            }
        }
    }, [isProcessing, requestStartTime, savedStartTime, DURATION_STORAGE_KEY]);

    // Use lastDurationMs from Claude if available, otherwise use our calculated/stored duration
    const displayDurationMs = lastDurationMs || localDurationMs;

    // Show stats when not processing and we have data
    const showStats =
        !isProcessing && messages.length > 0 && (displayDurationMs || totalTokens > 0); // sessionCostUsd 隐藏

    // CLI 状态判断
    const { installed, checking } = claudeCliStatus || { installed: null, checking: false };

    // 输入框禁用条件：处理中 或 CLI 检测中 或 CLI 未安装
    const inputDisabled = isProcessing || checking || installed === false;

    // 禁用时的 placeholder 提示
    const disabledPlaceholder = checking
        ? "正在检测 Claude CLI..."
        : installed === false
          ? "请先安装 Claude CLI"
          : undefined;

    return (
        <div className="flex flex-col flex-1 overflow-hidden">
            <div className="px-4 md:px-6 pt-2">
                <TeamProgressBar />
            </div>
            <div className="flex-1 overflow-y-auto scroll-smooth">
                <JourneyTimeline
                    messages={messages}
                    isProcessing={isProcessing}
                    showEmptyState={showEmptyState}
                    onAction={onSendMessage}
                    claudeCliStatus={claudeCliStatus}
                    onRecheckCli={onRecheckCli}
                />
            </div>

            <div className="min-w-0 px-4 md:px-6 pb-4 pt-2">
                {isProcessing && todos.length > 0 && (
                    <div className="mb-3 glass rounded-xl bg-white/5 overflow-visible transition-all duration-300">
                        <TodoDisplay todos={todos} title="Tasks" defaultCollapsed={false} />
                    </div>
                )}

                <div className="flex flex-col gap-2">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                        <ModeTag onStop={isProcessing ? onStop : undefined} />
                        <ModeSwitcher currentMode="claude" disabled={isProcessing} />
                    </div>
                    <MessageInput
                        disabled={inputDisabled}
                        disabledPlaceholder={disabledPlaceholder}
                        isProcessing={isProcessing}
                        currentModel={currentModel}
                        planMode={planMode}
                        thinkingMode={thinkingMode}
                        yoloMode={yoloMode}
                        onSendMessage={onSendMessage}
                        onStop={onStop}
                        onModelChange={onModelChange}
                        onPlanModeToggle={onPlanModeToggle}
                        onThinkingModeToggle={onThinkingModeToggle}
                        onYoloModeToggle={onYoloModeToggle}
                        onMcpAction={onMcpAction}
                        sessionId={sessionId}
                    />
                </div>
            </div>
        </div>
    );
};

export default ChatContainer;
