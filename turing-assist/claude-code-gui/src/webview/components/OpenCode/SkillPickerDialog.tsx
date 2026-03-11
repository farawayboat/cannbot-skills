/**
 * Skill Picker Dialog
 *
 * skills选择器对话框，通过 /skills 命令打开
 * 支持模糊搜索和键盘导航
 *
 * @module components/OpenCode/SkillPickerDialog
 */

import fuzzysort from "fuzzysort";
import { BookOpen, Search } from "lucide-react";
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
    /** skills列表 */
    skills: Skill[];
    /** 是否正在加载 */
    isLoading?: boolean;
    /** 选择skills回调 - 插入 /skillname 到输入框 */
    onSelect: (skillName: string) => void;
}

// ============================================================================
// SkillPickerDialog Component
// ============================================================================

export const SkillPickerDialog = memo(function SkillPickerDialog({
    open,
    onOpenChange,
    directory,
    skills,
    isLoading = false,
    onSelect,
}: SkillPickerDialogProps) {
    const [search, setSearch] = useState("");
    const [activeIndex, setActiveIndex] = useState(0);
    const searchInputRef = useRef<HTMLInputElement>(null);
    const listRef = useRef<HTMLDivElement>(null);

    // 模糊搜索过滤
    const filteredSkills = useMemo<Skill[]>(() => {
        if (!search) return skills;
        const results = fuzzysort.go(search, skills, {
            keys: ["name", "description"],
            threshold: 0.3,
        });
        return results.map((r) => r.obj);
    }, [skills, search]);

    // 重置状态
    useEffect(() => {
        if (open) {
            setSearch("");
            setActiveIndex(0);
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

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="max-w-lg gap-0 p-0" showCloseButton={false}>
                <DialogHeader className="p-4 pb-0">
                    <DialogTitle className="flex items-center gap-2 text-base">
                        <BookOpen className="size-4" />
                        skills
                    </DialogTitle>
                    <DialogDescription>选择要使用的skills</DialogDescription>
                </DialogHeader>

                {/* 搜索输入框 */}
                <div className="relative px-4 pt-3">
                    <Search className="absolute left-7 top-1/2 mt-1 size-4 -translate-y-1/2 text-white/50" />
                    <input
                        ref={searchInputRef}
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        onKeyDown={handleKeyDown}
                        placeholder="搜索skills..."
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
                            <div className="size-4 animate-spin rounded-full border-2 border-orange-400 border-t-transparent" />
                            加载中...
                        </div>
                    )}

                    {!isLoading && filteredSkills.length === 0 && (
                        <div className="py-8 text-center text-sm text-white/50">
                            {search ? "未找到skills" : "暂无可用skills"}
                        </div>
                    )}

                    {!isLoading &&
                        filteredSkills.map((skill, idx) => (
                            <button
                                key={skill.name}
                                type="button"
                                data-active={idx === activeIndex}
                                className={cn(
                                    "flex w-full flex-col gap-0.5 rounded-md px-3 py-2 text-left transition-colors",
                                    idx === activeIndex
                                        ? "bg-orange-500/10 text-orange-400"
                                        : "text-white/80 hover:bg-white/5"
                                )}
                                onClick={() => handleSelect(skill)}
                                onMouseEnter={() => setActiveIndex(idx)}
                            >
                                <span className="text-sm font-medium">
                                    {skill.name}
                                </span>
                                {skill.description && (
                                    <span className="line-clamp-2 text-xs text-white/50">
                                        {skill.description}
                                    </span>
                                )}
                                {skill.location && (
                                    <span className="text-xs text-white/30">
                                        {skill.location}
                                    </span>
                                )}
                            </button>
                        ))}
                </div>
            </DialogContent>
        </Dialog>
    );
});

export default SkillPickerDialog;
