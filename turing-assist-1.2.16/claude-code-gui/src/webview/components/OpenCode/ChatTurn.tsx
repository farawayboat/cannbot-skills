/**
 * OpenCode Chat Turn
 *
 * 单个消息轮次组件
 * 从 Palot apps/desktop/src/renderer/components/chat/chat-turn.tsx 适配
 *
 * @module components/OpenCode/ChatTurn
 */

import { Check, Copy, GitFork, User } from "lucide-react";
import React, { memo, useCallback, useEffect, useRef, useState } from "react";
import { OpenCodeMessage, OpenCodePartType } from "../../../shared/types/session";
import { cn } from "../../../shared/utils/cn";
import { useUIStore } from "../../stores/uiStore";
import { DiffPart } from "./parts/DiffPart";
import { FilePart } from "./parts/FilePart";
import { ImagePart } from "./parts/ImagePart";
import { ReasoningPart } from "./parts/ReasoningPart";
import { SkillPart } from "./parts/SkillPart";
import { TextPart } from "./parts/TextPart";
import { ToolPart } from "./parts/ToolPart";

// ============================================================================
// Types
// ============================================================================

export interface ChatTurnProps {
    /** 消息数据 */
    message: OpenCodeMessage;
    /** 是否是最后一条消息 */
    isLast?: boolean;
    /** 回答问题回调（用于 question 工具） */
    onAnswerQuestion?: (toolCallId: string, answers: string[][]) => void;
    /** Fork 回调（从指定消息处创建分支） */
    onFork?: (messageId: string) => void;
}

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 格式化时间戳
 */
function formatTimestamp(timestamp: number): string {
    const date = new Date(timestamp);
    const now = new Date();
    const diff = now.getTime() - date.getTime();

    // 小于1分钟
    if (diff < 60000) {
        return "刚刚";
    }
    // 小于1小时
    if (diff < 3600000) {
        return `${Math.floor(diff / 60000)} 分钟前`;
    }
    // 今天
    if (date.toDateString() === now.toDateString()) {
        return date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
    }
    // 其他
    return date.toLocaleDateString("zh-CN", { month: "short", day: "numeric" });
}

// ============================================================================
// Sub-Components
// ============================================================================

interface MessageHeaderProps {
    role: "user" | "assistant" | "system";
    userLabel: string | null;
}

const MessageHeader: React.FC<MessageHeaderProps> = ({ role, userLabel }) => {
    const isUser = role === "user";
    const isSystem = role === "system";

    // AI消息：不显示头部
    if (!isUser && !isSystem) {
        return null;
    }

    // 用户消息和系统消息：显示图标和标签
    // 用户消息：头像和用户名在气泡内部左对齐
    return (
        <div className={cn(
            "flex items-center gap-2 mb-2",
            isUser ? "justify-start" : "justify-start"  // 都左对齐
        )}>
            {/* 图标和标签 */}
            <div
                className={cn(
                    "flex items-center gap-1.5 text-xs font-medium",
                    isUser ? "text-primary" : "text-muted-foreground",
                )}
            >
                {isSystem ? (
                    <svg
                        className="w-3.5 h-3.5"
                        fill="none"
                        stroke="currentColor"
                        viewBox="0 0 24 24"
                    >
                        <path
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            strokeWidth={2}
                            d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                        />
                    </svg>
                ) : (
                    <User className="w-3.5 h-3.5" />
                )}
                {/* 文字标签 */}
                <span>{isSystem ? "系统" : (userLabel || "你")}</span>
            </div>
        </div>
    );
};

// ============================================================================
// Main Component
// ============================================================================

/**
 * ChatTurn 组件 - 使用 React.memo 优化性能
 * 自定义比较函数避免不必要的重新渲染
 */
const ChatTurnComponent: React.FC<ChatTurnProps> = ({ message, isLast, onAnswerQuestion, onFork }) => {
    const [copied, setCopied] = useState(false);
    // 每个 reasoning part 单独管理展开状态，用 Set 存储 id
    const [expandedReasoningIds, setExpandedReasoningIds] = useState<Set<string>>(new Set());
    // 记录之前的状态，用于检测状态变化
    const prevStatusRef = useRef(message.status);

    // 从 uiStore 获取用户名
    const userLabel = useUIStore((state) => state.userLabel);

    const isUser = message.role === "user";
    const isSystem = message.role === "system";

    // 判断是否已停止（assistant 消息且状态为 stopped）
    const isStopped = !isUser && !isSystem && message.status === 'stopped';
    // 判断是否已完成（非 streaming 状态）
    const isCompleted = !isUser && !isSystem && (message.status === 'completed' || message.status === 'stopped');

    // 检查AI消息是否有可显示的内容
    // 只有当有 TEXT, REASONING, TOOL, SKILL, FILE, IMAGE, DIFF 类型的内容时才显示
    // 注意：空数组 [] 或 parts 为 undefined/null 时，hasVisibleContent 为 false
    const hasVisibleContent = (() => {
        // 如果 parts 不是数组或为空，返回 false
        if (!Array.isArray(message.parts) || message.parts.length === 0) {
            return false;
        }
        // 检查是否有可见类型的 part
        return message.parts.some((p) => {
            // 防御性检查：确保 p 存在且有有效的 type
            if (!p || typeof p.type !== 'string') {
                console.warn('[ChatTurn] 无效的 part:', p);
                return false;
            }
            const isVisible = (
                p.type === OpenCodePartType.TEXT ||
                p.type === OpenCodePartType.REASONING ||
                p.type === OpenCodePartType.TOOL ||
                p.type === OpenCodePartType.SKILL ||
                p.type === OpenCodePartType.FILE ||
                p.type === OpenCodePartType.IMAGE ||
                p.type === OpenCodePartType.DIFF
            );
            return isVisible;
        });
    })();

    // 当消息从 streaming 变为 completed/stopped 时，自动收起所有思考过程
    // 注意：useEffect 必须在条件返回语句之前调用，以遵守 React Hooks 规则
    useEffect(() => {
        if (prevStatusRef.current === 'streaming' && isCompleted) {
            setExpandedReasoningIds(new Set()); // 清空所有展开状态
        }
        prevStatusRef.current = message.status;
    }, [message.status, isCompleted]);

    // 检查某个 reasoning part 是否展开
    // 在 streaming 过程中，默认展开，但用户可以手动折叠；消息完成后，根据 Set 中的状态决定
    const isReasoningExpanded = useCallback((partId: string) => {
        // 检查用户是否手动操作过这个 reasoning part
        const hasUserToggled = expandedReasoningIds.has(partId) || expandedReasoningIds.has(`collapsed-${partId}`);

        if (message.status === 'streaming') {
            // 如果用户手动操作过，则按照用户的选择
            if (hasUserToggled) {
                return expandedReasoningIds.has(partId);
            }
            // 否则默认展开
            return true;
        }
        // 消息完成后，根据 Set 中的状态决定
        return expandedReasoningIds.has(partId);
    }, [expandedReasoningIds, message.status]);

    // 切换单个 reasoning part 的展开状态（支持 streaming 过程中的手动操作）
    // 注意：useCallback 必须在条件返回语句之前调用，以遵守 React Hooks 规则
    const toggleReasoningExpand = useCallback((partId: string) => {
        setExpandedReasoningIds(prev => {
            const newSet = new Set(prev);

            // 判断当前是否展开（使用与 isReasoningExpanded 相同的逻辑）
            const hasUserToggled = prev.has(partId) || prev.has(`collapsed-${partId}`);
            let isCurrentlyExpanded: boolean;

            if (message.status === 'streaming') {
                // streaming 过程中，如果用户操作过，按照用户的选择；否则默认展开
                isCurrentlyExpanded = hasUserToggled ? prev.has(partId) : true;
            } else {
                // 消息完成后，根据 Set 中的状态决定
                isCurrentlyExpanded = prev.has(partId);
            }

            if (isCurrentlyExpanded) {
                // 当前展开，用户要折叠
                newSet.delete(partId);
                // 标记为用户手动折叠（用于 streaming 过程中记住用户的选择）
                newSet.add(`collapsed-${partId}`);
            } else {
                // 当前折叠，用户要展开
                newSet.add(partId);
                // 移除折叠标记
                newSet.delete(`collapsed-${partId}`);
            }
            return newSet;
        });
    }, [message.status]);

    // 处理复制
    const handleCopy = useCallback(() => {
        const text = message.parts
            .filter((p) => p.type === OpenCodePartType.TEXT)
            .map((p) => (p as any).text)
            .join("\n");

        if (text) {
            navigator.clipboard.writeText(text);
            setCopied(true);
            setTimeout(() => setCopied(false), 2000);
        }
    }, [message.parts]);

    // 判断是否正在流式输出（streaming 状态）
    const isStreaming = !isUser && !isSystem && message.status === 'streaming';

    // AI消息没有可显示内容但正在流式输出时：显示加载动画（无气泡）
    if (!isUser && !isSystem && !hasVisibleContent && isStreaming) {
        return (
            <div className="flex w-full items-start">
                {/* 只显示加载动画，无气泡 */}
                <div className="flex items-center gap-2 text-orange-400 text-sm">
                    <span className="flex items-center gap-1">
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }}></span>
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }}></span>
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }}></span>
                    </span>
                    <span className="animate-pulse">正在执行</span>
                </div>
            </div>
        );
    }

    // AI消息没有可显示内容且不在流式输出：
    // 如果是已停止状态，显示"已停止生成"提示
    // 否则不渲染
    if (!isUser && !isSystem && !hasVisibleContent && !isStreaming) {
        if (isStopped) {
            return (
                <div className="flex w-full items-start">
                    <div className="text-xs text-muted-foreground italic">
                        (已停止生成)
                    </div>
                </div>
            );
        }
        return null;
    }

    return (
        <div
            className={cn(
                "group flex w-full flex-col gap-2",
                isUser ? "items-end" : "items-start",
            )}
        >
            {/* 消息容器 */}
            <div
                className={cn(
                    "flex min-w-0 flex-col gap-2 overflow-hidden text-sm",
                    // 用户消息：玻璃态 + 右对齐 + 固定宽度40%
                    isUser && "message message-user px-4 py-3 max-w-[90%]",
                    // 助手消息：玻璃态 + 左对齐 + 固定宽度80%
                    !isUser && !isSystem && "message message-assistant w-[90%]",
                    // 系统消息：特殊样式
                    isSystem && "message glass border-yellow-500/30 bg-yellow-500/10 px-4 py-3",
                )}
            >
                <MessageHeader
                    role={message.role}
                    userLabel={userLabel}
                />

                {/* 消息部件 */}
                <div
                    className={cn(
                        "space-y-3",
                        !isUser && "text-foreground",
                    )}
                >
                    {Array.isArray(message.parts) && message.parts.map((part, index) => {
                        // 防御性检查：确保 part 有效
                        if (!part || !part.type) {
                            console.warn('[ChatTurn] 跳过无效 part:', { index, part });
                            return null;
                        }

                        // 跳过内部控制部件（step-start, step-finish 等）
                        // 这些部件用于内部逻辑结构，不需要单独渲染
                        if (
                            part.type === OpenCodePartType.STEP_START ||
                            part.type === OpenCodePartType.STEP_FINISH ||
                            part.type === OpenCodePartType.STEP_FAILED
                        ) {
                            return null;
                        }

                        try {
                            switch (part.type) {
                                case OpenCodePartType.TEXT:
                                    return (
                                        <TextPart
                                            key={part.id || `text-${index}`}
                                            part={part as any}
                                            isUser={isUser}
                                        />
                                    );
                                case OpenCodePartType.REASONING:
                                    // 检查 reasoning 内容是否为空
                                    const reasoningPart = part as any;
                                    const hasReasoningContent = reasoningPart.text?.trim()?.replace("[REDACTED]", "").trim();
                                    if (!hasReasoningContent) {
                                        return null;
                                    }
                                    return (
                                        <ReasoningPart
                                            key={part.id || `reasoning-${index}`}
                                            part={reasoningPart}
                                            expanded={isReasoningExpanded(part.id)}
                                            onToggle={() => toggleReasoningExpand(part.id)}
                                        />
                                    );
                                case OpenCodePartType.TOOL:
                                    return (
                                        <ToolPart
                                            key={part.id || `tool-${index}`}
                                            part={part as any}
                                            onAnswerQuestion={onAnswerQuestion}
                                            messageStatus={message.status}
                                        />
                                    );
                                case OpenCodePartType.SKILL:
                                    return (
                                        <SkillPart
                                            key={part.id || `skill-${index}`}
                                            part={part as any}
                                            messageStatus={message.status}
                                        />
                                    );
                                case OpenCodePartType.DIFF:
                                    return (
                                        <DiffPart
                                            key={part.id || `diff-${index}`}
                                            part={part as any}
                                        />
                                    );
                                case OpenCodePartType.FILE:
                                    return (
                                        <FilePart
                                            key={part.id || `file-${index}`}
                                            part={part as any}
                                        />
                                    );
                                case OpenCodePartType.IMAGE:
                                    return (
                                        <ImagePart
                                            key={part.id || `image-${index}`}
                                            part={part as any}
                                        />
                                    );
                                default:
                                    return null;
                            }
                        } catch (error) {
                            return null;
                        }
                    })}
                </div>

                {/* 停止提示 */}
                {isStopped && (
                    <div className="text-xs text-muted-foreground italic mt-1">
                        (已停止生成)
                    </div>
                )}
            </div>

            {/* AI消息：操作按钮和时间标签在消息容器外部左下角（仅完成后显示） */}
            {/* 流式输出时显示加载动画 */}
            {!isUser && !isSystem && isStreaming && (
                <div className="flex items-center gap-2 -mt-4 text-orange-400 text-sm">
                    <span className="flex items-center gap-1">
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }}></span>
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }}></span>
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }}></span>
                    </span>
                    <span className="animate-pulse">正在执行</span>
                </div>
            )}

            {/* 完成后显示按钮和时间标签 */}
            {!isUser && !isSystem && isCompleted && (
                <div className="flex items-center gap-2 -mt-4">
                    {/* 操作按钮 */}
                    <div className="flex items-center gap-1 rounded-md px-1">
                        {/* 复制按钮 */}
                        <button
                            onClick={handleCopy}
                            className="p-1 hover:bg-gray-500/20 rounded transition-colors"
                        >
                            {copied ? (
                                <Check className="w-3.5 h-3.5 text-green-500" />
                            ) : (
                                <Copy className="w-3.5 h-3.5" />
                            )}
                        </button>
                        {/* Fork 按钮 */}
                        {onFork && (
                            <button
                                onClick={() => onFork(message.id)}
                                className="p-1 hover:bg-gray-500/20 rounded transition-colors"
                                title="从此处创建分支"
                            >
                                <GitFork className="w-3.5 h-3.5" />
                            </button>
                        )}
                    </div>
                    {/* 时间标签 */}
                    <span className="text-[10px] text-muted-foreground/60">
                        {formatTimestamp(message.timestamp)}
                    </span>
                </div>
            )}

            {/* 用户消息：操作按钮和时间标签在消息容器外部右下角 */}
            {isUser && (
                <div className="flex items-center gap-2 -mt-4">
                    {/* 操作按钮 */}
                    <div className="flex items-center gap-1 rounded-md px-1">
                        {/* 复制按钮 */}
                        <button
                            onClick={handleCopy}
                            className="p-1 hover:bg-gray-500/20 rounded transition-colors"
                        >
                            {copied ? (
                                <Check className="w-3.5 h-3.5 text-green-500" />
                            ) : (
                                <Copy className="w-3.5 h-3.5" />
                            )}
                        </button>
                        {/* Fork 按钮 */}
                        {onFork && (
                            <button
                                onClick={() => onFork(message.id)}
                                className="p-1 hover:bg-gray-500/20 rounded transition-colors"
                                title="从此处创建分支"
                            >
                                <GitFork className="w-3.5 h-3.5" />
                            </button>
                        )}
                    </div>
                    {/* 时间标签 */}
                    <span className="text-[10px] text-muted-foreground/60">
                        {formatTimestamp(message.timestamp)}
                    </span>
                </div>
            )}
        </div>
    );
};

/**
 * 自定义比较函数 - 只有当关键 props 变化时才重新渲染
 */
const areEqual = (prevProps: ChatTurnProps, nextProps: ChatTurnProps): boolean => {
    // 消息引用相同，无需重新渲染
    if (prevProps.message === nextProps.message) {
        return true;
    }

    // 检查消息 ID 和状态
    if (prevProps.message.id !== nextProps.message.id) {
        return false;
    }

    if (prevProps.message.status !== nextProps.message.status) {
        return false;
    }

    // 检查 isLast
    if (prevProps.isLast !== nextProps.isLast) {
        return false;
    }

    // 检查 parts 引用或内容
    if (prevProps.message.parts !== nextProps.message.parts) {
        // parts 引用不同，检查长度
        if (prevProps.message.parts.length !== nextProps.message.parts.length) {
            return false;
        }
        // 检查最后一个 part 的内容（流式更新时通常只有最后一个 part 变化）
        const prevLastPart = prevProps.message.parts[prevProps.message.parts.length - 1];
        const nextLastPart = nextProps.message.parts[nextProps.message.parts.length - 1];
        if (prevLastPart !== nextLastPart) {
            return false;
        }
    }

    // 检查回调函数引用
    if (prevProps.onAnswerQuestion !== nextProps.onAnswerQuestion) {
        return false;
    }

    if (prevProps.onFork !== nextProps.onFork) {
        return false;
    }

    return true;
};

/**
 * 使用 memo 包装的 ChatTurn 组件
 */
export const ChatTurn = memo(ChatTurnComponent, areEqual);

export default ChatTurn;
