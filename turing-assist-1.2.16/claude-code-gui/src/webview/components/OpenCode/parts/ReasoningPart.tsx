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
        <div className="glass-panel rounded-lg overflow-hidden transition-all duration-300 hover:border-white/20">
            <button
                onClick={onToggle}
                className={cn(
                    "w-full flex items-center gap-2 px-4 py-3",
                    "text-left text-sm text-white/80",
                    "hover:bg-white/5",
                    "transition-colors group",
                )}
            >
                {expanded ? (
                    <ChevronDown className="w-4 h-4 text-white/40 group-hover:text-white/60 flex-shrink-0" />
                ) : (
                    <ChevronRight className="w-4 h-4 text-white/40 group-hover:text-white/60 flex-shrink-0" />
                )}
                <Brain className="w-4 h-4 text-white/40 opacity-80 group-hover:opacity-100 flex-shrink-0" />
                <span className="font-medium">
                    {duration !== undefined && duration > 0
                        ? `思考过程 (${duration}秒)`
                        : "思考过程"}
                </span>
            </button>

            {expanded && (
                <div className="px-4 pt-4 pb-4 border-t border-white/5 bg-black/10">
                    <pre className="text-sm text-white/80 leading-relaxed whitespace-pre-wrap font-mono">
                        {reasoningText}
                    </pre>
                </div>
            )}
        </div>
    );
};

export default ReasoningPart;
