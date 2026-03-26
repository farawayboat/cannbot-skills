/**
 * OpenCode Reasoning Part
 *
 * 推理内容部件组件
 *
 * @module components/OpenCode/parts/ReasoningPart
 */

import React from "react";
import { ChevronDown, ChevronRight, Brain } from "lucide-react";
import { OpenCodeReasoningPart as ReasoningPartType } from "../../../../shared/types/session";
import { cn } from "../../../../shared/utils/cn";

// ============================================================================
// Types
// ============================================================================

export interface ReasoningPartProps {
    /** 部件数据 */
    part: ReasoningPartType;
    /** 是否展开 */
    expanded?: boolean;
    /** 展开/收起回调 */
    onToggle?: () => void;
}

// ============================================================================
// Main Component
// ============================================================================

export const ReasoningPart: React.FC<ReasoningPartProps> = ({ part, expanded = true, onToggle }) => {
    // 移除 [REDACTED] 标记（与 Palot 保持一致）
    const reasoningText = part.text?.replace("[REDACTED]", "").trim() || "";

    // 如果没有内容，不显示
    if (!reasoningText) {
        return null;
    }

    // 计算思考时长（如果可用）
    const duration = part.time?.start && part.time?.end
        ? Math.ceil((part.time.end - part.time.start) / 1000)
        : undefined;

    return (
        <div className="overflow-hidden rounded-lg border-l-2 border-l-violet-500/60 glass-panel">
            <button
                onClick={onToggle}
                className={cn(
                    "flex w-full items-center gap-2.5",
                    "bg-white/[0.02] px-3 py-2",
                    "text-left text-sm transition-colors",
                    "hover:bg-white/5",
                )}
            >
                {expanded ? (
                    <ChevronDown className="size-3 shrink-0 text-muted-foreground/50 transition-transform" />
                ) : (
                    <ChevronRight className="size-3 shrink-0 text-muted-foreground/50 transition-transform" />
                )}
                <Brain className="size-3.5 shrink-0 text-muted-foreground" />
                <span className="min-w-0 truncate font-medium text-foreground/80">
                    {duration !== undefined && duration > 0
                        ? `思考过程 (${duration}秒)`
                        : "思考过程"}
                </span>
            </button>

            {expanded && (
                <div className="border-t border-border/50 px-3.5 py-2.5">
                    <pre className="text-sm text-foreground leading-relaxed whitespace-pre-wrap font-sans">
                        {reasoningText}
                    </pre>
                </div>
            )}
        </div>
    );
};

export default ReasoningPart;
