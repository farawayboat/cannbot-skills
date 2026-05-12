/**
 * Team Picker Dialog
 *
 * Team 选择器对话框，通过 /team 命令打开
 * 支持模糊搜索、键盘导航、当前 team 标记和退出 team 模式
 *
 * @module components/OpenCode/TeamPickerDialog
 */

import fuzzysort from "fuzzysort";
import {
    Check,
    Loader2,
    LogOut,
    Search,
    Users,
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
import type { TeamInfo } from "../../../shared/types/session";
import { cn } from "../../../shared/utils/cn";

// ============================================================================
// Types
// ============================================================================

interface TeamPickerDialogProps {
    /** 是否打开 */
    open: boolean;
    /** 打开/关闭状态变化回调 */
    onOpenChange: (open: boolean) => void;
    /** 选择 team 回调 */
    onSelect: (teamName: string) => void;
    /** 退出 team 模式回调 */
    onExit: () => void;
    /** 当前 team 名称（可选，用于标记当前 team） */
    currentTeamName?: string;
    /** 是否处于 team 模式 */
    isTeamMode?: boolean;
}

// ============================================================================
// TeamPickerDialog Component
// ============================================================================

export const TeamPickerDialog = memo(function TeamPickerDialog({
    open,
    onOpenChange,
    onSelect,
    onExit,
    currentTeamName,
    isTeamMode,
}: TeamPickerDialogProps) {
    const [search, setSearch] = useState("");
    const [activeIndex, setActiveIndex] = useState(0);
    const [teams, setTeams] = useState<TeamInfo[]>([]);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    const searchInputRef = useRef<HTMLInputElement>(null);
    const listRef = useRef<HTMLDivElement>(null);
    const panelRef = useRef<HTMLDivElement>(null);

    // 模糊搜索过滤
    const filteredTeams = useMemo<TeamInfo[]>(() => {
        if (!search) return teams;
        const results = fuzzysort.go(search, teams, {
            keys: ["name", "displayName", "description"],
            threshold: 0.3,
        });
        return results.map((r) => r.obj);
    }, [teams, search]);

    // 打开时加载 team 列表 + 重置状态
    useEffect(() => {
        if (!open) return;

        setSearch("");
        setActiveIndex(0);
        setError(null);

        // 请求 team 列表
        setIsLoading(true);
        (window as any).vscode?.postMessage({
            type: "getAvailableTeams",
        });

        requestAnimationFrame(() => {
            searchInputRef.current?.focus();
        });
    }, [open]);

    // 监听 team 列表响应
    useEffect(() => {
        const handler = (event: MessageEvent) => {
            const msg = event.data;
            if (msg?.type === "availableTeams") {
                setIsLoading(false);
                setTeams(msg.teams || []);
            }
        };
        window.addEventListener("message", handler);
        return () => window.removeEventListener("message", handler);
    }, []);

    // 重置活动索引
    useEffect(() => {
        setActiveIndex(0);
    }, [filteredTeams.length, search]);

    // 自动滚动到活动项
    useEffect(() => {
        const list = listRef.current;
        if (!list) return;
        const active = list.querySelector("[data-active=true]");
        if (active) {
            active.scrollIntoView({ block: "nearest" });
        }
    }, [activeIndex]);

    // 点击外部关闭
    useEffect(() => {
        if (!open) return;

        const handleClickOutside = (event: MouseEvent) => {
            if (panelRef.current && !panelRef.current.contains(event.target as Node)) {
                onOpenChange(false);
            }
        };

        const timeoutId = setTimeout(() => {
            document.addEventListener("mousedown", handleClickOutside);
        }, 0);

        return () => {
            clearTimeout(timeoutId);
            document.removeEventListener("mousedown", handleClickOutside);
        };
    }, [open, onOpenChange]);

    // ESC 键关闭
    useEffect(() => {
        if (!open) return;

        const handleKeyDown = (event: KeyboardEvent) => {
            if (event.key === "Escape") {
                onOpenChange(false);
            }
        };

        document.addEventListener("keydown", handleKeyDown);
        return () => document.removeEventListener("keydown", handleKeyDown);
    }, [open, onOpenChange]);

    // 处理选择
    const handleSelect = useCallback(
        (team: TeamInfo) => {
            onSelect(team.name);
        },
        [onSelect]
    );

    // 处理退出
    const handleExit = useCallback(() => {
        onExit();
    }, [onExit]);

    // 键盘事件
    const handleKeyDown = useCallback(
        (e: React.KeyboardEvent) => {
            // 退出选项也算一项（在 team 模式时）
            const totalItems = filteredTeams.length + (isTeamMode ? 1 : 0);

            if (totalItems === 0) return;

            switch (e.key) {
                case "ArrowDown": {
                    e.preventDefault();
                    setActiveIndex((i) => (i + 1) % totalItems);
                    break;
                }
                case "ArrowUp": {
                    e.preventDefault();
                    setActiveIndex((i) => (i - 1 + totalItems) % totalItems);
                    break;
                }
                case "Enter": {
                    e.preventDefault();
                    if (isTeamMode && activeIndex === filteredTeams.length) {
                        handleExit();
                    } else {
                        const selected = filteredTeams[activeIndex];
                        if (selected) handleSelect(selected);
                    }
                    break;
                }
            }
        },
        [filteredTeams, activeIndex, handleSelect, handleExit, isTeamMode]
    );

    if (!open) return null;

    return (
        <div
            ref={panelRef}
            role="dialog"
            aria-modal="false"
            className="fixed inset-0 z-[100] flex items-center justify-center pointer-events-none"
        >
            <div
                className={cn(
                    "pointer-events-auto",
                    "w-full max-w-md max-h-[70vh]",
                    "rounded-xl border border-white/10 bg-[#1a1a1a] shadow-2xl backdrop-blur-xl",
                    "flex flex-col overflow-hidden"
                )}
            >
                {/* 头部 */}
                <div className="flex items-center justify-between px-4 py-3 border-b border-white/5">
                    <div className="flex items-center gap-2">
                        <Users className="size-4 text-orange-400" />
                        <span className="text-sm font-medium text-white/90">Teams</span>
                        <span className="text-xs text-white/40">选择 Team</span>
                    </div>
                    <button
                        type="button"
                        onClick={() => onOpenChange(false)}
                        className="p-1.5 rounded-md text-white/50 hover:text-white/80 hover:bg-white/10 transition-colors"
                        title="关闭"
                    >
                        <X className="size-4" />
                    </button>
                </div>

                {/* 搜索输入框 */}
                <div className="relative px-4 pt-3">
                    <Search className="absolute left-7 top-1/2 mt-1 size-4 -translate-y-1/2 text-white/50" />
                    <input
                        ref={searchInputRef}
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        onKeyDown={handleKeyDown}
                        placeholder="搜索 Team..."
                        className={cn(
                            "w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2 pl-9 text-sm",
                            "text-white placeholder-white/30",
                            "focus:border-orange-500/50 focus:outline-none focus:ring-1 focus:ring-orange-500/20"
                        )}
                    />
                </div>

                {/* Team 列表 */}
                <div
                    ref={listRef}
                    className="flex-1 min-h-0 max-h-64 overflow-y-auto px-2 py-2"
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

                    {!isLoading && !error && filteredTeams.length === 0 && (
                        <div className="py-8 text-center text-sm text-white/50">
                            {search ? "未找到 Team" : "暂无可用 Team"}
                        </div>
                    )}

                    {!isLoading &&
                        !error &&
                        filteredTeams.map((team, idx) => {
                            const isCurrent = team.name === currentTeamName;
                            const isActive = idx === activeIndex;
                            return (
                                <div
                                    key={team.name}
                                    data-active={isActive}
                                    className={cn(
                                        "flex w-full items-start gap-3 rounded-md px-3 py-2.5 text-left transition-colors cursor-pointer",
                                        isActive
                                            ? "bg-orange-500/10 text-orange-400"
                                            : "text-white/80 hover:bg-white/5"
                                    )}
                                    onClick={() => handleSelect(team)}
                                    onMouseEnter={() => setActiveIndex(idx)}
                                >
                                    <div className="flex-1 min-w-0">
                                        <div className="flex items-center gap-2">
                                            <Users className="size-3.5 shrink-0" />
                                            <span className="text-sm font-medium truncate">
                                                {team.displayName}
                                            </span>
                                        </div>
                                        {team.description && (
                                            <p className="mt-0.5 text-xs text-white/50 line-clamp-2">
                                                {team.description}
                                            </p>
                                        )}
                                        <p className="mt-0.5 text-xs text-white/30 font-mono">
                                            {team.name}
                                        </p>
                                    </div>
                                    {isCurrent && (
                                        <Check className="size-4 text-green-400 shrink-0 mt-1" />
                                    )}
                                </div>
                            );
                        })}

                    {/* 退出 Team 模式选项 */}
                    {isTeamMode && !isLoading && (
                        <div className="mt-1 border-t border-white/5 pt-1">
                            <div
                                data-active={activeIndex === filteredTeams.length}
                                className={cn(
                                    "flex w-full items-center gap-2 rounded-md px-3 py-2 text-left transition-colors cursor-pointer",
                                    activeIndex === filteredTeams.length
                                        ? "bg-red-500/10 text-red-400"
                                        : "text-white/50 hover:bg-white/5 hover:text-red-400"
                                )}
                                onClick={handleExit}
                                onMouseEnter={() => setActiveIndex(filteredTeams.length)}
                            >
                                <LogOut className="size-3.5" />
                                <span className="text-sm">退出 Team 模式</span>
                            </div>
                        </div>
                    )}
                </div>

                {/* 底部统计 */}
                <div className="flex items-center justify-between border-t border-white/10 px-4 py-2">
                    <span className="text-xs text-white/40">
                        {teams.length} 个 Team
                    </span>
                </div>
            </div>
        </div>
    );
});

export default TeamPickerDialog;
