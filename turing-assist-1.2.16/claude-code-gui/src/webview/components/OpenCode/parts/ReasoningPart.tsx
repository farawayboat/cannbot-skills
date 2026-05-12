/**
 * OpenCode Reasoning Part
 *
 * 对齐 palot Reasoning 组件：
 * - streaming 期间展示实际文本（非 shimmer）
 * - 完成后 1s 延迟自动折叠
 * - 自管理展开/折叠状态
 *
 * @module components/OpenCode/parts/ReasoningPart
 */

import React, { useCallback, useEffect, useRef, useState } from "react";
import { ChevronDown, Brain } from "lucide-react";
import { OpenCodeReasoningPart as ReasoningPartType } from "../../../../shared/types/session";
import { cn } from "../../../../shared/utils/cn";

const AUTO_CLOSE_DELAY_MS = 1000;

export interface ReasoningPartProps {
    part: ReasoningPartType;
    isStreaming: boolean;
}

export const ReasoningPart: React.FC<ReasoningPartProps> = ({ part, isStreaming }) => {
    const reasoningText = part.text?.replace("[REDACTED]", "").trim() || "";

    const isComplete = !!part.time?.end;
    const activelyStreaming = isStreaming && !isComplete;

    const duration = part.time?.start && part.time?.end
        ? Math.ceil((part.time.end - part.time.start) / 1000)
        : undefined;

    // 自管理展开/折叠
    const [isOpen, setIsOpen] = useState(true);
    const hasAutoClosedRef = useRef(false);
    const hasEverStreamedRef = useRef(activelyStreaming);

    // streaming 开始时自动展开
    useEffect(() => {
        if (activelyStreaming) {
            hasEverStreamedRef.current = true;
            if (!isOpen) setIsOpen(true);
        }
    }, [activelyStreaming]);

    // streaming 完成后 1s 自动折叠（仅一次）
    useEffect(() => {
        if (hasEverStreamedRef.current && !activelyStreaming && isOpen && !hasAutoClosedRef.current) {
            const timer = setTimeout(() => {
                setIsOpen(false);
                hasAutoClosedRef.current = true;
            }, AUTO_CLOSE_DELAY_MS);
            return () => clearTimeout(timer);
        }
    }, [activelyStreaming, isOpen]);

    const toggle = useCallback(() => {
        setIsOpen((v) => {
            // 手动展开时重置 auto-close 标记
            if (!v) hasAutoClosedRef.current = false;
            return !v;
        });
    }, []);

    // 无文本 → 不渲染
    if (!reasoningText && activelyStreaming) return null;
    if (!reasoningText && !activelyStreaming) return null;

    return (
        <div className="not-prose mb-4 overflow-hidden rounded-lg border-l-2 border-l-violet-500/60 glass-panel">
            <button
                onClick={toggle}
                className={cn(
                    "flex w-full items-center gap-2 text-muted-foreground text-sm transition-colors",
                    "bg-white/[0.02] px-3 py-2",
                    "hover:text-foreground hover:bg-white/5",
                )}
            >
                <Brain className="size-4 shrink-0" />
                <span className="min-w-0 flex-1 text-left">
                    {activelyStreaming || duration === 0
                        ? "思考中..."
                        : duration !== undefined
                            ? `思考了 ${duration} 秒`
                            : "思考过程"}
                </span>
                <ChevronDown
                    className={cn(
                        "size-4 shrink-0 transition-transform duration-200",
                        isOpen ? "rotate-180" : "rotate-0",
                    )}
                />
            </button>

            <div
                className={cn(
                    "grid transition-all duration-200 ease-out",
                    isOpen ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0",
                )}
            >
                <div className="overflow-hidden">
                    <div className="border-t border-border/50 px-3.5 py-2.5">
                        <pre className="text-sm text-muted-foreground leading-relaxed whitespace-pre-wrap font-sans">
                            {reasoningText}
                        </pre>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default ReasoningPart;
