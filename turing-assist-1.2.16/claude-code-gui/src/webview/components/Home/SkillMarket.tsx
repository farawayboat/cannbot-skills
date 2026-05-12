/**
 * SkillMarket
 *
 * Browsable Skill catalog. Source is the marketplace index (categories + skills);
 * no network round-trips other than the existing lazy loads used for FORM.json
 * when a Skill is picked.
 *
 * Filters:
 *   - text search: matches name / title / description (case-insensitive)
 *   - category: optional pre-applied filter (sidebar can drive it)
 *
 * Empty state is handled inline so callers don't need to branch.
 */

import React, { useCallback, useMemo, useState } from "react";
import { ArrowLeft, ChevronDown, ChevronRight, RefreshCw, Search } from "lucide-react";
import { useMarketplace } from "../../hooks/useMarketplace";
import type {
    CategoryDef,
    SkillIndex,
} from "../../../shared/types/marketplace";
import "./skill-market.css";

export interface SkillMarketProps {
    onSelect: (skillName: string) => void;
    onBack?: () => void;
    /** Optional pre-applied category (e.g. surfaced from the home tab). */
    initialCategory?: string;
}

const UNCATEGORIZED = "__uncategorized__";
const EXPAND_LIMIT = 3;

/** Sort: featured first, then alphabetically by title */
function sortSkills(items: SkillIndex[]): SkillIndex[] {
    return [...items].sort((a, b) => {
        const aFeatured = a.featured ? 0 : 1;
        const bFeatured = b.featured ? 0 : 1;
        if (aFeatured !== bFeatured) return aFeatured - bFeatured;
        return (a.title || a.name).localeCompare(b.title || b.name);
    });
}

function groupByCategory(
    skills: SkillIndex[],
    categories: CategoryDef[],
): Array<{ id: string; label: string; icon?: string; items: SkillIndex[] }> {
    const categoryOrder = new Map<string, CategoryDef>();
    categories
        .slice()
        .sort((a, b) => (a.order ?? 0) - (b.order ?? 0))
        .forEach((c) => categoryOrder.set(c.id, c));

    const buckets = new Map<string, SkillIndex[]>();
    for (const skill of skills) {
        const key = skill.category || UNCATEGORIZED;
        const bucket = buckets.get(key) ?? [];
        bucket.push(skill);
        buckets.set(key, bucket);
    }

    const ordered: Array<{ id: string; label: string; icon?: string; items: SkillIndex[] }> = [];
    for (const cat of categoryOrder.values()) {
        const items = buckets.get(cat.id);
        if (!items || items.length === 0) continue;
        ordered.push({ id: cat.id, label: cat.name, icon: cat.icon, items: sortSkills(items) });
        buckets.delete(cat.id);
    }
    for (const [id, items] of buckets.entries()) {
        ordered.push({
            id,
            label: id === UNCATEGORIZED ? "其他" : id,
            items: sortSkills(items),
        });
    }
    return ordered;
}

function matchesQuery(skill: SkillIndex, q: string): boolean {
    if (!q) return true;
    const needle = q.trim().toLowerCase();
    if (!needle) return true;
    const haystack = [
        skill.name,
        skill.title,
        skill.description,
        skill.category,
    ]
        .filter((s): s is string => typeof s === "string" && s.length > 0)
        .join(" ")
        .toLowerCase();
    return haystack.includes(needle);
}

export const SkillMarket: React.FC<SkillMarketProps> = ({
    onSelect,
    onBack,
    initialCategory,
}) => {
    const { categories, skills, loading, error, reload } = useMarketplace();
    const [query, setQuery] = useState("");
    const [activeCategory, setActiveCategory] = useState<string | null>(
        initialCategory ?? null,
    );
    // Track which categories are fully expanded
    const [expandedCategories, setExpandedCategories] = useState<Set<string>>(
        new Set(),
    );

    const toggleExpand = useCallback((catId: string) => {
        setExpandedCategories((prev) => {
            const next = new Set(prev);
            if (next.has(catId)) {
                next.delete(catId);
            } else {
                next.add(catId);
            }
            return next;
        });
    }, []);

    const filteredSkills = useMemo(() => {
        let working = skills;
        if (activeCategory) {
            working = working.filter((s) => s.category === activeCategory);
        }
        if (query.trim()) {
            working = working.filter((s) => matchesQuery(s, query));
        }
        return working;
    }, [skills, activeCategory, query]);

    const groups = useMemo(
        () => groupByCategory(filteredSkills, categories),
        [filteredSkills, categories],
    );

    const totalCount = filteredSkills.length;
    const isEmpty = !loading && !error && totalCount === 0;

    return (
        <div className="skill-market" data-testid="skill-market">
            <header className="skill-market__header">
                {onBack && (
                    <button
                        type="button"
                        className="skill-market__back"
                        onClick={onBack}
                        title="返回首页"
                    >
                        <ArrowLeft size={14} aria-hidden="true" />
                        <span>返回首页</span>
                    </button>
                )}
                <div className="skill-market__title-group">
                    <h1 className="skill-market__title">Skill 市场</h1>
                    <p className="skill-market__subtitle">
                        {skills.length > 0
                            ? `共 ${skills.length} 个 Skill · 当前显示 ${totalCount}`
                            : "加载 Skill 索引…"}
                    </p>
                </div>
            </header>

            <div className="skill-market__toolbar">
                <div className="skill-market__search">
                    <Search
                        size={14}
                        className="skill-market__search-icon"
                        aria-hidden="true"
                    />
                    <input
                        type="text"
                        className="skill-market__search-input"
                        placeholder="搜索 Skill..."
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                        aria-label="搜索 Skill"
                    />
                </div>
                <div className="skill-market__filters" role="group" aria-label="分类筛选">
                    <button
                        type="button"
                        className="skill-market__filter"
                        data-active={activeCategory === null ? "true" : "false"}
                        onClick={() => setActiveCategory(null)}
                    >
                        全部
                    </button>
                    {categories.map((c) => (
                        <button
                            key={c.id}
                            type="button"
                            className="skill-market__filter"
                            data-active={activeCategory === c.id ? "true" : "false"}
                            onClick={() =>
                                setActiveCategory(
                                    activeCategory === c.id ? null : c.id,
                                )
                            }
                            title={c.description}
                        >
                            {c.icon && <span aria-hidden="true">{c.icon}</span>}
                            {c.name}
                        </button>
                    ))}
                </div>
            </div>

            {error && (
                <div className="skill-market__state skill-market__state--error" role="alert">
                    <span className="skill-market__state-icon" aria-hidden="true">
                        ⚠️
                    </span>
                    <div className="skill-market__state-title">加载失败</div>
                    <div className="skill-market__state-hint">{error}</div>
                    <button
                        type="button"
                        className="skill-market__retry"
                        onClick={reload}
                    >
                        <RefreshCw size={12} aria-hidden="true" />
                        重试
                    </button>
                </div>
            )}

            {loading && skills.length === 0 && !error && (
                <div className="skill-market__groups" aria-busy="true">
                    {Array.from({ length: 2 }).map((_, gi) => (
                        <div key={gi} className="skill-market__group">
                            <div className="skill-market__group-title skill-market__skeleton-title shimmer" />
                            <div className="skill-market__grid">
                                {Array.from({ length: 4 }).map((__, ci) => (
                                    <div
                                        key={ci}
                                        className="skill-market__card skill-market__skeleton-card shimmer"
                                    />
                                ))}
                            </div>
                        </div>
                    ))}
                </div>
            )}

            {isEmpty && (
                <div className="skill-market__state">
                    <span className="skill-market__state-icon" aria-hidden="true">
                        🔍
                    </span>
                    <div className="skill-market__state-title">
                        {query
                            ? "未找到相关 Skill"
                            : "暂无 Skill 可用"}
                    </div>
                    <div className="skill-market__state-hint">
                        {query
                            ? "换个关键词试试，或清空搜索查看全部。"
                            : "marketplace.json 尚未注册任何 Skill。"}
                    </div>
                </div>
            )}

            {!loading && !error && groups.length > 0 && (
                <div className="skill-market__groups">
                    {groups.map((group) => {
                        const isExpanded = expandedCategories.has(group.id);
                        const totalInGroup = group.items.length;
                        const showExpand = totalInGroup > EXPAND_LIMIT;
                        const visibleItems = isExpanded
                            ? group.items
                            : group.items.slice(0, EXPAND_LIMIT);

                        return (
                            <section
                                key={group.id}
                                className="skill-market__group"
                                aria-labelledby={`skill-market-group-${group.id}`}
                            >
                                <div
                                    id={`skill-market-group-${group.id}`}
                                    className="skill-market__group-title"
                                >
                                    {group.icon && (
                                        <span className="skill-market__group-icon" aria-hidden="true">
                                            {group.icon}
                                        </span>
                                    )}
                                    <span>{group.label}</span>
                                    <span className="skill-market__group-count">
                                        {totalInGroup}
                                    </span>
                                </div>
                                <div className="skill-market__grid">
                                    {visibleItems.map((skill) => (
                                        <SkillCard
                                            key={skill.name}
                                            skill={skill}
                                            onSelect={onSelect}
                                        />
                                    ))}
                                    {showExpand && (
                                        <button
                                            type="button"
                                            className="skill-market__expand-btn"
                                            onClick={() => toggleExpand(group.id)}
                                        >
                                            {isExpanded ? (
                                                <>
                                                    <ChevronDown size={14} aria-hidden="true" />
                                                    收起
                                                </>
                                            ) : (
                                                <>
                                                    <ChevronRight size={14} aria-hidden="true" />
                                                    更多 ({totalInGroup - EXPAND_LIMIT})
                                                </>
                                            )}
                                        </button>
                                    )}
                                </div>
                            </section>
                        );
                    })}
                </div>
            )}
        </div>
    );
};

interface SkillCardProps {
    skill: SkillIndex;
    onSelect: (skillName: string) => void;
}

const SkillCard: React.FC<SkillCardProps> = ({ skill, onSelect }) => {
    const label = skill.title || skill.name;
    const icon = skill.icon && skill.icon.length <= 4 ? skill.icon : "🧩";
    return (
        <button
            type="button"
            className="skill-market__card"
            onClick={() => onSelect(skill.name)}
            title={skill.description || label}
        >
            <div className="skill-market__card-icon" aria-hidden="true">
                {icon}
            </div>
            <div className="skill-market__card-body">
                <div className="skill-market__card-title">{label}</div>
                {skill.description && (
                    <div className="skill-market__card-description">
                        {skill.description}
                    </div>
                )}
            </div>
            {skill.form && (
                <span className="skill-market__card-badge" aria-label="有引导表单">
                    引导
                </span>
            )}
        </button>
    );
};

export default SkillMarket;
