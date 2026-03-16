/**
 * OpenCode Chat Turn
 *
 * 单个消息轮次组件
 * 从 Palot apps/desktop/src/renderer/components/chat/chat-turn.tsx 适配
 *
 * @module components/OpenCode/ChatTurn
 */

import { Bot, Check, Copy, User } from "lucide-react";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { OpenCodeMessage, OpenCodePartType } from "../../../shared/types/session";
import { cn } from "../../../shared/utils/cn";
import { useUIStore } from "../../stores/uiStore";
import { DiffPart } from "./parts/DiffPart";
import { FilePart } from "./parts/FilePart";
import { ImagePart } from "./parts/ImagePart";
import { ReasoningPart } from "./parts/ReasoningPart";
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
    timestamp: number;
    onCopy?: () => void;
    copied?: boolean;
    isThinking?: boolean;
    userLabel?: string;
}

const MessageHeader: React.FC<MessageHeaderProps> = ({ role, timestamp, onCopy, copied, isThinking, userLabel }) => {
    const isUser = role === "user";
    const isSystem = role === "system";

    return (
        <div className="flex items-center gap-2 mb-2">
            {/* 保留图标 */}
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
                ) : isUser ? (
                    <User className="w-3.5 h-3.5" />
                ) : (
                    <Bot className="w-3.5 h-3.5" />
                )}
                {/* 文字标签 */}
                <span>{isSystem ? "系统" : isUser ? (userLabel || "你") : "OpenCode"}</span>
                {/* 思考中指示器 */}
                {isThinking && !isUser && (
                    <span className="flex items-center gap-1 text-orange-400 animate-pulse">
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }}></span>
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }}></span>
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }}></span>
                        <span className="ml-0.5">思考中...</span>
                    </span>
                )}
            </div>
            <span className="text-xs text-muted-foreground">{formatTimestamp(timestamp)}</span>
            {!isUser && onCopy && (
                <button
                    onClick={onCopy}
                    className="ml-auto opacity-0 hover:opacity-100 transition-opacity p-1 hover:bg-muted rounded"
                >
                    {copied ? (
                        <Check className="w-3.5 h-3.5 text-green-500" />
                    ) : (
                        <Copy className="w-3.5 h-3.5" />
                    )}
                </button>
            )}
        </div>
    );
};

// ============================================================================
// Main Component
// ============================================================================

export const ChatTurn: React.FC<ChatTurnProps> = ({ message, isLast, onAnswerQuestion }) => {
    const [copied, setCopied] = useState(false);
    // 每个 reasoning part 单独管理展开状态，用 Set 存储 id
    const [expandedReasoningIds, setExpandedReasoningIds] = useState<Set<string>>(new Set());
    // 记录之前的状态，用于检测状态变化
    const prevStatusRef = useRef(message.status);

    const isUser = message.role === "user";
    const isSystem = message.role === "system";
    const userLabel = useUIStore((state) => state.userLabel);

    // 判断是否正在思考（assistant 消息且状态为 streaming，不包括 stopped）
    const isThinking = !isUser && !isSystem && message.status === 'streaming';
    // 判断是否已停止（assistant 消息且状态为 stopped）
    const isStopped = !isUser && !isSystem && message.status === 'stopped';
    // 判断是否已完成（非 streaming 状态）
    const isCompleted = !isUser && !isSystem && (message.status === 'completed' || message.status === 'stopped');

    // 当消息从 streaming 变为 completed/stopped 时，自动收起所有思考过程
    useEffect(() => {
        if (prevStatusRef.current === 'streaming' && isCompleted) {
            setExpandedReasoningIds(new Set()); // 清空所有展开状态
        }
        prevStatusRef.current = message.status;
    }, [message.status, isCompleted]);

    // 切换单个 reasoning part 的展开状态
    const toggleReasoningExpand = useCallback((partId: string) => {
        setExpandedReasoningIds(prev => {
            const newSet = new Set(prev);
            if (newSet.has(partId)) {
                newSet.delete(partId);
            } else {
                newSet.add(partId);
            }
            return newSet;
        });
    }, []);

    // 检查某个 reasoning part 是否展开
    // 在 streaming 过程中，默认展开；消息完成后，根据 Set 中的状态决定
    const isReasoningExpanded = useCallback((partId: string) => {
        // 如果消息还在 streaming，默认展开
        if (message.status === 'streaming') {
            return true;
        }
        // 消息完成后，根据 Set 中的状态决定
        return expandedReasoningIds.has(partId);
    }, [expandedReasoningIds, message.status]);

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
                    // 用户消息：玻璃态 + 右对齐
                    isUser && "message message-user px-4 py-3",
                    // 助手消息：玻璃态 + 左对齐
                    !isUser && !isSystem && "message message-assistant max-w-[95%]",
                    // 系统消息：特殊样式
                    isSystem && "message glass border-yellow-500/30 bg-yellow-500/10 px-4 py-3",
                )}
            >
                <MessageHeader
                    role={message.role}
                    timestamp={message.timestamp}
                    onCopy={!isUser ? handleCopy : undefined}
                    copied={copied}
                    isThinking={isThinking}
                    userLabel={userLabel ?? undefined}
                />

                {/* 消息部件 */}
                <div
                    className={cn(
                        "space-y-3",
                        !isUser && "text-foreground",
                    )}
                >
                    {message.parts.map((part, index) => {
                        // 跳过内部控制部件（step-start, step-finish 等）
                        // 这些部件用于内部逻辑结构，不需要单独渲染
                        if (
                            part.type === OpenCodePartType.STEP_START ||
                            part.type === OpenCodePartType.STEP_FINISH ||
                            part.type === OpenCodePartType.STEP_FAILED
                        ) {
                            return null;
                        }

                        switch (part.type) {
                            case OpenCodePartType.TEXT:
                                return (
                                    <TextPart
                                        key={part.id}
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
                                        key={part.id}
                                        part={reasoningPart}
                                        expanded={isReasoningExpanded(part.id)}
                                        onToggle={() => toggleReasoningExpand(part.id)}
                                    />
                                );
                            case OpenCodePartType.TOOL:
                                return (
                                    <ToolPart
                                        key={part.id}
                                        part={part as any}
                                        onAnswerQuestion={onAnswerQuestion}
                                        messageStatus={message.status}
                                    />
                                );
                            case OpenCodePartType.DIFF:
                                return (
                                    <DiffPart
                                        key={part.id}
                                        part={part as any}
                                    />
                                );
                            case OpenCodePartType.FILE:
                                return (
                                    <FilePart
                                        key={part.id}
                                        part={part as any}
                                    />
                                );
                            case OpenCodePartType.IMAGE:
                                return (
                                    <ImagePart
                                        key={part.id}
                                        part={part as any}
                                    />
                                );
                            default:
                                console.log("[ChatTurn] 未知部件类型:", part.type, part);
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
        </div>
    );
};

export default ChatTurn;