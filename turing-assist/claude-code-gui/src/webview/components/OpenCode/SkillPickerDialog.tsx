/**
 * Skill Picker Dialog
 *
 * skills选择器对话框，通过 /skills 命令打开
 * 支持模糊搜索、键盘导航、手动加载和刷新
 *
 * @module components/OpenCode/SkillPickerDialog
 */

import fuzzysort from "fuzzysort";
import {
    ArrowDownNarrowWide,
    BookOpen,
    Cloud,
    FileArchive,
    Folder,
    FolderOpen,
    FolderPlus,
    Loader2,
    RefreshCw,
    Search,
    Trash2,
} from "lucide-react";
import React, {
    memo,
    useCallback,
    useDeferredValue,
    useEffect,
    useMemo,
    useRef,
    useState,
} from "react";
import type { Skill } from "../../../shared/types/slash-commands";
import { cn } from "../../../shared/utils/cn";
import { useOpenCodeSkills } from "../../hooks/useOpenCodeSkills";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogHeader,
    DialogTitle,
} from "../../ui/dialog";

// ============================================================================
// Types
// ============================================================================

interface SkillPickerDialogProps {
    /** 是否打开 */
    open: boolean;
    /** 打开/关闭状态变化回调 */
    onOpenChange: (open: boolean) => void;
    /** 工作目录 */
    directory: string | null;
    /** skills列表（可选，如果不传则使用 hook 获取） */
    skills?: Skill[];
    /** 是否正在加载（可选，如果不传则使用 hook 状态） */
    isLoading?: boolean;
    /** 选择skills回调 - 插入 /skillname 到输入框 */
    onSelect: (skillName: string) => void;
    /** 刷新回调（可选，当传入外部 skills 时使用此回调刷新） */
    onRefresh?: () => void;
}

interface LoadPathDialogProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    onLoad: (path: string) => void;
    onScan: (path: string) => void;
    isLoading: boolean;
    error: string | null;
    scanResult: { loadedSkills: string[]; errors: string[] } | null;
}

interface DeleteConfirmDialogProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    skillName: string;
    onConfirm: () => void;
    isLoading: boolean;
    error: string | null;
    onClearError?: () => void;
}

// ============================================================================
// Load Path Dialog Component
// ============================================================================

type LoadMode = "single" | "batch";

const LoadPathDialog = memo(function LoadPathDialog({
    open,
    onOpenChange,
    onLoad,
    onScan,
    isLoading,
    error,
    scanResult,
}: LoadPathDialogProps) {
    const [path, setPath] = useState("");
    const [mode, setMode] = useState<LoadMode>("single");
    const [isBrowsingFolder, setIsBrowsingFolder] = useState(false);
    const [isBrowsingZip, setIsBrowsingZip] = useState(false);
    const inputRef = useRef<HTMLInputElement>(null);

    // 打开时聚焦输入框
    useEffect(() => {
        if (open) {
            setPath("");
            setMode("single");
            requestAnimationFrame(() => {
                inputRef.current?.focus();
            });
        }
    }, [open]);

    // 监听浏览结果
    useEffect(() => {
        const handler = (event: MessageEvent) => {
            const msg = event.data;
            if (msg?.type === "opencode.skillPathPicked") {
                setIsBrowsingFolder(false);
                setIsBrowsingZip(false);
                if (msg.path) {
                    setPath(msg.path);
                }
            }
        };

        window.addEventListener("message", handler);
        return () => window.removeEventListener("message", handler);
    }, []);

    const handleSubmit = useCallback(
        (e: React.FormEvent) => {
            e.preventDefault();
            if (path.trim()) {
                if (mode === "single") {
                    onLoad(path.trim());
                } else {
                    onScan(path.trim());
                }
            }
        },
        [path, mode, onLoad, onScan]
    );

    const handleBrowseFolder = useCallback(() => {
        setIsBrowsingFolder(true);
        (window as any).vscode?.postMessage({
            type: "opencode.pickSkillFolder",
        });
    }, []);

    const handleBrowseZip = useCallback(() => {
        setIsBrowsingZip(true);
        (window as any).vscode?.postMessage({
            type: "opencode.pickSkillZip",
        });
    }, []);

    const isBrowsing = isBrowsingFolder || isBrowsingZip;

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-md max-h-[80vh] gap-0 p-0 overflow-hidden flex flex-col" showCloseButton={false}>
                <DialogHeader className="p-4 pb-0 shrink-0">
                    <DialogTitle className="flex items-center gap-2 text-base">
                        <FolderPlus className="size-4" />
                        加载 Skill
                    </DialogTitle>
                    <DialogDescription>
                        {mode === "single"
                            ? "加载单个 skill 目录或 Zip 包"
                            : "扫描父目录，批量加载所有包含 SKILL.md 的子目录"}
                    </DialogDescription>
                </DialogHeader>

                <form onSubmit={handleSubmit} className="p-4 flex flex-col overflow-hidden">
                    {/* 模式切换 */}
                    <div className="mb-3 flex gap-1 rounded-lg bg-white/5 p-1 shrink-0">
                        <button
                            type="button"
                            onClick={() => setMode("single")}
                            className={cn(
                                "flex-1 rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
                                mode === "single"
                                    ? "bg-orange-500 text-white"
                                    : "text-white/60 hover:text-white"
                            )}
                        >
                            单个加载
                        </button>
                        <button
                            type="button"
                            onClick={() => setMode("batch")}
                            className={cn(
                                "flex-1 rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
                                mode === "batch"
                                    ? "bg-orange-500 text-white"
                                    : "text-white/60 hover:text-white"
                            )}
                        >
                            批量扫描
                        </button>
                    </div>

                    {/* 路径输入 */}
                    <div className="flex gap-2 shrink-0">
                        <input
                            ref={inputRef}
                            value={path}
                            onChange={(e) => setPath(e.target.value)}
                            placeholder={
                                mode === "single"
                                    ? "例如: ~/.claude/skills/my-skill"
                                    : "例如: ~/.claude/skills"
                            }
                            className={cn(
                                "flex-1 min-w-0 rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm",
                                "text-white placeholder-white/30",
                                "focus:border-orange-500/50 focus:outline-none focus:ring-1 focus:ring-orange-500/20"
                            )}
                        />
                        {mode === "single" ? (
                            <>
                                <button
                                    type="button"
                                    onClick={handleBrowseFolder}
                                    disabled={isBrowsing}
                                    title="选择文件夹"
                                    className={cn(
                                        "flex items-center justify-center rounded-lg border border-white/10 bg-white/5 px-3 py-2",
                                        "text-white/70 hover:bg-white/10 hover:text-white",
                                        "disabled:cursor-not-allowed disabled:opacity-50"
                                    )}
                                >
                                    {isBrowsingFolder ? (
                                        <Loader2 className="size-4 animate-spin" />
                                    ) : (
                                        <FolderOpen className="size-4" />
                                    )}
                                </button>
                                <button
                                    type="button"
                                    onClick={handleBrowseZip}
                                    disabled={isBrowsing}
                                    title="选择 Zip 包"
                                    className={cn(
                                        "flex items-center justify-center rounded-lg border border-white/10 bg-white/5 px-3 py-2",
                                        "text-white/70 hover:bg-white/10 hover:text-white",
                                        "disabled:cursor-not-allowed disabled:opacity-50"
                                    )}
                                >
                                    {isBrowsingZip ? (
                                        <Loader2 className="size-4 animate-spin" />
                                    ) : (
                                        <FileArchive className="size-4" />
                                    )}
                                </button>
                            </>
                        ) : (
                            <button
                                type="button"
                                onClick={handleBrowseFolder}
                                disabled={isBrowsing}
                                title="选择父目录"
                                className={cn(
                                    "flex items-center justify-center rounded-lg border border-white/10 bg-white/5 px-3 py-2",
                                    "text-white/70 hover:bg-white/10 hover:text-white",
                                    "disabled:cursor-not-allowed disabled:opacity-50"
                                )}
                            >
                                {isBrowsingFolder ? (
                                    <Loader2 className="size-4 animate-spin" />
                                ) : (
                                    <FolderOpen className="size-4" />
                                )}
                            </button>
                        )}
                    </div>

                    {/* 单个加载错误 */}
                    {mode === "single" && error && (
                        <p className="mt-2 text-xs text-red-400">{error}</p>
                    )}

                    {/* 批量扫描结果 - 可滚动区域 */}
                    {mode === "batch" && scanResult && (
                        <div className="mt-3 flex-1 overflow-y-auto space-y-2 min-h-0">
                            {scanResult.loadedSkills.length > 0 && (
                                <div className="rounded-md bg-green-500/10 p-2">
                                    <p className="text-xs text-green-400 font-medium">
                                        成功加载 {scanResult.loadedSkills.length} 个 skills:
                                    </p>
                                    <p className="text-xs text-green-300/70 break-all">
                                        {scanResult.loadedSkills.join(", ")}
                                    </p>
                                </div>
                            )}
                            {scanResult.errors.length > 0 && (
                                <div className="rounded-md bg-red-500/10 p-2">
                                    <p className="text-xs text-red-400 font-medium">
                                        {scanResult.errors.length} 个失败:
                                    </p>
                                    <ul className="text-xs text-red-300/70">
                                        {scanResult.errors.slice(0, 3).map((err, i) => (
                                            <li key={i} className="truncate">{err}</li>
                                        ))}
                                        {scanResult.errors.length > 3 && (
                                            <li>...还有 {scanResult.errors.length - 3} 个</li>
                                        )}
                                    </ul>
                                </div>
                            )}
                        </div>
                    )}

                    {/* 底部按钮 - 固定不滚动 */}
                    <div className="mt-4 flex justify-end gap-2 shrink-0">
                        <button
                            type="button"
                            onClick={() => onOpenChange(false)}
                            className={cn(
                                "rounded-md px-3 py-1.5 text-sm transition-colors",
                                "text-white/70 hover:bg-white/5 hover:text-white"
                            )}
                        >
                            取消
                        </button>
                        <button
                            type="submit"
                            disabled={!path.trim() || isLoading}
                            className={cn(
                                "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors",
                                "bg-orange-500 text-white hover:bg-orange-600",
                                "disabled:cursor-not-allowed disabled:opacity-50"
                            )}
                        >
                            {isLoading && (
                                <Loader2 className="size-3 animate-spin" />
                            )}
                            {mode === "single" ? "加载" : "扫描并加载"}
                        </button>
                    </div>
                </form>
            </DialogContent>
        </Dialog>
    );
});

// ============================================================================
// Delete Confirm Dialog Component
// ============================================================================

const DeleteConfirmDialog = memo(function DeleteConfirmDialog({
    open,
    onOpenChange,
    skillName,
    onConfirm,
    isLoading,
    error,
    onClearError,
}: DeleteConfirmDialogProps) {
    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-sm gap-0 p-0" showCloseButton={false}>
                <DialogHeader className="p-4 pb-0">
                    <DialogTitle className="flex items-center gap-2 text-base text-red-400">
                        <Trash2 className="size-4" />
                        确认删除
                    </DialogTitle>
                    <DialogDescription>
                        确定要删除 skill "{skillName}" 吗？此操作不可撤销。
                    </DialogDescription>
                </DialogHeader>

                {/* 错误提示 */}
                {error && (
                    <div className="px-4 pb-0">
                        <div className="rounded-md bg-red-500/10 p-2">
                            <p className="text-xs text-red-400 font-medium">
                                删除失败
                            </p>
                            <p className="text-xs text-red-300/70">
                                {error}
                            </p>
                        </div>
                    </div>
                )}

                <div className="p-4">
                    <div className="flex justify-end gap-2">
                        <button
                            type="button"
                            onClick={() => {
                                onOpenChange(false);
                                onClearError?.();
                            }}
                            disabled={isLoading}
                            className={cn(
                                "rounded-md px-3 py-1.5 text-sm transition-colors",
                                "text-white/70 hover:bg-white/5 hover:text-white",
                                "disabled:cursor-not-allowed disabled:opacity-50"
                            )}
                        >
                            取消
                        </button>
                        <button
                            type="button"
                            onClick={onConfirm}
                            disabled={isLoading}
                            className={cn(
                                "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors",
                                "bg-red-500 text-white hover:bg-red-600",
                                "disabled:cursor-not-allowed disabled:opacity-50"
                            )}
                        >
                            {isLoading && (
                                <Loader2 className="size-3 animate-spin" />
                            )}
                            删除
                        </button>
                    </div>
                </div>
            </DialogContent>
        </Dialog>
    );
});

// ============================================================================
// SkillPickerDialog Component
// ============================================================================

// ============================================================================
// Types for Sorting and Grouping
// ============================================================================

type SortOption = "name" | "source";
type GroupOption = "none" | "source";

interface SkillWithMeta extends Skill {
    _source: "local" | "server";
    _sortKey: string;
}

// ============================================================================
// SkillItem Component
// ============================================================================

interface SkillItemProps {
    skill: SkillWithMeta;
    idx: number;
    activeIndex: number;
    highlightedSkill: string | null;
    onSelect: (skill: Skill) => void;
    onHover: (idx: number) => void;
    onDelete: (skill: SkillWithMeta) => void;
}

const SkillItem = memo(function SkillItem({
    skill,
    idx,
    activeIndex,
    highlightedSkill,
    onSelect,
    onHover,
    onDelete,
}: SkillItemProps) {
    const isHighlighted = skill.name === highlightedSkill;
    const isActive = idx === activeIndex;
    // 所有 skill 都可以删除（会同时删除本地和服务器）
    const canDelete = true;

    const handleDeleteClick = useCallback(
        (e: React.MouseEvent) => {
            e.stopPropagation(); // 阻止触发 onSelect
            onDelete(skill);
        },
        [skill, onDelete]
    );

    return (
        <div
            data-active={isActive}
            data-skill-name={skill.name}
            className={cn(
                "group relative flex w-full flex-col gap-0.5 rounded-md px-3 py-2 text-left transition-colors",
                isHighlighted
                    ? "bg-green-500/20 text-green-400 ring-1 ring-green-500/50"
                    : isActive
                        ? "bg-orange-500/10 text-orange-400"
                        : "text-white/80 hover:bg-white/5"
            )}
            onClick={() => onSelect(skill)}
            onMouseEnter={() => onHover(idx)}
        >
            <span className="flex items-center gap-1.5 text-sm font-medium">
                {skill._source === "local" ? (
                    <Folder className="size-3 text-white/40" />
                ) : (
                    <Cloud className="size-3 text-white/40" />
                )}
                {skill.name}
                {isHighlighted && (
                    <span className="rounded bg-green-500/30 px-1.5 py-0.5 text-[10px] text-green-300">
                        新加载
                    </span>
                )}
                {skill.isSymlink && (
                    <span className="rounded bg-blue-500/30 px-1.5 py-0.5 text-[10px] text-blue-300 flex items-center gap-1" title={`符号链接 -> ${skill.symlinkTarget}`}>
                        <FolderOpen className="size-3" />
                        符号链接
                    </span>
                )}
            </span>
            {skill.description && (
                <span className="line-clamp-2 text-xs text-white/50">
                    {skill.description}
                </span>
            )}
            {skill.location && (
                <span className="mt-0.5 truncate text-xs text-white/30" title={skill.location}>
                    {skill.location}
                </span>
            )}
            {/* 删除按钮 */}
            {canDelete && (
                <button
                    type="button"
                    onClick={handleDeleteClick}
                    title="删除 skill"
                    className={cn(
                        "absolute right-2 top-1/2 -translate-y-1/2",
                        "flex items-center justify-center rounded p-1",
                        "text-white/30 hover:bg-red-500/20 hover:text-red-400",
                        "opacity-0 transition-opacity group-hover:opacity-100"
                    )}
                >
                    <Trash2 className="size-3.5" />
                </button>
            )}
        </div>
    );
});

// ============================================================================
// SkillPickerDialog Component
// ============================================================================

export const SkillPickerDialog = memo(function SkillPickerDialog({
    open,
    onOpenChange,
    directory,
    skills: externalSkills,
    isLoading: externalIsLoading,
    onSelect,
    onRefresh: externalOnRefresh,
}: SkillPickerDialogProps) {
    const [search, setSearch] = useState("");
    const [activeIndex, setActiveIndex] = useState(0);

    // 使用 useDeferredValue 延迟搜索值，优化快速输入时的性能
    const deferredSearch = useDeferredValue(search);
    const [showLoadDialog, setShowLoadDialog] = useState(false);
    const [loadError, setLoadError] = useState<string | null>(null);
    const [isLoadLoading, setIsLoadLoading] = useState(false);
    const [highlightedSkill, setHighlightedSkill] = useState<string | null>(null);
    const [sortBy, setSortBy] = useState<SortOption>("name");
    const [groupBy, setGroupBy] = useState<GroupOption>("none");

    // 删除相关状态
    const [showDeleteDialog, setShowDeleteDialog] = useState(false);
    const [skillToDelete, setSkillToDelete] = useState<SkillWithMeta | null>(null);
    const [isDeleteLoading, setIsDeleteLoading] = useState(false);
    const [deleteError, setDeleteError] = useState<string | null>(null);
    const [shouldRestoreScroll, setShouldRestoreScroll] = useState(false); // 是否需要恢复滚动位置

    // 批量扫描相关状态
    const [isScanLoading, setIsScanLoading] = useState(false);
    const [scanResult, setScanResult] = useState<{ loadedSkills: string[]; errors: string[] } | null>(null);

    const searchInputRef = useRef<HTMLInputElement>(null);
    const listRef = useRef<HTMLDivElement>(null);
    const scrollPositionRef = useRef<number>(0); // 保存删除前的滚动位置

    // 使用 hook 获取 skills（如果外部没有传入）
    const {
        skills: hookSkills,
        isLoading: hookIsLoading,
        error,
        refetch,
    } = useOpenCodeSkills({ enabled: open && !externalSkills });

    // 决定使用哪个数据源
    const skills = externalSkills ?? hookSkills;
    const isLoading = externalIsLoading ?? hookIsLoading;

    // 为 skills 添加元数据（来源信息）
    const skillsWithMeta = useMemo<SkillWithMeta[]>(() => {
        return skills.map((skill) => {
            // 判断来源：本地路径包含 .claude/skills/
            const isLocal = skill.location?.includes(".claude/skills/") ?? false;
            return {
                ...skill,
                _source: isLocal ? "local" : ("server" as const),
                _sortKey: skill.name.toLowerCase(),
            };
        });
    }, [skills]);

    // 排序后的 skills
    const sortedSkills = useMemo<SkillWithMeta[]>(() => {
        const sorted = [...skillsWithMeta];
        if (sortBy === "name") {
            sorted.sort((a, b) => a._sortKey.localeCompare(b._sortKey));
        } else if (sortBy === "source") {
            sorted.sort((a, b) => {
                // 本地优先，然后按名称排序
                if (a._source !== b._source) {
                    return a._source === "local" ? -1 : 1;
                }
                return a._sortKey.localeCompare(b._sortKey);
            });
        }
        return sorted;
    }, [skillsWithMeta, sortBy]);

    // 模糊搜索过滤（使用延迟搜索值优化性能）
    const filteredSkills = useMemo<SkillWithMeta[]>(() => {
        if (!deferredSearch) return sortedSkills;
        const results = fuzzysort.go(deferredSearch, sortedSkills, {
            keys: ["name", "description"],
            threshold: 0.3,
        });
        return results.map((r) => r.obj);
    }, [sortedSkills, deferredSearch]);

    // 分组后的 skills
    const groupedSkills = useMemo(() => {
        if (groupBy === "none") {
            return { all: filteredSkills };
        }
        const groups: Record<string, SkillWithMeta[]> = {};
        for (const skill of filteredSkills) {
            const groupKey = skill._source === "local" ? "本地 Skills" : "服务器 Skills";
            if (!groups[groupKey]) {
                groups[groupKey] = [];
            }
            groups[groupKey].push(skill);
        }
        return groups;
    }, [filteredSkills, groupBy]);

    // 搜索是否正在延迟处理
    const isSearchPending = search !== deferredSearch;

    // 调试：打印 skills 和 highlightedSkill 状态
    useEffect(() => {
        console.log("[SkillPickerDialog] Skills updated - skillsCount:", skills.length,
            "skillNames:", skills.map(s => s.name).join(","),
            "highlightedSkill:", highlightedSkill,
            "externalSkills:", externalSkills?.length);
    }, [skills, highlightedSkill, externalSkills]);

    // 重置状态
    useEffect(() => {
        if (open) {
            setSearch("");
            setActiveIndex(0);
            setLoadError(null);
            setHighlightedSkill(null);
            // 聚焦搜索输入框
            requestAnimationFrame(() => {
                searchInputRef.current?.focus();
            });
        }
    }, [open]);

    // 重置活动索引
    useEffect(() => {
        setActiveIndex(0);
    }, [filteredSkills.length, search]);

    // 自动滚动到活动项
    useEffect(() => {
        const list = listRef.current;
        if (!list) return;
        const active = list.querySelector("[data-active=true]");
        if (active) {
            active.scrollIntoView({ block: "nearest" });
        }
    }, [activeIndex]);

    // 自动滚动到高亮的 skill
    useEffect(() => {
        if (!highlightedSkill) return;
        const list = listRef.current;
        if (!list) return;

        // 等待列表渲染完成后滚动
        const timer = setTimeout(() => {
            const highlighted = list.querySelector(`[data-skill-name="${highlightedSkill}"]`);
            if (highlighted) {
                highlighted.scrollIntoView({ block: "center", behavior: "smooth" });
            }
        }, 100);

        return () => clearTimeout(timer);
    }, [highlightedSkill, skills]);

    // 删除后恢复滚动位置
    useEffect(() => {
        if (!shouldRestoreScroll || !listRef.current) return;

        // 使用 requestAnimationFrame 确保 DOM 更新完成后再恢复滚动位置
        requestAnimationFrame(() => {
            if (listRef.current) {
                listRef.current.scrollTop = scrollPositionRef.current;
            }
            setShouldRestoreScroll(false);
        });
    }, [skills, shouldRestoreScroll]); // 监听 skills 变化和 shouldRestoreScroll 状态

    // 处理选择
    const handleSelect = useCallback(
        (skill: Skill) => {
            onSelect(skill.name);
            onOpenChange(false);
        },
        [onSelect, onOpenChange]
    );

    // 键盘事件处理
    const handleKeyDown = useCallback(
        (e: React.KeyboardEvent) => {
            if (filteredSkills.length === 0) return;

            switch (e.key) {
                case "ArrowDown": {
                    e.preventDefault();
                    setActiveIndex((i) => (i + 1) % filteredSkills.length);
                    break;
                }
                case "ArrowUp": {
                    e.preventDefault();
                    setActiveIndex(
                        (i) => (i - 1 + filteredSkills.length) % filteredSkills.length
                    );
                    break;
                }
                case "Enter": {
                    e.preventDefault();
                    const selected = filteredSkills[activeIndex];
                    if (selected) handleSelect(selected);
                    break;
                }
            }
        },
        [filteredSkills, activeIndex, handleSelect]
    );

    // 处理刷新
    const handleRefresh = useCallback(() => {
        // 如果传入了外部刷新回调，使用它；否则使用 hook 的 refetch
        if (externalOnRefresh) {
            externalOnRefresh();
        } else {
            refetch();
        }
    }, [externalOnRefresh, refetch]);

    // 处理加载
    const handleLoadFromPath = useCallback((skillPath: string) => {
        setIsLoadLoading(true);
        setLoadError(null);

        (window as any).vscode?.postMessage({
            type: "opencode.loadSkillFromPath",
            skillPath,
        });
    }, []);

    // 监听加载结果
    useEffect(() => {
        const handler = (event: MessageEvent) => {
            const msg = event.data;
            console.log("[SkillPickerDialog] Received message:", msg?.type, msg);
            if (msg?.type === "opencode.skillLoaded") {
                console.log("[SkillPickerDialog] skillLoaded message received:", {
                    success: msg.success,
                    skillName: msg.skillName,
                    error: msg.error,
                });
                setIsLoadLoading(false);
                if (msg.success && msg.skillName) {
                    console.log("[SkillPickerDialog] Loading successful, calling refetch");
                    setShowLoadDialog(false);
                    setHighlightedSkill(msg.skillName);
                    refetch(); // 刷新列表
                    // 3秒后取消高亮
                    setTimeout(() => setHighlightedSkill(null), 3000);
                } else {
                    console.log("[SkillPickerDialog] Loading failed:", msg.error);
                    setLoadError(msg.error || "加载失败");
                }
            }
            // 监听删除结果
            if (msg?.type === "opencode.skillDeleted") {
                console.log("[SkillPickerDialog] skillDeleted message received:", msg);
                setIsDeleteLoading(false);
                if (msg.success) {
                    setShowDeleteDialog(false);
                    setSkillToDelete(null);
                    setDeleteError(null);
                    setShouldRestoreScroll(true); // 标记需要恢复滚动位置
                    refetch(); // 刷新列表
                } else {
                    // 显示错误提示在弹窗中（不使用 alert，因为 sandboxed document 不支持）
                    console.log("[SkillPickerDialog] Delete failed:", msg.error);
                    setDeleteError(msg.error || "删除失败");
                }
            }
            // 监听批量扫描结果
            if (msg?.type === "opencode.skillsScanned") {
                console.log("[SkillPickerDialog] skillsScanned message received:", msg);
                setIsScanLoading(false);
                if (msg.success || msg.loadedSkills?.length > 0) {
                    setScanResult({
                        loadedSkills: msg.loadedSkills || [],
                        errors: msg.errors || [],
                    });
                    if (msg.loadedSkills?.length > 0) {
                        refetch(); // 刷新列表
                    }
                } else {
                    setScanResult({
                        loadedSkills: [],
                        errors: msg.errors || ["扫描失败"],
                    });
                }
            }
        };

        window.addEventListener("message", handler);
        return () => window.removeEventListener("message", handler);
    }, [refetch]);

    // 处理删除请求
    const handleDeleteRequest = useCallback((skill: SkillWithMeta) => {
        setSkillToDelete(skill);
        setDeleteError(null); // 清除之前的错误状态
        setShowDeleteDialog(true);
    }, []);

    // 处理删除确认
    const handleDeleteConfirm = useCallback(() => {
        if (!skillToDelete) return;

        // 保存当前滚动位置
        if (listRef.current) {
            scrollPositionRef.current = listRef.current.scrollTop;
        }

        setIsDeleteLoading(true);
        (window as any).vscode?.postMessage({
            type: "opencode.deleteSkill",
            skillName: skillToDelete.name,
        });
    }, [skillToDelete]);

    // 处理批量扫描
    const handleScanDirectory = useCallback((parentPath: string) => {
        setIsScanLoading(true);
        setScanResult(null);

        (window as any).vscode?.postMessage({
            type: "opencode.scanSkillsDirectory",
            parentPath,
        });
    }, []);

    // 格式化路径显示（缩短过长的路径）
    const formatLocation = useCallback((location: string) => {
        // 替换 home 目录为 ~
        let formatted = location.replace(/^\/Users\/[^/]+/, "~");
        formatted = formatted.replace(/^\/home\/[^/]+/, "~");
        formatted = formatted.replace(/^C:\\Users\\[^\\]+/, "~");

        // 如果路径仍然很长，截断中间部分
        if (formatted.length > 50) {
            const parts = formatted.split("/");
            if (parts.length > 4) {
                return `.../${parts.slice(-3).join("/")}`;
            }
        }

        return formatted;
    }, []);

    return (
        <>
            <Dialog open={open} onOpenChange={onOpenChange}>
                <DialogContent className="max-w-lg gap-0 p-0" showCloseButton={false}>
                    <DialogHeader className="p-4 pb-0">
                        <DialogTitle className="flex items-center gap-2 text-base">
                            <BookOpen className="size-4" />
                            Skills
                        </DialogTitle>
                        <DialogDescription>选择要使用的 skills</DialogDescription>
                    </DialogHeader>

                    {/* 搜索输入框 */}
                    <div className="relative px-4 pt-3">
                        <Search className="absolute left-7 top-1/2 mt-1 size-4 -translate-y-1/2 text-white/50" />
                        <input
                            ref={searchInputRef}
                            value={search}
                            onChange={(e) => setSearch(e.target.value)}
                            onKeyDown={handleKeyDown}
                            placeholder="搜索 skills..."
                            className={cn(
                                "w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2 pl-9 text-sm",
                                "text-white placeholder-white/30",
                                "focus:border-orange-500/50 focus:outline-none focus:ring-1 focus:ring-orange-500/20"
                            )}
                        />
                    </div>

                    {/* skills列表 */}
                    <div
                        ref={listRef}
                        className="max-h-72 overflow-y-auto px-2 py-2"
                    >
                        {isLoading && (
                            <div className="flex items-center justify-center gap-2 py-8 text-sm text-white/50">
                                <Loader2 className="size-4 animate-spin" />
                                加载中...
                            </div>
                        )}

                        {error && (
                            <div className="py-8 text-center text-sm text-red-400">
                                {error}
                            </div>
                        )}

                        {!isLoading && !error && filteredSkills.length === 0 && (
                            <div className="py-8 text-center text-sm text-white/50">
                                {deferredSearch ? "未找到 skills" : "暂无可用 skills"}
                            </div>
                        )}

                        {!isLoading &&
                            !error &&
                            (groupBy === "none" ? (
                                // 无分组渲染
                                filteredSkills.map((skill, idx) => (
                                    <SkillItem
                                        key={skill.name}
                                        skill={skill}
                                        idx={idx}
                                        activeIndex={activeIndex}
                                        highlightedSkill={highlightedSkill}
                                        onSelect={handleSelect}
                                        onHover={setActiveIndex}
                                        onDelete={handleDeleteRequest}
                                    />
                                ))
                            ) : (
                                // 分组渲染
                                Object.entries(groupedSkills).map(([groupName, groupSkills]) => (
                                    <div key={groupName} className="mb-2">
                                        <div className="flex items-center gap-2 px-2 py-1 text-xs font-medium text-white/40">
                                            {groupName === "本地 Skills" ? (
                                                <Folder className="size-3" />
                                            ) : (
                                                <Cloud className="size-3" />
                                            )}
                                            {groupName}
                                            <span className="text-white/30">({groupSkills.length})</span>
                                        </div>
                                        {groupSkills.map((skill, idx) => (
                                            <SkillItem
                                                key={skill.name}
                                                skill={skill}
                                                idx={idx}
                                                activeIndex={activeIndex}
                                                highlightedSkill={highlightedSkill}
                                                onSelect={handleSelect}
                                                onHover={setActiveIndex}
                                                onDelete={handleDeleteRequest}
                                            />
                                        ))}
                                    </div>
                                ))
                            ))}
                    </div>

                    {/* 底部操作按钮 */}
                    <div className="flex items-center justify-between gap-2 border-t border-white/10 px-4 py-2">
                        {/* 左侧：统计和排序 */}
                        <div className="flex items-center gap-2">
                            <span className="text-xs text-white/40">
                                {skills.length} 个 skills
                            </span>
                            <div className="flex items-center gap-1">
                                <button
                                    type="button"
                                    onClick={() => setSortBy(sortBy === "name" ? "source" : "name")}
                                    className={cn(
                                        "flex items-center gap-1 rounded px-1.5 py-0.5 text-xs transition-colors",
                                        "text-white/40 hover:bg-white/5 hover:text-white/60"
                                    )}
                                    title={sortBy === "name" ? "按名称排序" : "按来源排序"}
                                >
                                    <ArrowDownNarrowWide className="size-3" />
                                    {sortBy === "name" ? "名称" : "来源"}
                                </button>
                                <button
                                    type="button"
                                    onClick={() => setGroupBy(groupBy === "none" ? "source" : "none")}
                                    className={cn(
                                        "flex items-center gap-1 rounded px-1.5 py-0.5 text-xs transition-colors",
                                        groupBy !== "none" && "bg-white/10 text-white/70",
                                        "text-white/40 hover:bg-white/5 hover:text-white/60"
                                    )}
                                    title={groupBy === "none" ? "按来源分组" : "取消分组"}
                                >
                                    <FolderOpen className="size-3" />
                                    分组
                                </button>
                            </div>
                        </div>
                        {/* 右侧：操作按钮 */}
                        <div className="flex items-center gap-2">
                            <button
                                type="button"
                                onClick={() => setShowLoadDialog(true)}
                                className={cn(
                                    "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs transition-colors",
                                    "text-white/60 hover:bg-white/5 hover:text-white"
                                )}
                            >
                                <FolderPlus className="size-3" />
                                加载
                            </button>
                            <button
                                type="button"
                                onClick={handleRefresh}
                                disabled={isLoading}
                                className={cn(
                                    "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs transition-colors",
                                    "text-white/60 hover:bg-white/5 hover:text-white",
                                    "disabled:cursor-not-allowed disabled:opacity-50"
                                )}
                            >
                                <RefreshCw
                                    className={cn("size-3", isLoading && "animate-spin")}
                                />
                                刷新
                            </button>
                        </div>
                    </div>
                </DialogContent>
            </Dialog>

            {/* 加载对话框 */}
            <LoadPathDialog
                open={showLoadDialog}
                onOpenChange={(open) => {
                    setShowLoadDialog(open);
                    if (!open) setScanResult(null);
                }}
                onLoad={handleLoadFromPath}
                onScan={handleScanDirectory}
                isLoading={isLoadLoading || isScanLoading}
                error={loadError}
                scanResult={scanResult}
            />

            {/* 删除确认对话框 */}
            <DeleteConfirmDialog
                open={showDeleteDialog}
                onOpenChange={setShowDeleteDialog}
                skillName={skillToDelete?.name || ""}
                onConfirm={handleDeleteConfirm}
                isLoading={isDeleteLoading}
                error={deleteError}
                onClearError={() => setDeleteError(null)}
            />
        </>
    );
});

export default SkillPickerDialog;
