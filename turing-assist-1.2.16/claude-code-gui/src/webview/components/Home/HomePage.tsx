/**
 * HomePage
 *
 * Capability hub surfaced in place of the legacy welcome on first load.
 * Composes ContinueLastCard / CategoryTabs / TeamCardGrid / SkillQuickBar
 * and hands off navigation to the caller (Phase 3/4/5 will wire those up).
 *
 * Uses `container-type: inline-size` so the children responsive rules in
 * home.css (TeamCardGrid columns, SkillQuickBar scroll) track sidebar width.
 */

import React, { useEffect, useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import { useMarketplace } from "../../hooks/useMarketplace";
import { useMarketplaceStore } from "../../stores/marketplaceStore";
import type { PluginIndex, SkillIndex, TeamDetail } from "../../../shared/types/marketplace";
import { CategoryTabs, ALL_CATEGORY_ID } from "./CategoryTabs";
import { TeamCardGrid } from "./TeamCardGrid";
import { SkillQuickBar } from "./SkillQuickBar";
import { ContinueLastCard, type LastSession } from "./ContinueLastCard";
import "./home.css";

export interface HomePageProps {
    onSelectTeam?: (teamName: string) => void;
    onSelectSkill?: (skillName: string) => void;
    onOpenMarket?: () => void;
    onContinueLast?: (session: LastSession) => void;
    title?: string;
    subtitle?: string;
}

function filterByCategory<T extends { category: string }>(items: T[], activeId: string): T[] {
    if (activeId === ALL_CATEGORY_ID) return items;
    return items.filter((item) => item.category === activeId);
}

function sortFeaturedFirst<T extends { featured?: boolean }>(items: T[]): T[] {
    return [...items].sort((a, b) => {
        const av = a.featured === true ? 0 : 1;
        const bv = b.featured === true ? 0 : 1;
        return av - bv;
    });
}

export const HomePage: React.FC<HomePageProps> = ({
    onSelectTeam,
    onSelectSkill,
    onOpenMarket,
    onContinueLast,
    title = "能力中心",
    subtitle = "挑一个 Team 直接启动，或从常用 Skill 开始。",
}) => {
    const { categories, plugins, skills, loading, error, reload } = useMarketplace();
    const teamDetails = useMarketplaceStore((s) => s.teamDetails);
    const loadTeamDetail = useMarketplaceStore((s) => s.loadTeamDetail);
    const [activeCategory, setActiveCategory] = useState<string>(ALL_CATEGORY_ID);

    // Preload featured team details so TeamCard chips show real counts instead
    // of "0 Agent · 0 Skill". `loadTeamDetail` internally dedupes against both
    // in-flight and cached entries, so this is safe to fire on every mount.
    useEffect(() => {
        plugins
            .filter((p) => p.featured === true)
            .forEach((p) => loadTeamDetail(p.name));
    }, [plugins, loadTeamDetail]);

    const filteredPlugins = useMemo<PluginIndex[]>(() => {
        const byCategory = filterByCategory(plugins, activeCategory);
        // Only show featured teams on the home feed; the rest surface via search / detail.
        const featured = byCategory.filter((p) => p.featured !== false);
        return sortFeaturedFirst(featured.length > 0 ? featured : byCategory);
    }, [plugins, activeCategory]);

    const detailMap = useMemo<Record<string, TeamDetail | null | undefined>>(() => {
        const result: Record<string, TeamDetail | null | undefined> = {};
        filteredPlugins.forEach((p) => {
            result[p.name] = teamDetails[p.name];
        });
        return result;
    }, [filteredPlugins, teamDetails]);

    const filteredSkills = useMemo<SkillIndex[]>(() => {
        return filterByCategory(skills, activeCategory);
    }, [skills, activeCategory]);

    const handleSelectTeam = (teamName: string) => {
        if (onSelectTeam) {
            onSelectTeam(teamName);
        } else {
            console.log("[HomePage] select team:", teamName);
        }
    };

    const handleSelectSkill = (skillName: string) => {
        if (onSelectSkill) {
            onSelectSkill(skillName);
        } else {
            console.log("[HomePage] select skill:", skillName);
        }
    };

    // Treat initial load (no index yet) as loading; once index is cached we render
    // live — partial empty lists become empty states inside the child components.
    const showInitialLoading = loading && plugins.length === 0 && !error;

    return (
        <div
            className="home-page"
            style={{ containerType: "inline-size", containerName: "home" }}
            data-testid="home-page"
        >
            <header className="home-hero">
                <div className="home-hero__title">{title}</div>
                <div className="home-hero__subtitle">{subtitle}</div>
            </header>

            {error && (
                <div className="home-state home-state--error" role="alert">
                    <span className="home-state__icon" aria-hidden="true">
                        ⚠️
                    </span>
                    <div className="home-state__title">加载失败</div>
                    <div className="home-state__hint">{error}</div>
                    <div className="home-state__actions">
                        <button
                            type="button"
                            className="home-state__retry"
                            onClick={reload}
                        >
                            <RefreshCw size={12} aria-hidden="true" />
                            重试
                        </button>
                    </div>
                </div>
            )}

            <ContinueLastCard onContinue={onContinueLast} />

            <CategoryTabs
                categories={categories}
                active={activeCategory}
                onChange={setActiveCategory}
            />

            <section
                className="home-section"
                aria-labelledby="home-section-teams"
            >
                <div className="home-section__header">
                    <h2 id="home-section-teams" className="home-section__title">
                        推荐 Team
                    </h2>
                    {!showInitialLoading && filteredPlugins.length > 0 && (
                        <span className="home-section__hint">
                            {filteredPlugins.length} 个可启动
                        </span>
                    )}
                </div>
                <TeamCardGrid
                    plugins={filteredPlugins}
                    details={detailMap}
                    loading={showInitialLoading}
                    onSelect={handleSelectTeam}
                    emptyHint={
                        activeCategory === ALL_CATEGORY_ID
                            ? "marketplace 尚未注册 Team，或索引未加载"
                            : "当前分类下没有 Team，换一个试试"
                    }
                />
            </section>

            <section
                className="home-section"
                aria-labelledby="home-section-skills"
            >
                <div className="home-section__header">
                    <h2 id="home-section-skills" className="home-section__title">
                        常用 Skill
                    </h2>
                    {!showInitialLoading && filteredSkills.length > 0 && (
                        <span className="home-section__hint">
                            点选即可打开表单
                        </span>
                    )}
                </div>
                {filteredSkills.length === 0 && !showInitialLoading ? (
                    <SkillQuickBar
                        skills={[]}
                        onSelect={handleSelectSkill}
                        onMore={onOpenMarket}
                        loading={false}
                    />
                ) : (
                    <SkillQuickBar
                        skills={filteredSkills}
                        onSelect={handleSelectSkill}
                        onMore={onOpenMarket}
                        loading={showInitialLoading}
                    />
                )}
            </section>
        </div>
    );
};

export default HomePage;
