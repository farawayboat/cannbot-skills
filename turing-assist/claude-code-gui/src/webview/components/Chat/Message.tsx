import React, { memo, useCallback, useState } from "react";
import { TodoDisplay, ToolResultCard, ToolUseCard } from "../Tools";
import { MarkdownRenderer } from "./JourneyTimeline/MarkdownRenderer";
// import { TypewriterText } from "./JourneyTimeline/TypewriterText";
import { AlertCircle, Bot, ChevronRight, Clock, Eye, Terminal, User, Zap } from "lucide-react";
import { MessageRole, ToolExecutionStatus, ToolName } from "../../../shared/constants";
import { useVSCode } from "../../hooks/useVSCode";
import { useUIStore } from "../../stores/uiStore";
import {
    extractTodosFromInput,
    formatDuration,
    formatTokensCompact,
    looksLikeMarkdown,
} from "../../utils";
import type { Message as MessageType } from "../App";

/** Terminal statuses that indicate tool execution is no longer in progress */
const TERMINAL_STATUSES: ToolExecutionStatus[] = [
    ToolExecutionStatus.Completed,
    ToolExecutionStatus.Failed,
    ToolExecutionStatus.Denied,
];

interface MessageProps {
    message: MessageType;
    showPreview?: boolean;
}

/** Format tokens for display - uses formatTokensCompact utility */
const formatTokens = formatTokensCompact;

export const Message: React.FC<MessageProps> = memo(({ message, showPreview = false }) => {
    const [isCollapsed, setIsCollapsed] = useState(true);
    const { postMessage } = useVSCode();

    const isUser = message.role === MessageRole.User;
    const isError = message.role === MessageRole.Error;
    const isTool = message.role === MessageRole.Tool;
    const isAssistant = message.role === MessageRole.Assistant;
    const isToolUse = isTool && message.messageType === "tool_use";
    const isToolResult = isTool && message.messageType === "tool_result";
    const userLabel = useUIStore((state) => state.userLabel);

    const toggleCollapsed = useCallback(() => {
        setIsCollapsed((prev) => !prev);
    }, []);

    const getRoleLabel = () => {
        switch (message.role) {
            case MessageRole.User:
                return userLabel || "You";
            case MessageRole.Assistant:
                return "CANN-ASSIST";
            case MessageRole.Tool:
                return message.toolName || "Tool";
            case MessageRole.Error:
                return "Error";
            default:
                return "Unknown";
        }
    };

    const getRoleIcon = () => {
        switch (message.role) {
            case MessageRole.User:
                return <User className="w-4 h-4" />;
            case MessageRole.Assistant:
                return <Bot className="w-4 h-4" />;
            case MessageRole.Tool:
                return <Terminal className="w-4 h-4" />;
            case MessageRole.Error:
                return <AlertCircle className="w-4 h-4" />;
            default:
                return null;
        }
    };

    const getContainerClasses = () => {
        if (isUser) return "message message-user text-white";
        if (isError) return "message glass border-red-500/30 bg-red-500/10 text-red-200";
        if (isTool) return "message glass-panel border-white/5";
        return "message message-assistant text-white/90";
    };

    const formatTimestamp = (date: Date) => {
        return new Intl.DateTimeFormat("en-US", {
            hour: "numeric",
            minute: "2-digit",
            hour12: true,
        }).format(date);
    };

    const buildUsageSummary = () => {
        if (isUser || isError || isTool || !message.usage) {
            return null;
        }
        const usage = message.usage;
        const totalTokens = usage.input_tokens + usage.output_tokens;
        const cacheCreated = usage.cache_creation_input_tokens || 0;
        const cacheRead = usage.cache_read_input_tokens || 0;

        if (totalTokens <= 0 && cacheCreated <= 0 && cacheRead <= 0) {
            return null;
        }

        const formatCount = (value: number) => value.toLocaleString();
        const parts = [`📊 Tokens: ${formatCount(totalTokens)}`];
        if (cacheCreated > 0) {
            parts.push(`${formatCount(cacheCreated)} cache created`);
        }
        if (cacheRead > 0) {
            parts.push(`${formatCount(cacheRead)} cache read`);
        }
        return parts.join(" • ");
    };

    const usageSummary = buildUsageSummary();
    const messageContentText = extractContentText(message.content);
    const canPreview = showPreview && isAssistant && looksLikeMarkdown(messageContentText);

    const handlePreview = useCallback(() => {
        if (!canPreview) return;
        postMessage({
            type: "openMarkdownPreview",
            content: messageContentText,
            title: "Assistant Response",
        });
    }, [canPreview, messageContentText, postMessage]);

    if (isToolUse) {
        const input = message.rawInput || {};
        const todos = message.toolName === ToolName.TodoWrite ? extractTodosFromInput(input) : [];
        const isExecuting = message.status
            ? !TERMINAL_STATUSES.includes(message.status as ToolExecutionStatus)
            : Boolean(message.isStreaming);

        return (
            <div className="space-y-2 mb-4 animate-fade-in">
                <div className="flex items-center gap-2 text-xs text-white/40 px-1">
                    <span>{getRoleLabel()}</span>
                    <span>{formatTimestamp(message.timestamp)}</span>
                    {message.status && (
                        <span
                            className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-bold
                ${
                    message.status === ToolExecutionStatus.Completed
                        ? "bg-green-500/10 text-green-400"
                        : message.status === ToolExecutionStatus.Failed
                          ? "bg-red-500/10 text-red-400"
                          : "bg-blue-500/10 text-blue-400"
                }`}
                        >
                            {message.status}
                        </span>
                    )}
                    {message.duration !== undefined && (
                        <span className="flex items-center gap-1 font-mono">
                            <Clock className="w-3 h-3" />{" "}
                            {formatDuration(message.duration, { abbreviated: true })}
                        </span>
                    )}
                </div>
                {todos.length > 0 ? (
                    <div className="glass-panel rounded-xl overflow-hidden shadow-lg transform transition-all hover:scale-[1.01]">
                        <TodoDisplay todos={todos} title="Todo Update" />
                    </div>
                ) : (
                    <ToolUseCard
                        toolName={message.toolName || "Tool"}
                        input={input}
                        isExecuting={isExecuting}
                        duration={message.duration}
                        tokens={message.tokens}
                        fileContentBefore={message.fileContentBefore}
                        fileContentAfter={message.fileContentAfter}
                        startLine={message.startLine}
                        startLines={message.startLines}
                    />
                )}
            </div>
        );
    }

    if (isToolResult) {
        return (
            <div className="space-y-2 mb-2 animate-fade-in">
                <div className="flex items-center gap-2 text-xs text-white/40 px-1">
                    <span>{getRoleLabel()}</span>
                    <span>{formatTimestamp(message.timestamp)}</span>
                    {message.duration !== undefined && (
                        <span className="font-mono">
                            {formatDuration(message.duration, { abbreviated: true })}
                        </span>
                    )}
                </div>
                <ToolResultCard
                    content={message.content}
                    isError={message.isError}
                    toolName={message.toolName}
                    duration={message.duration}
                    tokens={message.tokens}
                />
            </div>
        );
    }

    // Tool Message (Collapsible)
    if (isTool) {
        const duration = message.duration;
        const tokens = message.tokens;

        return (
            <div
                className={`${getContainerClasses()} !p-0 overflow-hidden group animate-fade-in border border-white/5 hover:border-white/10 transition-colors`}
            >
                <div
                    className="flex items-center gap-3 px-4 py-3 cursor-pointer hover:bg-white/5 transition-colors"
                    onClick={toggleCollapsed}
                >
                    <ChevronRight
                        className={`w-4 h-4 text-white/40 transition-transform duration-200 ${isCollapsed ? "" : "rotate-90"}`}
                    />

                    <span
                        className={`flex items-center justify-center w-6 h-6 rounded-lg bg-white/5 text-white/70`}
                    >
                        {getRoleIcon()}
                    </span>
                    <span className="font-medium text-sm text-white/80">{getRoleLabel()}</span>
                    <span className="text-xs text-white/30 hidden sm:inline">
                        {formatTimestamp(message.timestamp)}
                    </span>

                    <div className="ml-auto flex items-center gap-2">
                        {duration !== undefined && (
                            <span className="hidden sm:flex items-center gap-1 text-xs text-white/40 bg-white/5 px-2 py-1 rounded-full font-mono">
                                <Clock className="w-3 h-3" />
                                {formatDuration(duration, { abbreviated: true })}
                            </span>
                        )}
                        {tokens !== undefined && (
                            <span className="hidden sm:flex items-center gap-1 text-xs text-white/40 bg-white/5 px-2 py-1 rounded-full font-mono">
                                <Zap className="w-3 h-3" />
                                {formatTokens(tokens)}
                            </span>
                        )}
                        {message.isStreaming && (
                            <span className="text-xs text-orange-400 animate-pulse font-medium">
                                streaming...
                            </span>
                        )}
                    </div>
                </div>

                {!isCollapsed && (
                    <div className="px-4 pb-4 pt-2 border-t border-white/5 bg-black/10">
                        <div className="font-mono text-xs text-white/70 whitespace-pre-wrap break-words bg-black/30 p-3 rounded-lg border border-white/5">
                            {message.content}
                        </div>
                    </div>
                )}
            </div>
        );
    }

    // Regular Message (User/Assistant)
    return (
        <div className={`${getContainerClasses()} ${isUser ? "ml-auto" : ""} animate-fade-in`}>
            {/* Header: Show for all messages, but user messages only show icon and label (no timestamp) */}
            <div className="flex items-center gap-3 mb-3 border-b border-white/5 pb-2">
                <span
                    className={`flex items-center justify-center w-8 h-8 rounded-lg shadow-inner ${
                        isError
                            ? "bg-red-500/20 text-red-200"
                            : isUser
                              ? "bg-white/5 text-white"
                              : "bg-zinc-700 text-zinc-100"
                    }`}
                >
                    {getRoleIcon()}
                </span>

                <div className="flex flex-col">
                    <span className="font-bold text-sm tracking-wide">{getRoleLabel()}</span>
                    {/* Only show timestamp for non-user messages */}
                    {!isUser && (
                        <span className="text-[10px] text-white/40 uppercase tracking-widest font-semibold">
                            {formatTimestamp(message.timestamp)}
                        </span>
                    )}
                </div>

                <div className="ml-auto flex items-center gap-2">
                    {canPreview && (
                        <button
                            className="flex items-center gap-1.5 px-2 py-1 rounded text-white/40 hover:text-white hover:bg-white/10 transition-colors text-xs"
                            onClick={handlePreview}
                            title="Open markdown preview"
                        >
                            <Eye className="w-3 h-3" />
                            <span>Preview</span>
                        </button>
                    )}
                    {message.isStreaming && (
                        <div className="flex items-center gap-2 px-2 py-1 bg-orange-500/10 rounded-full border border-orange-500/20">
                            <div className="flex gap-1">
                                <span
                                    className="w-1 h-1 bg-orange-500 rounded-full animate-bounce"
                                    style={{ animationDelay: "0ms" }}
                                />
                                <span
                                    className="w-1 h-1 bg-orange-500 rounded-full animate-bounce"
                                    style={{ animationDelay: "150ms" }}
                                />
                                <span
                                    className="w-1 h-1 bg-orange-500 rounded-full animate-bounce"
                                    style={{ animationDelay: "300ms" }}
                                />
                            </div>
                            <span className="text-[10px] text-orange-400 font-medium uppercase">
                                Thinking
                            </span>
                        </div>
                    )}
                </div>
            </div>

            <div className="text-sm leading-relaxed message-content">
                <MessageContent content={message.content} isStreaming={message.isStreaming} />
            </div>
            {usageSummary && (
                <div className="mt-3 pt-2 border-t border-white/5 text-[11px] text-white/50">
                    {usageSummary}
                </div>
            )}
        </div>
    );
});

/**
 * Extract text content from message content (string or array of content blocks)
 */
const extractContentText = (
    content: string | Array<{ type: string; thinking?: string; text?: string }> | undefined,
): string => {
    if (!content) return "";
    if (typeof content === "string") return content;
    if (Array.isArray(content)) {
        return content
            .map((block) => {
                if (block.type === "thinking" && block.thinking) {
                    return block.thinking;
                }
                if (block.type === "text" && block.text) {
                    return block.text;
                }
                return "";
            })
            .join("");
    }
    return "";
};

interface MessageContentProps {
    content: string | Array<{ type: string; thinking?: string; text?: string }>;
    isStreaming?: boolean;
}

const MessageContent: React.FC<MessageContentProps> = ({ content, isStreaming = false }) => {
    const contentText = extractContentText(content);

    //     // Use typewriter effect for streaming assistant messages
    //     if (isStreaming) {
    //         return (
    //             <TypewriterText
    //                 content={contentText}
    //                 className="prose prose-invert max-w-none"
    //                 isActive={true}
    //                 speed={12}
    //             />
    //         );
    //     }

    return (
        <MarkdownRenderer
            content={contentText}
            className="prose prose-invert max-w-none"
        />
    );
};

Message.displayName = "Message";

export default Message;