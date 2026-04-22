/**
 * TeamCardGrid
 *
 * Responsive grid of TeamCards. Column count is driven by the `@container home`
 * rules in home.css so the layout reacts to sidebar width, not viewport width.
 * Handles its own loading / empty skeletons to keep HomePage composable.
 */

import React from "react";
import { Inbox } from "lucide-react";
import type { PluginIndex, TeamDetail } from "../../../shared/types/marketplace";
import { TeamCard } from "./TeamCard";
import "./home.css";

export interface TeamCardGridProps {
    plugins: PluginIndex[];
    details?: Record<string, TeamDetail | null | undefined>;
    loading?: boolean;
    onSelect: (teamName: string) => void;
    emptyHint?: string;
}

export const TeamCardGrid: React.FC<TeamCardGridProps> = ({
    plugins,
    details,
    loading,
    onSelect,
    emptyHint,
}) => {
    if (loading) {
        return (
            <div className="team-grid" aria-busy="true" aria-label="加载中">
                {Array.from({ length: 3 }).map((_, i) => (
                    <div key={i} className="home-skeleton-card">
                        <div className="shimmer h-6 w-1/2 rounded-md bg-[var(--surface-2)]" />
                        <div className="shimmer h-4 w-full rounded-md bg-[var(--surface-2)]" />
                        <div className="shimmer h-4 w-2/3 rounded-md bg-[var(--surface-2)]" />
                        <div className="flex justify-between items-center mt-2">
                            <div className="home-skeleton-chip shimmer" />
                            <div className="shimmer h-4 w-16 rounded-md bg-[var(--surface-2)]" />
                        </div>
                    </div>
                ))}
            </div>
        );
    }

    if (plugins.length === 0) {
        return (
            <div className="home-state" role="status">
                <Inbox className="home-state__icon" size={48} aria-hidden="true" />
                <div className="home-state__title">暂无推荐 Team</div>
                <div className="home-state__hint">
                    {emptyHint || "换个分类试试，或检查 marketplace 配置是否已加载"}
                </div>
            </div>
        );
    }

    return (
        <div className="team-grid">
            {plugins.map((plugin) => (
                <TeamCard
                    key={plugin.name}
                    plugin={plugin}
                    detail={details?.[plugin.name]}
                    onSelect={onSelect}
                />
            ))}
        </div>
    );
};

export default TeamCardGrid;
