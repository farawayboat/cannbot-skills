/**
 * OpenCode Diff Part
 *
 * 差异内容部件组件
 * 用于渲染 session.diff 事件中的代码差异
 *
 * @module components/OpenCode/parts/DiffPart
 */

import React, { useState } from "react";
import { ChevronDown, ChevronRight, FileCode, Plus, Minus } from "lucide-react";
import { cn } from "../../../../shared/utils/cn";
import { Diff, DiffContent, DiffStats } from "../../../ui/ai-elements/diff";
import { ToolCard } from "../../../ui/tool-card";
import { getToolCategory } from "../../../ui/tool-card";

// ============================================================================
// Types
// ============================================================================

/**
 * FileDiff 数据结构（来自 OpenCode SDK）
 */
export interface FileDiff {
    file: string;
    before: string;
    after: string;
    additions: number;
    deletions: number;
}

export interface DiffPartData {
    id: string;
    type: "diff";
    messageID?: string;
    sessionID?: string;
    diff?: FileDiff[];
}

export interface DiffPartProps {
    /** 部件数据 */
    part: DiffPartData;
}

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 计算总差异统计
 */
function computeTotalStats(diffs: FileDiff[]): { additions: number; deletions: number; files: number } {
    let additions = 0;
    let deletions = 0;
    for (const d of diffs) {
        additions += d.additions;
        deletions += d.deletions;
    }
    return { additions, deletions, files: diffs.length };
}

/**
 * 从文件名提取语言
 */
function detectLanguageFromFilename(filename: string): string {
    const ext = filename.split('.').pop()?.toLowerCase() || '';
    const languageMap: Record<string, string> = {
        ts: 'typescript',
        tsx: 'tsx',
        js: 'javascript',
        jsx: 'jsx',
        py: 'python',
        rs: 'rust',
        go: 'go',
        java: 'java',
        c: 'c',
        cpp: 'cpp',
        cs: 'csharp',
        rb: 'ruby',
        php: 'php',
        swift: 'swift',
        kt: 'kotlin',
        json: 'json',
        yaml: 'yaml',
        yml: 'yaml',
        md: 'markdown',
        html: 'html',
        css: 'css',
        scss: 'scss',
    };
    return languageMap[ext] || 'text';
}

// ============================================================================
// Sub-Components
// ============================================================================

/**
 * 单个文件差异渲染
 */
const SingleFileDiff: React.FC<{ diff: FileDiff }> = ({ diff }) => {
    const [expanded, setExpanded] = useState(true);

    // 如果有 before 和 after 内容，使用双文件模式
    if (diff.before !== undefined && diff.after !== undefined) {
        return (
            <Diff
                mode="files"
                oldFile={{ name: diff.file, content: diff.before }}
                newFile={{ name: diff.file, content: diff.after }}
                className="max-h-96 border-0 shadow-none rounded-none text-[11px]"
            >
                <DiffContent maxHeight={384} showLineNumbers hideFileHeader />
            </Diff>
        );
    }

    // 回退：显示统计信息
    return (
        <div className="px-3.5 py-2.5">
            <div className="flex items-center gap-2 text-sm">
                <span className="flex items-center gap-0.5 text-green-500">
                    <Plus className="w-3 h-3" />
                    {diff.additions}
                </span>
                <span className="flex items-center gap-0.5 text-red-500">
                    <Minus className="w-3 h-3" />
                    {diff.deletions}
                </span>
            </div>
        </div>
    );
};

/**
 * 多文件差异列表
 */
const MultiFileDiffList: React.FC<{ diffs: FileDiff[] }> = ({ diffs }) => {
    const [expandedIndex, setExpandedIndex] = useState<number | null>(0);

    if (diffs.length === 0) return null;

    return (
        <div className="space-y-1">
            {diffs.map((diff, index) => {
                const isExpanded = expandedIndex === index;
                const fileName = diff.file.split('/').pop() || diff.file;

                return (
                    <div key={diff.file + index}>
                        <button
                            type="button"
                            onClick={() => setExpandedIndex(isExpanded ? null : index)}
                            className={cn(
                                "w-full flex items-center gap-2 px-3 py-2 text-sm",
                                "hover:bg-muted/50 transition-colors",
                                "border-l-2",
                                isExpanded ? "border-primary bg-muted/30" : "border-transparent"
                            )}
                        >
                            {isExpanded ? (
                                <ChevronDown className="w-4 h-4 flex-shrink-0" />
                            ) : (
                                <ChevronRight className="w-4 h-4 flex-shrink-0" />
                            )}
                            <FileCode className="w-4 h-4 flex-shrink-0 text-muted-foreground" />
                            <span className="flex-1 text-left truncate font-mono text-xs">
                                {fileName}
                            </span>
                            <span className="flex items-center gap-2 text-xs text-muted-foreground">
                                <span className="flex items-center gap-0.5 text-green-500">
                                    <Plus className="w-3 h-3" />
                                    {diff.additions}
                                </span>
                                <span className="flex items-center gap-0.5 text-red-500">
                                    <Minus className="w-3 h-3" />
                                    {diff.deletions}
                                </span>
                            </span>
                        </button>
                        {isExpanded && (
                            <div className="border-l-2 border-primary/50 ml-3">
                                <SingleFileDiff diff={diff} />
                            </div>
                        )}
                    </div>
                );
            })}
        </div>
    );
};

// ============================================================================
// Main Component
// ============================================================================

export const DiffPart: React.FC<DiffPartProps> = ({ part }) => {
    const diffs = part.diff || [];

    if (diffs.length === 0) {
        return null;
    }

    const stats = computeTotalStats(diffs);
    const subtitle = `${stats.files} 个文件 · +${stats.additions} -${stats.deletions}`;

    return (
        <ToolCard
            icon={<FileCode className="size-3.5" />}
            title="代码变更"
            subtitle={subtitle}
            category="edit"
            defaultOpen={true}
            hasContent={true}
            status="completed"
        >
            <div className="space-y-0">
                {diffs.length === 1 ? (
                    <SingleFileDiff diff={diffs[0]} />
                ) : (
                    <MultiFileDiffList diffs={diffs} />
                )}
            </div>
        </ToolCard>
    );
};

export default DiffPart;
