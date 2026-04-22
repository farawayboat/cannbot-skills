/**
 * OpenCode Chat Turn
 *
 * 单个消息轮次组件
 * 从 Palot apps/desktop/src/renderer/components/chat/chat-turn.tsx 适配
 *
 * @module components/OpenCode/ChatTurn
 */

import { Check, Copy, GitFork, Trash2, User } from "lucide-react";
import React, { memo, useCallback, useEffect, useState } from "react";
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
    /** 删除消息回调 */
    onDeleteMessage?: (messageId: string) => void;
    /** 删除消息部分回调 */
    onDeletePart?: (messageId: string, partId: string) => void;
}

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 格式化时间戳 - 显示精确时间（时:分:秒）
 */
function formatTimestamp(timestamp: number): string {
    const date = new Date(timestamp);
    return date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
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
const ChatTurnComponent: React.FC<ChatTurnProps> = ({ message, isLast, onAnswerQuestion, onFork, onDeleteMessage, onDeletePart }) => {
    const [copied, setCopied] = useState(false);
    // 用户手动操作过的 reasoning part（存储用户主动设置的状态：展开或折叠）
    const [userToggledReasoningIds, setUserToggledReasoningIds] = useState<Map<string, boolean>>(new Map());
    // 自动折叠的 reasoning part id（由 time.end 触发）
    const [autoCollapsedReasoningIds, setAutoCollapsedReasoningIds] = useState<Set<string>>(new Set());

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

    // 当某个 reasoning part 的 time.end 有值时，自动折叠该思考块（保留用户选择）
    useEffect(() => {
        // 只在 streaming 状态下处理
        if (message.status !== 'streaming') return;

        // 遍历所有 reasoning parts，检查 time.end
        const newAutoCollapsed = new Set<string>();
        message.parts.forEach((part) => {
            if (part.type === OpenCodePartType.REASONING) {
                const reasoningPart = part as any;
                const partId = part.id;

                // 如果 time.end 有值，且用户没有手动操作过，则自动折叠
                if (reasoningPart.time?.end && !userToggledReasoningIds.has(partId)) {
                    newAutoCollapsed.add(partId);
                }
            }
        });

        // 更新自动折叠状态（只添加新的，不移除已有的）
        if (newAutoCollapsed.size > 0) {
            setAutoCollapsedReasoningIds(prev => {
                const combined = new Set(prev);
                newAutoCollapsed.forEach(id => combined.add(id));
                return combined;
            });
        }
    }, [message.parts, message.status, userToggledReasoningIds]);

    // 检查某个 reasoning part 是否展开
    const isReasoningExpanded = useCallback((partId: string) => {
        // 1. 如果用户手动操作过，按用户的选择
        if (userToggledReasoningIds.has(partId)) {
            return userToggledReasoningIds.get(partId) === true;
        }
        // 2. 如果自动折叠过，则折叠
        if (autoCollapsedReasoningIds.has(partId)) {
            return false;
        }
        // 3. 默认展开
        return true;
    }, [userToggledReasoningIds, autoCollapsedReasoningIds]);

    // 切换单个 reasoning part 的展开状态
    const toggleReasoningExpand = useCallback((partId: string) => {
        setUserToggledReasoningIds(prev => {
            const newMap = new Map(prev);
            const currentExpanded = isReasoningExpanded(partId);
            newMap.set(partId, !currentExpanded);
            return newMap;
        });
    }, [isReasoningExpanded]);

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
                    <div className="flex items-center gap-2 text-xs text-[var(--ayu-ui-fg)]">
                        <span className="w-1.5 h-1.5 rounded-full bg-[var(--ayu-accent)]/40" />
                        <span>已停止生成</span>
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
                                            onDelete={onDeletePart ? () => onDeletePart(message.id, part.id) : undefined}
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
                                            showDelete={!!onDeletePart}
                                            onDelete={onDeletePart ? () => onDeletePart(message.id, part.id) : undefined}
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
                    <div className="flex items-center gap-2 text-xs text-[var(--ayu-ui-fg)] mt-1">
                        <span className="w-1.5 h-1.5 rounded-full bg-[var(--ayu-accent)]/40" />
                        <span>已停止生成</span>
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
                        {/* 删除消息按钮 */}
                        {onDeleteMessage && (
                            <button
                                onClick={() => onDeleteMessage(message.id)}
                                className="p-1 hover:bg-red-500/20 rounded transition-colors text-muted-foreground hover:text-red-500"
                                title="删除此消息"
                            >
                                <Trash2 className="w-3.5 h-3.5" />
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
                        {/* 删除消息按钮 */}
                        {onDeleteMessage && (
                            <button
                                onClick={() => onDeleteMessage(message.id)}
                                className="p-1 hover:bg-red-500/20 rounded transition-colors text-muted-foreground hover:text-red-500"
                                title="删除此消息"
                            >
                                <Trash2 className="w-3.5 h-3.5" />
                            </button>
                        )}
                    </div>
                    {/* 时间标签 */}
                    <span className="text-[10px] text-muted-foreground/60">
                        {formatTimestamp(message.timestamp)}
                    </span>
                </div>
            )}

            {/* Session 结束分隔线 */}
            {isLast && isCompleted && (
                <div className="flex items-center gap-3 w-full py-4" style={{ animation: 'session-end-fade 0.5s ease-out' }}>
                    <div className="h-px flex-1 bg-[var(--ayu-border)]" />
                    <span className="text-[10px] text-[var(--ayu-ui-fg)] tracking-[0.15em] uppercase font-medium">
                        Session ended
                    </span>
                    <div className="h-px flex-1 bg-[var(--ayu-border)]" />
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
