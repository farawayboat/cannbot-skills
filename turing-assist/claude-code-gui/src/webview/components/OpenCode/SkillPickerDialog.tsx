/**
 * Skill Picker Dialog
 *
 * skills选择器对话框，通过 /skills 命令打开
 * 支持模糊搜索、键盘导航、手动加载和刷新
 *
 * @module components/OpenCode/SkillPickerDialog
 */

import fuzzysort from "fuzzysort";
import { BookOpen, FileArchive, FolderOpen, FolderPlus, Loader2, RefreshCw, Search } from "lucide-react";
import React, {
    memo,
    useCallback,
    useEffect,
    useMemo,
    useRef,
    useState,
} from "react";
import type { Skill } from "../../../shared/types/slash-commands";
import { cn } from "../../../shared/utils/cn";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogHeader,
    DialogTitle,
} from "../../ui/dialog";
import { useOpenCodeSkills } from "../../hooks/useOpenCodeSkills";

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
}

interface LoadPathDialogProps {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    onLoad: (path: string) => void;
    isLoading: boolean;
    error: string | null;
}

// ============================================================================
// Load Path Dialog Component
// ============================================================================

const LoadPathDialog = memo(function LoadPathDialog({
    open,
    onOpenChange,
    onLoad,
    isLoading,
    error,
}: LoadPathDialogProps) {
    const [path, setPath] = useState("");
    const [isBrowsingFolder, setIsBrowsingFolder] = useState(false);
    const [isBrowsingZip, setIsBrowsingZip] = useState(false);
    const inputRef = useRef<HTMLInputElement>(null);

    // 打开时聚焦输入框
    useEffect(() => {
        if (open) {
            setPath("");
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
                onLoad(path.trim());
            }
        },
        [path, onLoad]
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
            <DialogContent className="max-w-md gap-0 p-0" showCloseButton={false}>
                <DialogHeader className="p-4 pb-0">
                    <DialogTitle className="flex items-center gap-2 text-base">
                        <FolderPlus className="size-4" />
                        从路径加载 Skill
                    </DialogTitle>
                    <DialogDescription>输入路径或选择文件夹/Zip包</DialogDescription>
                </DialogHeader>

                <form onSubmit={handleSubmit} className="p-4">
                    <div className="flex gap-2">
                        <input
                            ref={inputRef}
                            value={path}
                            onChange={(e) => setPath(e.target.value)}
                            placeholder="例如: ~/.claude/skills/my-skill"
                            className={cn(
                                "flex-1 rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm",
                                "text-white placeholder-white/30",
                                "focus:border-orange-500/50 focus:outline-none focus:ring-1 focus:ring-orange-500/20"
                            )}
                        />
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
                    </div>

                    {error && (
                        <p className="mt-2 text-xs text-red-400">{error}</p>
                    )}

                    <div className="mt-4 flex justify-end gap-2">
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
                            加载
                        </button>
                    </div>
                </form>
            </DialogContent>
        </Dialog>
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
}: SkillPickerDialogProps) {
    const [search, setSearch] = useState("");
    const [activeIndex, setActiveIndex] = useState(0);
    const [showLoadDialog, setShowLoadDialog] = useState(false);
    const [loadError, setLoadError] = useState<string | null>(null);
    const [isLoadLoading, setIsLoadLoading] = useState(false);
    const [highlightedSkill, setHighlightedSkill] = useState<string | null>(null);

    const searchInputRef = useRef<HTMLInputElement>(null);
    const listRef = useRef<HTMLDivElement>(null);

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

    // 模糊搜索过滤
    const filteredSkills = useMemo<Skill[]>(() => {
        if (!search) return skills;
        const results = fuzzysort.go(search, skills, {
            keys: ["name", "description"],
            threshold: 0.3,
        });
        return results.map((r) => r.obj);
    }, [skills, search]);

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
        refetch();
    }, [refetch]);

    // 处理从路径加载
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
        };

        window.addEventListener("message", handler);
        return () => window.removeEventListener("message", handler);
    }, [refetch]);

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
                                {search ? "未找到 skills" : "暂无可用 skills"}
                            </div>
                        )}

                        {!isLoading &&
                            !error &&
                            filteredSkills.map((skill, idx) => {
                                const isHighlighted = skill.name === highlightedSkill;
                                return (
                                    <button
                                        key={skill.name}
                                        type="button"
                                        data-active={idx === activeIndex}
                                        data-skill-name={skill.name}
                                        className={cn(
                                            "flex w-full flex-col gap-0.5 rounded-md px-3 py-2 text-left transition-colors",
                                            isHighlighted
                                                ? "bg-green-500/20 text-green-400 ring-1 ring-green-500/50"
                                                : idx === activeIndex
                                                    ? "bg-orange-500/10 text-orange-400"
                                                    : "text-white/80 hover:bg-white/5"
                                        )}
                                        onClick={() => handleSelect(skill)}
                                        onMouseEnter={() => setActiveIndex(idx)}
                                    >
                                        <span className="flex items-center gap-1.5 text-sm font-medium">
                                            {skill.name}
                                            {isHighlighted && (
                                                <span className="rounded bg-green-500/30 px-1.5 py-0.5 text-[10px] text-green-300">
                                                    新加载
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
                                                {formatLocation(skill.location)}
                                            </span>
                                        )}
                                    </button>
                                );
                            })}
                    </div>

                    {/* 底部操作按钮 */}
                    <div className="flex items-center justify-end gap-2 border-t border-white/10 px-4 py-2">
                        <button
                            type="button"
                            onClick={() => setShowLoadDialog(true)}
                            className={cn(
                                "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs transition-colors",
                                "text-white/60 hover:bg-white/5 hover:text-white"
                            )}
                        >
                            <FolderPlus className="size-3" />
                            从路径加载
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
                </DialogContent>
            </Dialog>

            {/* 从路径加载对话框 */}
            <LoadPathDialog
                open={showLoadDialog}
                onOpenChange={setShowLoadDialog}
                onLoad={handleLoadFromPath}
                isLoading={isLoadLoading}
                error={loadError}
            />
        </>
    );
});

export default SkillPickerDialog;
