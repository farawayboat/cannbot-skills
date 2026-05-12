/**
 * Virtualized Message List
 *
 * 使用 @tanstack/react-virtual 实现的虚拟滚动消息列表
 * 仅渲染可视区域内的消息，优化大量历史消息的性能
 *
 * @module components/OpenCode/VirtualizedMessageList
 */

import { useVirtualizer } from "@tanstack/react-virtual";
import React, { useRef, useCallback, useEffect, forwardRef, useImperativeHandle } from "react";
import { OpenCodeMessage } from "../../../shared/types/session";
import { ChatTurn, ChatTurnData } from "./ChatTurn";

// ============================================================================
// Types
// ============================================================================

export interface VirtualizedMessageListProps {
    /** 消息列表 */
    messages: OpenCodeMessage[];
    /** 回答问题的回调 */
    onAnswerQuestion?: (toolCallId: string, answers: string[][]) => void;
    /** Fork 消息的回调 */
    onFork?: (messageId: string) => void;
    /** 加载更早消息的回调 */
    onLoadEarlier?: () => void;
    /** 是否还有更早的消息 */
    hasEarlier?: boolean;
    /** 是否正在加载更早的消息 */
    isLoadingEarlier?: boolean;
    /** 自定义样式类名 */
    className?: string;
}

export interface VirtualizedMessageListHandle {
    /** 滚动到底部 */
    scrollToBottom: () => void;
    /** 获取滚动容器 */
    getScrollElement: () => HTMLDivElement | null;
}

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 估算消息高度
 * 根据消息内容动态估算高度（用于虚拟列表的初始估计）
 */
function estimateMessageHeight(message: OpenCodeMessage): number {
    let height = 60; // 基础高度

    if (!message.parts || message.parts.length === 0) {
        return height;
    }

    for (const part of message.parts) {
        switch (part.type) {
            case "text": {
                // 文本内容：每 80 字符约一行（20px）
                const textLength = (part as any).text?.length || 0;
                height += Math.ceil(textLength / 80) * 20;
                break;
            }
            case "tool": {
                // 工具调用：基础 80px + 输出内容高度
                height += 80;
                const outputLength = (part as any).state?.output?.length || 0;
                height += Math.min(outputLength / 80 * 20, 200); // 最大 200px
                break;
            }
            case "reasoning": {
                // 思考过程：折叠状态 40px，展开状态根据内容
                height += 60;
                break;
            }
            case "image":
                height += 200;
                break;
            case "diff":
                height += 150;
                break;
            case "file":
                height += 40;
                break;
            default:
                height += 40;
        }
    }

    return Math.max(height, 60); // 最小高度 60px
}

// ============================================================================
// Component
// ============================================================================

export const VirtualizedMessageList = forwardRef<VirtualizedMessageListHandle, VirtualizedMessageListProps>(
    function VirtualizedMessageList(
        {
            messages,
            onAnswerQuestion,
            onFork,
            onLoadEarlier,
            hasEarlier = false,
            isLoadingEarlier = false,
            className = "",
        },
        ref
    ) {
        const parentRef = useRef<HTMLDivElement>(null);

        // 创建虚拟化实例
        const virtualizer = useVirtualizer({
            count: messages.length,
            getScrollElement: () => parentRef.current,
            estimateSize: useCallback(
                (index: number) => estimateMessageHeight(messages[index]),
                [messages]
            ),
            overscan: 5, // 预渲染上下各 5 条
            measureElement: (element) => {
                // 动态测量实际高度
                return element?.getBoundingClientRect().height ?? 60;
            },
        });

        // 获取虚拟项
        const virtualItems = virtualizer.getVirtualItems();
        const totalSize = virtualizer.getTotalSize();

        // 滚动到顶部检测
        const handleScroll = useCallback(() => {
            if (!parentRef.current) return;

            const { scrollTop } = parentRef.current;
            if (scrollTop < 50 && hasEarlier && !isLoadingEarlier && onLoadEarlier) {
                onLoadEarlier();
            }
        }, [hasEarlier, isLoadingEarlier, onLoadEarlier]);

        // 绑定滚动事件
        useEffect(() => {
            const parent = parentRef.current;
            if (!parent) return;

            parent.addEventListener("scroll", handleScroll, { passive: true });
            return () => parent.removeEventListener("scroll", handleScroll);
        }, [handleScroll]);

        // 暴露方法给父组件
        useImperativeHandle(
            ref,
            () => ({
                scrollToBottom: () => {
                    if (parentRef.current) {
                        parentRef.current.scrollTop = parentRef.current.scrollHeight;
                    }
                },
                getScrollElement: () => parentRef.current,
            }),
            []
        );

        return (
            <div ref={parentRef} className={`flex-1 overflow-y-auto ${className}`}>
                {/* 加载更早消息按钮 */}
                {hasEarlier && (
                    <div className="flex justify-center py-2 sticky top-0 z-10 bg-background/80 backdrop-blur-sm">
                        <button
                            onClick={onLoadEarlier}
                            disabled={isLoadingEarlier}
                            className="px-4 py-2 text-sm text-muted-foreground hover:text-foreground hover:bg-white/5 rounded-lg transition-colors"
                        >
                            {isLoadingEarlier ? "加载中..." : "↑ 加载更早消息"}
                        </button>
                    </div>
                )}

                {/* 虚拟列表 */}
                <div
                    style={{
                        height: `${totalSize}px`,
                        width: "100%",
                        position: "relative",
                    }}
                >
                    {virtualItems.map((virtualItem) => {
                        const message = messages[virtualItem.index];
                        // 将单条消息转为 ChatTurnData 格式
                        const turn: ChatTurnData = message.role === "user"
                            ? { id: message.id, userMessage: message, assistantMessages: [] }
                            : {
                                id: message.id,
                                userMessage: { id: message.id + "-placeholder", role: "user", parts: [], sessionId: message.sessionId, timestamp: message.timestamp },
                                assistantMessages: [message],
                            };
                        return (
                            <div
                                key={message.id}
                                data-index={virtualItem.index}
                                ref={virtualizer.measureElement}
                                style={{
                                    position: "absolute",
                                    top: 0,
                                    left: 0,
                                    width: "100%",
                                    transform: `translateY(${virtualItem.start}px)`,
                                }}
                            >
                                <ChatTurn
                                    turn={turn}
                                    isLast={virtualItem.index === messages.length - 1}
                                    onAnswerQuestion={onAnswerQuestion}
                                    onFork={onFork}
                                />
                            </div>
                        );
                    })}
                </div>

                {/* 空状态 */}
                {messages.length === 0 && (
                    <div className="flex items-center justify-center h-full text-muted-foreground">
                        暂无消息
                    </div>
                )}
            </div>
        );
    }
);

export default VirtualizedMessageList;
