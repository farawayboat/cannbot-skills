/**
 * ToolStep Component
 *
 * Renders a single tool step in the timeline with collapsible details.
 *
 * @module components/Chat/JourneyTimeline/ToolStep
 */

import React, { useCallback } from "react";
import { Clock, ChevronRight, Zap, CheckCircle2 } from "lucide-react";
import { TodoDisplay, ToolUseCard, ToolResultCard } from "../../Tools";
import { getToolIcon } from "../../Common";
import { useVSCode } from "../../../hooks/useVSCode";
import {
    extractTodosFromInput,
    formatDuration,
    formatTokensCompact,
    getToolSummary,
} from "../../../utils";
import { STATUS_LABELS, STATUS_CLASSES } from "./constants";
import { getStepStatus } from "./utils";
import type { ToolStepProps } from "./types";

/**
 * Get friendly content for tool results, avoiding "(no content)" messages
 */
const getFriendlyToolResultContent = (content: string | undefined, toolName: string): string => {
    if (!content) {
        return "Operation completed successfully";
    }
    
    const trimmedContent = content.trim();
    // Check for various forms of "no content" messages
    if (trimmedContent === "" || 
        trimmedContent === "(no content)" || 
        trimmedContent === "no content" ||
        trimmedContent.toLowerCase().includes("no content")) {
        // Provide context-aware success messages
        if (toolName === "execute_command") {
            return "Command executed successfully";
        } else if (toolName === "Edit" || toolName === "MultiEdit" || toolName === "Write") {
            return "File operation completed successfully";
        } else if (toolName === "Read") {
            return "File read operation completed";
        } else {
            return "Operation completed successfully";
        }
    }
    
    return content;
};

/**
 * Renders a tool step with header and collapsible content
 */
export const ToolStep: React.FC<ToolStepProps> = ({
    step,
    forceExpanded,
    isProcessing = true,
    collapsedSteps,
    onToggleStep,
}) => {
    const { postMessage } = useVSCode();
    const status = getStepStatus(step, isProcessing);
    const statusLabel = STATUS_LABELS[status] || status;
    const statusClass = STATUS_CLASSES[status] || STATUS_CLASSES.pending;
    const toolName = step.toolUse?.toolName || step.toolResult?.toolName || "Tool";
    const rawInput = step.toolUse?.rawInput || step.toolResult?.rawInput || {};
    const toolSummary = getToolSummary(toolName, rawInput, 35);
    const duration = step.toolUse?.duration ?? step.toolResult?.duration;
    const tokens = step.toolUse?.tokens ?? step.toolResult?.tokens;
    // Check if this is a Write tool creating a markdown file
    const filePath = (rawInput as { file_path?: string; path?: string })?.file_path || (rawInput as { file_path?: string; path?: string })?.path;
    const isWriteMdFile = toolName === "Write" && typeof filePath === "string" && filePath.endsWith(".md");

    const isCollapsed = forceExpanded
        ? false
        : (collapsedSteps[step.id] ?? (status === "executing" || isWriteMdFile ? false : true));

    // Handle file path click - open markdown preview for md files
    const handleFilePathClick = useCallback((clickedFilePath: string) => {
        if (!clickedFilePath.endsWith('.md')) {
            return;
        }
        // For Write tool, content is in rawInput.content
        // For other tools (Read, Edit, MultiEdit), content is in toolResult.content
        const writeContent = (rawInput as { content?: string })?.content;
        const readContent = step.toolResult?.content;
        const content = writeContent || readContent;
        if (content) {
            postMessage({
                type: "openMarkdownPreview",
                content: content,
                title: clickedFilePath.split('/').pop() || "Markdown Preview",
            });
        }
    }, [postMessage, rawInput, step.toolResult?.content]);

    // TodoWrite specific logic
    const isTodoWrite = toolName === "TodoWrite";
    const todos = isTodoWrite ? extractTodosFromInput(rawInput) : [];

    // Define minimal interface to avoid any
    interface TodoItem {
        status: "completed" | "in_progress" | "pending";
    }

    const todoStats = isTodoWrite
        ? {
              total: todos.length,
              completed: todos.filter((t: TodoItem) => t.status === "completed").length,
              inProgress: todos.filter((t: TodoItem) => t.status === "in_progress").length,
              pending: todos.filter((t: TodoItem) => t.status === "pending").length,
          }
        : null;

    const progressPercent =
        todoStats && todoStats.total > 0
            ? Math.round((todoStats.completed / todoStats.total) * 100)
            : 0;

    return (
        <div
            key={step.id}
            className="w-full glass-panel rounded-lg overflow-hidden transition-all duration-300 hover:border-white/20 hover:shadow-lg"
        >
            {/* Header */}
            <div
                className="flex items-center gap-2 px-4 py-3 cursor-pointer hover:bg-white/5 transition-colors group"
                onClick={() => onToggleStep(step.id, status === "executing")}
            >
                <ChevronRight
                    className={`w-4 h-4 text-white/40 transition-transform duration-200 flex-shrink-0 group-hover:text-white/60 ${isCollapsed ? "" : "rotate-90"}`}
                />

                <div className="text-orange-400 opacity-80 flex-shrink-0 group-hover:opacity-100 transition-opacity">
                    {getToolIcon(toolName)}
                </div>

                <span className="font-medium text-sm text-white/90">{toolName}</span>

                {/* Tool Summary - shown for all tools except TodoWrite which has special stats */}
                {!isTodoWrite && toolSummary && (
                    <span
                        className="text-xs text-white/50 truncate max-w-[180px] font-mono opacity-60 group-hover:opacity-100 transition-opacity"
                        title={toolSummary}
                    >
                        {toolSummary}
                    </span>
                )}

                {/* Common Stats Area - shown for all tools - aligned with PlanGroup header */}
                <div className="ml-auto flex items-center gap-3 flex-shrink-0">
                    {/* TodoWrite specific stats */}
                    {isTodoWrite && todoStats && (
                        <div className="flex items-center gap-3 text-xs">
                            <div className="flex items-center justify-between px-4 py-2 bg-white/5 text-[10px] text-white/40 font-medium uppercase tracking-wider">
                                <div className="flex gap-4">
                                    <span
                                        className={todoStats.completed > 0 ? "text-green-400" : ""}
                                    >
                                        {todoStats.completed} Done
                                    </span>
                                    <span
                                        className={todoStats.inProgress > 0 ? "text-blue-400" : ""}
                                    >
                                        {todoStats.inProgress} Active
                                    </span>
                                    <span
                                        className={todoStats.pending > 0 ? "text-orange-400" : ""}
                                    >
                                        {todoStats.pending} Pending
                                    </span>
                                </div>
                            </div>

                            <div className="flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-white/5 border border-white/5">
                                <span className="text-white/60">
                                    {todoStats.completed}/{todoStats.total}
                                </span>
                            </div>

                            <div className="w-16 h-1.5 rounded-full bg-white/10 overflow-hidden">
                                <div
                                    className="h-full bg-blue-500 transition-all duration-500"
                                    style={{ width: `${progressPercent}%` }}
                                />
                            </div>
                        </div>
                    )}

                    {/* Duration badge - shown for all tools */}
                    {duration !== undefined && (
                        <span className="flex items-center gap-1 text-xs text-white/40 bg-white/5 px-1.5 py-0.5 rounded font-mono">
                            <Clock className="w-3 h-3" />
                            {formatDuration(duration, { abbreviated: true })}
                        </span>
                    )}

                    {/* Tokens badge - shown for all tools */}
                    {tokens !== undefined && (
                        <span className="hidden sm:flex items-center gap-1 text-xs text-white/40 bg-white/5 px-1.5 py-0.5 rounded font-mono">
                            <Zap className="w-3 h-3" />
                            {formatTokensCompact(tokens)}
                        </span>
                    )}

                    {/* Status indicator - shown for all tools - aligned with PlanGroup StatusIcon */}
                    <div className="w-10 flex justify-end flex-shrink-0">
                        {status === "executing" ? (
                            <div className="flex items-center justify-center w-4 h-4">
                                <span className="w-4 h-4 rounded-full border-2 border-orange-400 border-t-transparent animate-spin" />
                            </div>
                        ) : status === "completed" ? (
                            <div className="flex items-center justify-center w-4 h-4">
                                <CheckCircle2 className="w-4 h-4 text-green-400" />
                            </div>
                        ) : (
                            <div className="flex items-center justify-center w-4 h-4">
                                <span
                                    className={`px-2 py-0.5 rounded-full text-[10px] font-medium border ${statusClass}`}
                                >
                                    {statusLabel}
                                </span>
                            </div>
                        )}
                    </div>
                </div>
            </div>

            {/* Expanded Content */}
            {!isCollapsed && (
                <div className="border-t border-white/5 bg-black/20 animate-slide-up px-4 py-3 space-y-3">
                    {/* TodoWrite special handling */}
                    {step.toolUse && toolName === "TodoWrite" ? (
                        <TodoDisplay
                            todos={extractTodosFromInput(step.toolUse.rawInput || {})}
                            title="Todo Update"
                            defaultCollapsed={false}
                            hideHeader={true}
                        />
                    ) : (
                        <div className="space-y-4">
                            {/* Tool Use Section */}
                            {step.toolUse && (
                                <ToolUseCard
                                    toolName={toolName}
                                    input={rawInput}
                                    isExecuting={status === "executing"}
                                    onFilePathClick={handleFilePathClick}
                                    duration={step.toolUse.duration}
                                    tokens={step.toolUse.tokens}
                                    defaultCollapsed={false}
                                    fileContentBefore={step.toolUse.fileContentBefore}
                                    fileContentAfter={step.toolUse.fileContentAfter}
                                    startLine={step.toolUse.startLine}
                                    startLines={step.toolUse.startLines}
                                    variant="embedded"
                                    label="Input"
                                />
                            )}

                            {/* Divider if both exist */}
                            {step.toolUse && step.toolResult && (
                                <div className="h-px bg-white/5 w-full" />
                            )}

                            {/* Tool Result Section */}
                            {step.toolResult && (
                                <ToolResultCard
                                    content={getFriendlyToolResultContent(step.toolResult.content, toolName)}
                                    isError={step.toolResult.isError}
                                    toolName={toolName}
                                    duration={step.toolResult.duration}
                                    tokens={step.toolResult.tokens}
                                    defaultCollapsed={false}
                                    variant="embedded"
                                    label="Output"
                                />
                            )}
                        </div>
                    )}
                </div>
            )}
        </div>
    );
};

export default ToolStep;
