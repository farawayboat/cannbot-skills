import { Loader2, RefreshCw } from "lucide-react";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";

export interface SkillItem {
    name: string;
    description: string;
}

interface SkillDropdownProps {
    isOpen: boolean;
    onClose: () => void;
    onSelect: (skill: SkillItem) => void;
    skills: SkillItem[];
    selectedIndex: number;
    onSelectedIndexChange: (index: number) => void;
    isLoading: boolean;
    query: string;
    onRefresh?: () => void;
}

function filterSkills(skills: SkillItem[], query: string): SkillItem[] {
    if (!query) return skills;
    const lowerQuery = query.toLowerCase();
    return skills.filter(s => 
        s.name.toLowerCase().includes(lowerQuery) ||
        s.description.toLowerCase().includes(lowerQuery)
    );
}

function deduplicateSkills(skills: SkillItem[]): SkillItem[] {
    const seen = new Set<string>();
    return skills.filter(skill => {
        const key = skill.name.toLowerCase();
        if (seen.has(key)) {
            return false;
        }
        seen.add(key);
        return true;
    });
}

// Debounce hook for refresh button
function useDebouncedRefresh(onRefresh: (() => void) | undefined, delay: number = 5000) {
    const [isRefreshing, setIsRefreshing] = useState(false);
    const timeoutRef = useRef<NodeJS.Timeout | null>(null);

    const handleRefresh = useCallback(() => {
        if (!onRefresh || isRefreshing) return;
        
        setIsRefreshing(true);
        onRefresh();
        
        // Clear any existing timeout
        if (timeoutRef.current) {
            clearTimeout(timeoutRef.current);
        }
        
        // Set new timeout to re-enable refresh button
        timeoutRef.current = setTimeout(() => {
            setIsRefreshing(false);
        }, delay);
    }, [onRefresh, isRefreshing, delay]);

    useEffect(() => {
        return () => {
            if (timeoutRef.current) {
                clearTimeout(timeoutRef.current);
            }
        };
    }, []);

    return { handleRefresh, isRefreshing };
}

export const SkillDropdown: React.FC<SkillDropdownProps> = ({
    isOpen,
    onClose,
    onSelect,
    skills,
    selectedIndex,
    onSelectedIndexChange,
    isLoading,
    query,
    onRefresh,
}) => {
    const listRef = useRef<HTMLDivElement>(null);
    const { handleRefresh, isRefreshing } = useDebouncedRefresh(onRefresh, 5000);

    const filteredSkills = useMemo(() => {
        const filtered = filterSkills(skills, query);
        return deduplicateSkills(filtered);
    }, [skills, query]);

    const handleKeyDown = useCallback(
        (e: KeyboardEvent) => {
            if (!isOpen) return;
            
            switch (e.key) {
                case "ArrowDown":
                    e.preventDefault();
                    e.stopImmediatePropagation();
                    onSelectedIndexChange(Math.min(selectedIndex + 1, filteredSkills.length - 1));
                    break;
                case "ArrowUp":
                    e.preventDefault();
                    e.stopImmediatePropagation();
                    onSelectedIndexChange(Math.max(selectedIndex - 1, 0));
                    break;
                case "Enter":
                    e.preventDefault();
                    e.stopImmediatePropagation();
                    if (filteredSkills[selectedIndex]) {
                        onSelect(filteredSkills[selectedIndex]);
                    }
                    break;
                case "Escape":
                    e.preventDefault();
                    e.stopImmediatePropagation();
                    onClose();
                    break;
            }
        },
        [isOpen, filteredSkills, selectedIndex, onSelectedIndexChange, onSelect, onClose]
    );

    useEffect(() => {
        if (isOpen) {
            document.addEventListener("keydown", handleKeyDown, true);
            return () => document.removeEventListener("keydown", handleKeyDown, true);
        }
    }, [isOpen, handleKeyDown]);

    useEffect(() => {
        if (listRef.current && filteredSkills.length > 0) {
            const selectedElement = listRef.current.querySelector(`[data-index="${selectedIndex}"]`) as HTMLElement;
            selectedElement?.scrollIntoView({ block: "nearest" });
        }
    }, [selectedIndex, filteredSkills.length]);

    if (!isOpen) return null;

    return (
        <div className="absolute z-50 bottom-full left-0 right-0 mb-2 bg-[#1a1a1a] border border-white/10 rounded-xl shadow-2xl overflow-hidden animate-slide-up backdrop-blur-xl">
            <div className="px-3 py-2 border-b border-white/5 flex items-center justify-between">
                <span className="text-xs text-white/50">选择技能</span>
                <div className="flex items-center gap-2">
                    {onRefresh && !isLoading && (
                        <button
                            onClick={(e) => {
                                e.preventDefault();
                                e.stopPropagation();
                                handleRefresh();
                            }}
                            disabled={isRefreshing}
                            className={`
                                flex items-center gap-1 px-2 py-1 rounded text-xs
                                transition-colors
                                ${isRefreshing
                                    ? "text-white/30 cursor-not-allowed"
                                    : "text-white/60 hover:text-white hover:bg-white/10"
                                }
                            `}
                            title={isRefreshing ? "5秒内只能刷新一次" : "刷新技能列表"}
                        >
                            <RefreshCw className="w-3 h-3" />
                            刷新
                        </button>
                    )}
                    {isLoading && (
                        <span className="flex items-center gap-1.5 text-xs text-orange-400">
                            <Loader2 className="w-3 h-3 animate-spin" />
                            加载中...
                        </span>
                    )}
                </div>
            </div>
            
            <div
                ref={listRef}
                className="max-h-72 overflow-y-auto"
                role="listbox"
            >
                {isLoading && filteredSkills.length === 0 ? (
                    <div className="px-3 py-8 text-sm text-white/40 text-center flex flex-col items-center gap-2">
                        <Loader2 className="w-5 h-5 animate-spin text-orange-400" />
                        <span>正在获取技能列表...</span>
                    </div>
                ) : filteredSkills.length === 0 ? (
                    <div className="px-3 py-8 text-sm text-white/40 text-center">
                        {query ? `未找到匹配 "${query}" 的技能` : "暂无可用技能"}
                    </div>
                ) : (
                    filteredSkills.map((skill, index) => {
                        const isSelected = index === selectedIndex;
                        
                        return (
                            <div
                                key={skill.name}
                                data-index={index}
                                onClick={(e) => {
                                    e.preventDefault();
                                    e.stopPropagation();
                                    onSelect(skill);
                                }}
                                onMouseDown={(e) => {
                                    e.preventDefault();
                                    e.stopPropagation();
                                }}
                                onMouseEnter={() => onSelectedIndexChange(index)}
                                className={`
                                    flex items-start gap-2 px-3 py-2 cursor-pointer
                                    transition-colors border-b border-white/5 last:border-b-0
                                    ${isSelected
                                        ? "bg-orange-500/10 text-orange-400"
                                        : "hover:bg-white/10 text-white/80"
                                    }
                                `}
                            >
                                <div className="flex-1 min-w-0">
                                    <div className="text-sm font-medium">/{skill.name}</div>
                                    <div className="text-xs text-white/50 mt-0.5 line-clamp-2">
                                        {skill.description}
                                    </div>
                                </div>
                            </div>
                        );
                    })
                )}
            </div>
            
            <div className="flex items-center gap-3 px-3 py-2 border-t border-white/5 text-xs text-white/40">
                <span>
                    <kbd className="px-1 py-0.5 rounded bg-white/10">↑</kbd>
                    <kbd className="px-1 py-0.5 rounded bg-white/10 ml-0.5">↓</kbd> 导航
                </span>
                <span>
                    <kbd className="px-1 py-0.5 rounded bg-white/10">Enter</kbd> 选择
                </span>
                <span>
                    <kbd className="px-1 py-0.5 rounded bg-white/10">Esc</kbd> 关闭
                </span>
            </div>
        </div>
    );
};

export default SkillDropdown;
