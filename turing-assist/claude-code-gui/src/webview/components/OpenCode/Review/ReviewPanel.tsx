/**
 * ReviewPanel Component
 *
 * 右侧可折叠的代码审查面板，显示会话期间的文件更改
 * 参考 palot 项目实现
 *
 * @module components/OpenCode/Review/ReviewPanel
 */

import {
    ChevronDown,
    ChevronRight,
    Code,
    FileText,
    Loader2,
    Plus,
    RefreshCw,
    X,
} from "lucide-react";
import React, {
    memo,
    useCallback,
    useEffect,
    useMemo,
    useRef,
    useState,
} from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { cn } from "../../../../shared/utils/cn";

// ============================================================================
// Types
// ============================================================================

/**
 * 文件差异项
 */
export interface FileDiff {
    /** 文件路径 */
    file: string;
    /** 旧内容 */
    oldContent?: string;
    /** 新内容 */
    newContent?: string;
    /** 添加行数 */
    additions: number;
    /** 删除行数 */
    deletions: number;
    /** 是否为新建文件 */
    isNew?: boolean;
    /** 是否为删除文件 */
    isDeleted?: boolean;
    /** 是否为重命名 */
    isRenamed?: boolean;
    /** 旧文件路径（重命名时） */
    oldFile?: string;
}

interface ReviewPanelProps {
    /** 会话 ID */
    sessionId: string | null;
    /** 工作目录 */
    directory: string | null;
    /** 是否打开 */
    isOpen: boolean;
    /** 关闭回调 */
    onClose: () => void;
    /** 差异数据 */
    diffs: FileDiff[];
    /** 是否正在加载 */
    isLoading?: boolean;
    /** 刷新回调 */
    onRefresh?: () => void;
}

// ============================================================================
// Constants
// ============================================================================

const COLLAPSED_ROW_HEIGHT = 32;
const AUTO_COLLAPSE_THRESHOLD = 12;
const LARGE_DIFF_LINE_THRESHOLD = 500;

/**
 * 自动折叠的文件模式
 */
const GENERATED_FILE_PATTERNS: RegExp[] = [
    /(?:^|\/)bun\.lock$/,
    /(?:^|\/)package-lock\.json$/,
    /(?:^|\/)yarn\.lock$/,
    /(?:^|\/)pnpm-lock\.yaml$/,
    /(?:^|\/)dist\//,
    /(?:^|\/)build\//,
    /(?:^|\/)\.next\//,
    /(?:^|\/)node_modules\//,
    /\.map$/,
    /\.min\.(js|css)$/,
];

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 检查是否为生成文件
 */
function isGeneratedFile(filePath: string): boolean {
    return GENERATED_FILE_PATTERNS.some((pattern) => pattern.test(filePath));
}

/**
 * 格式化文件路径
 */
function formatFilePath(filePath: string): string {
    const parts = filePath.split("/");
    if (parts.length <= 2) return filePath;
    return `.../${parts.slice(-2).join("/")}`;
}

/**
 * 获取文件扩展名
 */
function getFileExtension(filePath: string): string {
    const parts = filePath.split(".");
    return parts.length > 1 ? parts[parts.length - 1] : "";
}

// ============================================================================
// DiffView Component (Simplified)
// ============================================================================

interface DiffViewProps {
    diff: FileDiff;
    isCollapsed: boolean;
}

const DiffView = memo(function DiffView({ diff, isCollapsed }: DiffViewProps) {
    if (isCollapsed) return null;

    const lines = useMemo(() => {
        const oldLines = (diff.oldContent || "").split("\n");
        const newLines = (diff.newContent || "").split("\n");
        const maxLines = Math.max(oldLines.length, newLines.length);

        const result: Array<{
            type: "add" | "del" | "context";
            oldNum?: number;
            newNum?: number;
            content: string;
        }> = [];

        // 简化的 diff 算法：逐行比较
        for (let i = 0; i < maxLines; i++) {
            const oldLine = oldLines[i];
            const newLine = newLines[i];

            if (oldLine === undefined && newLine !== undefined) {
                // 新增行
                result.push({ type: "add", newNum: i + 1, content: newLine });
            } else if (oldLine !== undefined && newLine === undefined) {
                // 删除行
                result.push({ type: "del", oldNum: i + 1, content: oldLine });
            } else if (oldLine !== newLine) {
                // 修改行（显示为删除+新增）
                if (oldLine !== undefined) {
                    result.push({ type: "del", oldNum: i + 1, content: oldLine });
                }
                if (newLine !== undefined) {
                    result.push({ type: "add", newNum: i + 1, content: newLine });
                }
            } else {
                // 相同行
                result.push({ type: "context", oldNum: i + 1, newNum: i + 1, content: oldLine || "" });
            }
        }

        return result;
    }, [diff.oldContent, diff.newContent]);

    // 限制显示行数
    const displayLines = lines.slice(0, LARGE_DIFF_LINE_THRESHOLD);
    const hasMoreLines = lines.length > LARGE_DIFF_LINE_THRESHOLD;

    return (
        <div className="font-mono text-xs">
            {displayLines.map((line, idx) => (
                <div
                    key={idx}
                    className={cn(
                        "flex border-l-2",
                        line.type === "add" && "bg-green-500/10 border-l-green-500",
                        line.type === "del" && "bg-red-500/10 border-l-red-500",
                        line.type === "context" && "border-l-transparent"
                    )}
                >
                    {/* 行号 */}
                    <div className="flex shrink-0 border-r border-white/5 bg-white/[0.02]">
                        <span className="w-10 px-2 text-right text-white/30">
                            {line.oldNum || ""}
                        </span>
                        <span className="w-10 border-l border-white/5 px-2 text-right text-white/30">
                            {line.newNum || ""}
                        </span>
                    </div>
                    {/* 内容 */}
                    <pre className="flex-1 overflow-x-auto px-3 py-0.5">
                        <span
                            className={cn(
                                line.type === "add" && "text-green-400",
                                line.type === "del" && "text-red-400",
                                line.type === "context" && "text-white/70"
                            )}
                        >
                            {line.type === "add" && "+ "}
                            {line.type === "del" && "- "}
                            {line.content}
                        </span>
                    </pre>
                </div>
            ))}
            {hasMoreLines && (
                <div className="border-l-2 border-l-transparent bg-white/[0.02] px-3 py-2 text-xs text-white/40">
                    ... 还有 {lines.length - LARGE_DIFF_LINE_THRESHOLD} 行未显示
                </div>
            )}
        </div>
    );
});

// ============================================================================
// DiffItem Component
// ============================================================================

interface DiffItemProps {
    diff: FileDiff;
    isCollapsed: boolean;
    onToggle: () => void;
}

const DiffItem = memo(function DiffItem({ diff, isCollapsed, onToggle }: DiffItemProps) {
    const extension = getFileExtension(diff.file);
    const Icon = extension ? Code : FileText;

    return (
        <div className="border-b border-white/5">
            {/* 文件头部 */}
            <button
                type="button"
                onClick={onToggle}
                className={cn(
                    "flex w-full items-center gap-2 px-3 py-2 text-left transition-colors",
                    "hover:bg-white/5",
                    isCollapsed ? "text-white/60" : "text-white/80"
                )}
            >
                {isCollapsed ? (
                    <ChevronRight className="size-3.5 shrink-0 text-white/40" />
                ) : (
                    <ChevronDown className="size-3.5 shrink-0 text-white/40" />
                )}
                <Icon className="size-3.5 shrink-0 text-white/50" />
                <span className="flex-1 truncate text-sm font-medium">
                    {formatFilePath(diff.file)}
                </span>
                {/* 统计 */}
                <div className="flex shrink-0 items-center gap-2 text-xs">
                    {diff.additions > 0 && (
                        <span className="text-green-400">+{diff.additions}</span>
                    )}
                    {diff.deletions > 0 && (
                        <span className="text-red-400">-{diff.deletions}</span>
                    )}
                    {diff.isNew && (
                        <span className="rounded bg-green-500/20 px-1.5 py-0.5 text-[10px] text-green-400">
                            新文件
                        </span>
                    )}
                    {diff.isDeleted && (
                        <span className="rounded bg-red-500/20 px-1.5 py-0.5 text-[10px] text-red-400">
                            已删除
                        </span>
                    )}
                </div>
            </button>

            {/* Diff 内容 */}
            <DiffView diff={diff} isCollapsed={isCollapsed} />
        </div>
    );
});

// ============================================================================
// ReviewPanel Component
// ============================================================================

export const ReviewPanel = memo(function ReviewPanel({
    sessionId,
    directory,
    isOpen,
    onClose,
    diffs,
    isLoading = false,
    onRefresh,
}: ReviewPanelProps) {
    const [collapsedFiles, setCollapsedFiles] = useState<Set<string>>(new Set());
    const listRef = useRef<HTMLDivElement>(null);

    // 自动折叠逻辑
    const shouldAutoCollapse = diffs.length > AUTO_COLLAPSE_THRESHOLD;

    // 初始化折叠状态
    useEffect(() => {
        if (diffs.length > 0) {
            const initiallyCollapsed = new Set<string>();
            diffs.forEach((diff) => {
                // 如果文件数量超过阈值，全部折叠
                // 或者如果是生成文件，也折叠
                if (shouldAutoCollapse || isGeneratedFile(diff.file)) {
                    initiallyCollapsed.add(diff.file);
                }
            });
            setCollapsedFiles(initiallyCollapsed);
        }
    }, [diffs, shouldAutoCollapse]);

    // 切换折叠状态
    const toggleCollapse = useCallback((file: string) => {
        setCollapsedFiles((prev) => {
            const next = new Set(prev);
            if (next.has(file)) {
                next.delete(file);
            } else {
                next.add(file);
            }
            return next;
        });
    }, []);

    // 全部展开/折叠
    const toggleAll = useCallback(() => {
        if (collapsedFiles.size === diffs.length) {
            setCollapsedFiles(new Set());
        } else {
            setCollapsedFiles(new Set(diffs.map((d) => d.file)));
        }
    }, [collapsedFiles.size, diffs]);

    // 虚拟化列表
    const virtualizer = useVirtualizer({
        count: diffs.length,
        getScrollElement: () => listRef.current,
        estimateSize: (index) => {
            const diff = diffs[index];
            if (collapsedFiles.has(diff.file)) return COLLAPSED_ROW_HEIGHT;
            const lines = Math.min(diff.additions + diff.deletions, 200);
            return COLLAPSED_ROW_HEIGHT + lines * 20;
        },
        overscan: 3,
    });

    // 统计
    const stats = useMemo(() => {
        let additions = 0;
        let deletions = 0;
        const files = diffs.length;
        diffs.forEach((d) => {
            additions += d.additions;
            deletions += d.deletions;
        });
        return { additions, deletions, files };
    }, [diffs]);

    if (!isOpen) return null;

    return (
        <div
            className={cn(
                "flex h-full flex-col border-l border-white/10 bg-[#1a1a1a]",
                "transition-[width] duration-250 ease-in-out"
            )}
        >
            {/* 头部 */}
            <div className="flex items-center justify-between border-b border-white/10 px-4 py-3">
                <div className="flex items-center gap-2">
                    <Code className="size-4 text-orange-400" />
                    <h3 className="text-sm font-medium text-white">代码审查</h3>
                    {stats.files > 0 && (
                        <span className="text-xs text-white/50">
                            ({stats.files} 个文件)
                        </span>
                    )}
                </div>
                <div className="flex items-center gap-1">
                    {onRefresh && (
                        <button
                            type="button"
                            onClick={onRefresh}
                            disabled={isLoading}
                            className="rounded p-1.5 text-white/50 transition-colors hover:bg-white/5 hover:text-white disabled:opacity-50"
                            title="刷新"
                        >
                            <RefreshCw className={cn("size-4", isLoading && "animate-spin")} />
                        </button>
                    )}
                    <button
                        type="button"
                        onClick={onClose}
                        className="rounded p-1.5 text-white/50 transition-colors hover:bg-white/5 hover:text-white"
                        title="关闭"
                    >
                        <X className="size-4" />
                    </button>
                </div>
            </div>

            {/* 统计栏 */}
            {stats.files > 0 && (
                <div className="flex items-center justify-between border-b border-white/5 px-4 py-2 text-xs">
                    <div className="flex items-center gap-3">
                        <span className="text-green-400">+{stats.additions}</span>
                        <span className="text-red-400">-{stats.deletions}</span>
                    </div>
                    <button
                        type="button"
                        onClick={toggleAll}
                        className="text-white/50 hover:text-white"
                    >
                        {collapsedFiles.size === diffs.length ? "全部展开" : "全部折叠"}
                    </button>
                </div>
            )}

            {/* 内容区 */}
            <div ref={listRef} className="flex-1 overflow-y-auto">
                {isLoading && (
                    <div className="flex items-center justify-center gap-2 py-8 text-sm text-white/50">
                        <Loader2 className="size-4 animate-spin" />
                        加载中...
                    </div>
                )}

                {!isLoading && diffs.length === 0 && (
                    <div className="flex flex-col items-center justify-center gap-2 py-12 text-white/40">
                        <FileText className="size-8" />
                        <p className="text-sm">暂无文件更改</p>
                    </div>
                )}

                {!isLoading && diffs.length > 0 && (
                    <div
                        style={{
                            height: `${virtualizer.getTotalSize()}px`,
                            position: "relative",
                        }}
                    >
                        {virtualizer.getVirtualItems().map((virtualItem) => {
                            const diff = diffs[virtualItem.index];
                            return (
                                <div
                                    key={diff.file}
                                    style={{
                                        position: "absolute",
                                        top: 0,
                                        left: 0,
                                        width: "100%",
                                        height: `${virtualItem.size}px`,
                                        transform: `translateY(${virtualItem.start}px)`,
                                    }}
                                >
                                    <DiffItem
                                        diff={diff}
                                        isCollapsed={collapsedFiles.has(diff.file)}
                                        onToggle={() => toggleCollapse(diff.file)}
                                    />
                                </div>
                            );
                        })}
                    </div>
                )}
            </div>
        </div>
    );
});

export default ReviewPanel;
