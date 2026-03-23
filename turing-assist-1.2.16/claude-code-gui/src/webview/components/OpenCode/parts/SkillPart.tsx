/**
 * OpenCode Skill Part
 *
 * Skill 调用部件组件 - 用于显示 skill 命令调用的 UI
 * 显示为可折叠的橙色边框卡片
 *
 * @module components/OpenCode/parts/SkillPart
 */

import { BookOpen, CheckCircle, AlertCircle, Loader2 } from "lucide-react";
import React, { useState } from "react";
import { OpenCodeSkillPart as SkillPartType } from "../../../../shared/types/session";
import { cn } from "../../../../shared/utils/cn";
import { ToolCard } from "../../../ui/tool-card";

// ============================================================================
// Types
// ============================================================================

export interface SkillPartProps {
    /** 部件数据 */
    part: SkillPartType;
    /** 消息状态（用于判断会话是否正在进行中） */
    messageStatus?: 'pending' | 'streaming' | 'completed' | 'failed' | 'stopped';
}

// ============================================================================
// Helper Functions
// ============================================================================

/** 内置 slash command 列表（这些不是 skill） */
const BUILT_IN_SLASH_COMMANDS = new Set([
	"undo",
	"redo",
	"compact",
	"fork",
	"skills",
	"clear",
	"help",
	"init",
	"review",
])

/**
 * 解析文本中的 skill 命令
 * @param text 输入文本
 * @returns skill 信息，如果不是 skill 命令则返回 null
 */
export function parseSkillCommand(text: string): { name: string; args?: string } | null {
    const trimmed = text.trim();
    if (!trimmed.startsWith("/")) {
        return null;
    }

    // 检查是否是内置命令（不需要特殊显示）
    const spaceIndex = trimmed.indexOf(" ");
    const cmdName = spaceIndex === -1 ? trimmed.slice(1) : trimmed.slice(1, spaceIndex);

    if (BUILT_IN_SLASH_COMMANDS.has(cmdName.toLowerCase())) {
        return null;
    }

    // 返回 skill 信息
    const args = spaceIndex === -1 ? undefined : trimmed.slice(spaceIndex + 1).trim();
    return { name: cmdName, args: args || undefined };
}

/**
 * 检查文本是否只包含 skill 命令（用于判断是否需要特殊渲染）
 */
export function isSkillOnlyText(text: string): boolean {
    const trimmed = text.trim();
    if (!trimmed.startsWith("/")) {
        return false;
    }

    // 检查是否是内置命令
    const spaceIndex = trimmed.indexOf(" ");
    const cmdName = spaceIndex === -1 ? trimmed.slice(1) : trimmed.slice(1, spaceIndex);

    return !BUILT_IN_SLASH_COMMANDS.has(cmdName.toLowerCase());
}

// ============================================================================
// Inline Badge Component (for user messages)
// ============================================================================

export interface SkillBadgeProps {
    /** skill 名称 */
    name: string;
    /** skill 参数（可选） */
    args?: string;
    /** 自定义类名 */
    className?: string;
}

export const SkillBadge: React.FC<SkillBadgeProps> = ({ name, args, className }) => {
    return (
        <span
            className={cn(
                "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md",
                "bg-white/[0.02] border-l-2 border-l-orange-500/60",
                "text-sm font-medium",
                className
            )}
        >
            <div className="flex items-center justify-center w-5 h-5 rounded">
                <BookOpen className="w-3 h-3 text-muted-foreground" />
            </div>
            <span className="text-foreground/80">/{name}</span>
            {args && (
                <span className="text-muted-foreground/60 text-xs ml-1 truncate max-w-[200px]" title={args}>
                    {args}
                </span>
            )}
        </span>
    );
};

// ============================================================================
// Main Component (Collapsible Card)
// ============================================================================

export const SkillPart: React.FC<SkillPartProps> = ({ part, messageStatus }) => {
    const status = part.status;
    const isRunning = status === "running" || status === "pending";
    const isError = status === "failed";
    const isCompleted = status === "completed";

    // 默认展开：已完成或失败时
    const [expanded, setExpanded] = useState(() => isCompleted || isError);

    // 构建尾部元素
    const trailingElement = (() => {
        // 当消息已停止且 skill 仍在执行时，显示停止图标
        if (messageStatus === 'stopped' && isRunning) {
            return (
                <span className="flex items-center gap-1.5">
                    <span className="text-xs text-muted-foreground/60">已停止</span>
                </span>
            );
        }

        if (isRunning) {
            return (
                <span className="flex items-center gap-1.5">
                    <Loader2 className="w-3 h-3 animate-spin text-muted-foreground/40" />
                </span>
            );
        }

        if (isCompleted) {
            return (
                <span className="flex items-center gap-1.5">
                    <CheckCircle className="w-3 h-3 text-green-500" />
                </span>
            );
        }

        if (isError) {
            return (
                <span className="flex items-center gap-1.5">
                    <AlertCircle className="w-3 h-3 text-red-400" />
                </span>
            );
        }

        return undefined;
    })();

    // 判断是否有内容可展开
    const hasContent = !!(part.content && part.content.trim());

    return (
        <ToolCard
            icon={<BookOpen className="size-3.5" />}
            title={part.skillName}
            subtitle={part.args}
            trailing={trailingElement}
            category="skill"
            defaultOpen={expanded || isError}
            forceOpen={isError}
            hasContent={hasContent}
            status={status}
        >
            {hasContent && (
                <div className="px-3.5 py-2.5">
                    <pre className="text-xs text-muted-foreground whitespace-pre-wrap font-mono max-h-96 overflow-auto">
                        {part.content}
                    </pre>
                </div>
            )}
        </ToolCard>
    );
};

export default SkillPart;
