/**
 * OpenCode Chat Turn
 *
 * 单个对话轮次组件 — 对齐 palot ChatTurnComponent
 * 一个 turn = 一条 user message + N 条 assistant messages（按时间顺序）
 *
 * @module components/OpenCode/ChatTurn
 */

import { Check, Copy, GitFork, Trash2, User } from "lucide-react";
import React, { memo, useCallback, useMemo, useState, useDeferredValue } from "react";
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

/** 一个对话轮次：用户消息 + 所有跟随的 assistant 消息 */
export interface ChatTurnData {
    id: string;
    userMessage: OpenCodeMessage;
    assistantMessages: OpenCodeMessage[];
}

export interface ChatTurnProps {
    turn: ChatTurnData;
    isLast?: boolean;
    onAnswerQuestion?: (toolCallId: string, answers: string[][]) => void;
    onFork?: (messageId: string) => void;
    onDeleteMessage?: (messageId: string) => void;
    onDeletePart?: (messageId: string, partId: string) => void;
}

// ============================================================================
// Helper Functions
// ============================================================================

function formatTimestamp(timestamp: number): string {
    const date = new Date(timestamp);
    return date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

// ============================================================================
// MessageHeader
// ============================================================================

interface MessageHeaderProps {
    role: "user" | "assistant" | "system";
    userLabel: string | null;
}

const MessageHeader: React.FC<MessageHeaderProps> = ({ role, userLabel }) => {
    const isUser = role === "user";
    const isSystem = role === "system";
    if (!isUser && !isSystem) return null;
    return (
        <div className={cn("flex items-center gap-2 mb-2", "justify-start")}>
            <div className={cn("flex items-center gap-1.5 text-xs font-medium", isUser ? "text-primary" : "text-muted-foreground")}>
                {isSystem ? (
                    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                ) : (
                    <User className="w-3.5 h-3.5" />
                )}
                <span>{isSystem ? "系统" : (userLabel || "你")}</span>
            </div>
        </div>
    );
};

// ============================================================================
// Turn fingerprint (memo comparison — palot pattern)
// ============================================================================

function assistantFingerprint(msg: OpenCodeMessage): string {
    const parts = msg.parts ?? [];
    const completed = msg.status === "completed" || msg.status === "stopped" ? (msg.timestamp ?? 0) : 0;
    let textLen = 0;
    const toolSegments: string[] = [];
    for (const part of parts) {
        if (part.type === "text" || part.type === "reasoning") {
            textLen += ((part as any).text?.length || 0);
        } else if (part.type === "tool") {
            const p = part as any;
            const outLen = p.state?.status === "completed" ? (p.state?.output?.length || 0)
                : p.state?.status === "error" ? (p.state?.error?.length || 0) : 0;
            toolSegments.push(`${p.id}:${p.state?.status}:${outLen}`);
        }
    }
    const lastPart = parts.at(-1);
    return `${msg.id}:${completed}:${parts.length}:${lastPart?.id ?? ""}:${textLen}:${toolSegments.join(",")}`;
}

function turnFingerprint(turn: ChatTurnData): string {
    const ufp = assistantFingerprint(turn.userMessage);
    const afps = turn.assistantMessages.map(assistantFingerprint).join("|");
    return `${turn.id}:${ufp}>${afps}`;
}

// ============================================================================
// Main Component
// ============================================================================

const ChatTurnComponent: React.FC<ChatTurnProps> = ({ turn, isLast, onAnswerQuestion, onFork, onDeleteMessage, onDeletePart }) => {
    const [copied, setCopied] = useState(false);

    const userLabel = useUIStore((state) => state.userLabel);
    const userMsg = turn.userMessage;

    // 从所有 assistant messages 收集所有 parts（palot 的 getPartsAndTools 模式）
    const allAssistantParts = useMemo(() => {
        const parts: any[] = [];
        for (const msg of turn.assistantMessages) {
            for (const part of msg.parts) {
                // 过滤内部部件
                if (part.type === OpenCodePartType.STEP_START
                    || part.type === OpenCodePartType.STEP_FINISH
                    || part.type === OpenCodePartType.STEP_FAILED) continue;
                parts.push(part);
            }
        }
        return parts;
    }, [turn.assistantMessages]);

    // 整体状态：任一 assistant message 是 streaming → streaming
    const isStreaming = turn.assistantMessages.some(m => m.status === "streaming");
    const isStopped = turn.assistantMessages.some(m => m.status === "stopped");
    const isCompleted = !isStreaming && turn.assistantMessages.length > 0;

    const hasVisibleContent = allAssistantParts.some((p) => {
        if (!p || typeof p.type !== "string") return false;
        return (
            p.type === OpenCodePartType.TEXT ||
            p.type === OpenCodePartType.REASONING ||
            p.type === OpenCodePartType.TOOL ||
            p.type === OpenCodePartType.SKILL ||
            p.type === OpenCodePartType.FILE ||
            p.type === OpenCodePartType.IMAGE ||
            p.type === OpenCodePartType.DIFF
        );
    });

    // ReasoningPart 自管理折叠状态，ChatTurn 不再追踪

    // palot: useDeferredValue 平滑流式文本过渡
    const rawResponseText = useMemo(() => {
        for (let i = allAssistantParts.length - 1; i >= 0; i--) {
            if (allAssistantParts[i].type === OpenCodePartType.TEXT) {
                return (allAssistantParts[i] as any).text || "";
            }
        }
        return "";
    }, [allAssistantParts]);
    const responseText = useDeferredValue(rawResponseText);

    const handleCopy = useCallback(() => {
        if (responseText) {
            navigator.clipboard.writeText(responseText);
            setCopied(true);
            setTimeout(() => setCopied(false), 2000);
        }
    }, [responseText]);

    // AI 没有内容但正在 streaming → loading 动画
    if (!hasVisibleContent && isStreaming) {
        return (
            <div className="flex w-full items-start">
                <div className="flex items-center gap-2 text-orange-400 text-sm">
                    <span className="flex items-center gap-1">
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                    </span>
                    <span className="animate-pulse">正在执行</span>
                </div>
            </div>
        );
    }

    if (!hasVisibleContent && !isStreaming) {
        if (isStopped) {
            return (
                <div className="flex w-full items-start">
                    <div className="flex items-center gap-2 text-xs text-[var(--muted-foreground)]">
                        <span className="w-1.5 h-1.5 rounded-full bg-[var(--accent)]/40" />
                        <span>已停止生成</span>
                    </div>
                </div>
            );
        }
        return null;
    }

    const renderPart = (part: any, index: number) => {
        if (!part || !part.type) return null;
        try {
            switch (part.type) {
                case OpenCodePartType.TEXT:
                    return <TextPart key={part.id || `text-${index}`} part={part as any} isUser={false} />;
                case OpenCodePartType.REASONING: {
                    const rp = part as any;
                    if (!rp.text?.trim()?.replace("[REDACTED]", "").trim()) return null;
                    return <ReasoningPart key={part.id || `reasoning-${index}`} part={rp} isStreaming={isStreaming} />;
                }
                case OpenCodePartType.TOOL:
                    return <ToolPart key={part.id || `tool-${index}`} part={part as any} onAnswerQuestion={onAnswerQuestion} messageStatus={isStreaming ? "streaming" : "completed"} onDelete={onDeletePart ? () => onDeletePart(part.messageID || "", part.id) : undefined} />;
                case OpenCodePartType.SKILL:
                    return <SkillPart key={part.id || `skill-${index}`} part={part as any} messageStatus={isStreaming ? "streaming" : "completed"} />;
                case OpenCodePartType.DIFF:
                    return <DiffPart key={part.id || `diff-${index}`} part={part as any} />;
                case OpenCodePartType.FILE:
                    return <FilePart key={part.id || `file-${index}`} part={part as any} showDelete={!!onDeletePart} onDelete={onDeletePart ? () => onDeletePart(part.messageID || "", part.id) : undefined} />;
                case OpenCodePartType.IMAGE:
                    return <ImagePart key={part.id || `image-${index}`} part={part as any} />;
                default:
                    return null;
            }
        } catch {
            return null;
        }
    };

    return (
        <div className={cn("group flex w-full flex-col gap-2", "items-start")}>
            {/* ── 用户消息 ── */}
            <div className={cn("flex w-full flex-col gap-2", "items-end")}>
                <div className="message message-user px-4 py-3 max-w-[90%]">
                    <MessageHeader role="user" userLabel={userLabel} />
                    <div className="space-y-3 text-foreground">
                        {userMsg.parts.map((part, idx) => {
                            if (part.type === OpenCodePartType.TEXT) {
                                return <TextPart key={part.id || `user-text-${idx}`} part={part as any} isUser={true} />;
                            }
                            return null;
                        })}
                    </div>
                </div>
                <div className="flex items-center gap-2 -mt-4">
                    <div className="flex items-center gap-1 rounded-md px-1">
                        {onFork && (
                            <button onClick={() => onFork(userMsg.id)} className="p-1 hover:bg-gray-500/20 rounded transition-colors" title="从此处创建分支">
                                <GitFork className="w-3.5 h-3.5" />
                            </button>
                        )}
                        {onDeleteMessage && (
                            <button onClick={() => onDeleteMessage(userMsg.id)} className="p-1 hover:bg-red-500/20 rounded transition-colors text-muted-foreground hover:text-red-500" title="删除此消息">
                                <Trash2 className="w-3.5 h-3.5" />
                            </button>
                        )}
                    </div>
                    <span className="text-[10px] text-muted-foreground/60">{formatTimestamp(userMsg.timestamp)}</span>
                </div>
            </div>

            {/* ── Assistant 所有 parts ── */}
            <div className="message message-assistant w-[90%]">
                <div className="space-y-3 text-foreground">
                    {allAssistantParts.map((part, index) => renderPart(part, index))}
                </div>
                {isStopped && (
                    <div className="flex items-center gap-2 text-xs text-[var(--muted-foreground)] mt-1">
                        <span className="w-1.5 h-1.5 rounded-full bg-[var(--accent)]/40" />
                        <span>已停止生成</span>
                    </div>
                )}
            </div>

            {/* ── Streaming 指示器 ── */}
            {isStreaming && (
                <div className="flex items-center gap-2 -mt-4 text-orange-400 text-sm">
                    <span className="flex items-center gap-1">
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                        <span className="w-1.5 h-1.5 bg-orange-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                    </span>
                    <span className="animate-pulse">正在执行</span>
                </div>
            )}

            {/* ── Completed 操作按钮 ── */}
            {isCompleted && (
                <div className="flex items-center gap-2 -mt-4">
                    <div className="flex items-center gap-1 rounded-md px-1">
                        <button onClick={handleCopy} className="p-1 hover:bg-gray-500/20 rounded transition-colors">
                            {copied ? <Check className="w-3.5 h-3.5 text-green-500" /> : <Copy className="w-3.5 h-3.5" />}
                        </button>
                        {onFork && (
                            <button onClick={() => onFork(turn.id)} className="p-1 hover:bg-gray-500/20 rounded transition-colors" title="从此处创建分支">
                                <GitFork className="w-3.5 h-3.5" />
                            </button>
                        )}
                    </div>
                    <span className="text-[10px] text-muted-foreground/60">{formatTimestamp(userMsg.timestamp)}</span>
                </div>
            )}

            {/* ── Session 结束分隔线 ── */}
            {isLast && isCompleted && (
                <div className="flex items-center gap-3 w-full py-4" style={{ animation: 'session-end-fade 0.5s ease-out' }}>
                    <div className="h-px flex-1 bg-[var(--border)]" />
                    <span className="text-[10px] text-[var(--muted-foreground)] tracking-[0.15em] uppercase font-medium">Session ended</span>
                    <div className="h-px flex-1 bg-[var(--border)]" />
                </div>
            )}
        </div>
    );
};

/**
 * 自定义比较函数 — palot 模式：用 fingerprint 避免不必要的重渲染
 */
const areEqual = (prevProps: ChatTurnProps, nextProps: ChatTurnProps): boolean => {
    if (prevProps.turn === nextProps.turn) return true;
    if (prevProps.isLast !== nextProps.isLast) return false;
    if (turnFingerprint(prevProps.turn) !== turnFingerprint(nextProps.turn)) return false;
    return true;
};

export const ChatTurn = memo(ChatTurnComponent, areEqual);
export default ChatTurn;
