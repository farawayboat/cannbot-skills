/**
 * TeamCard
 *
 * First-screen affordance for a marketplace Team. Renders icon, display name,
 * a 1–2 line description, counts for agents/skills (when known from detail),
 * a status chip, and a hover-animated "启动 →" affordance. The whole card is
 * the click target — the arrow is visual, not a nested button.
 */

import React from "react";
import { ArrowRight, Sparkles } from "lucide-react";
import type { PluginIndex, TeamDetail } from "../../../shared/types/marketplace";
import "./home.css";

export interface TeamCardProps {
    plugin: PluginIndex;
    detail?: TeamDetail | null;
    onSelect: (teamName: string) => void;
}

const DEFAULT_ICON = "📦";

function resolveIcon(icon?: string): string {
    if (!icon) return DEFAULT_ICON;
    // Short strings are treated as emoji; anything longer is a codicon name and we fall back.
    return icon.length <= 4 ? icon : DEFAULT_ICON;
}

export const TeamCard: React.FC<TeamCardProps> = ({ plugin, detail, onSelect }) => {
    const displayName = plugin.displayName || plugin.name;
    const icon = resolveIcon(plugin.icon);
    const status = plugin.status || "stable";
    const description = plugin.description || "";
    const agentCount = detail?.agents?.length ?? 0;
    const skillCount = detail?.skills?.length ?? 0;
    const featured = plugin.featured === true;

    const handleActivate = () => {
        onSelect(plugin.name);
    };

    const handleKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
        if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            handleActivate();
        }
    };

    const statusLabels: Record<string, string> = {
        stable: "稳定",
        beta: "测试",
        preview: "预览",
        wip: "开发中",
    };

    return (
        <div
            className="team-card"
            role="button"
            tabIndex={0}
            aria-label={`${displayName} · ${description}`}
            onClick={handleActivate}
            onKeyDown={handleKeyDown}
        >
            <div className="team-card__header">
                <div className="team-card__title-row">
                    <span className="team-card__icon" aria-hidden="true">
                        {icon}
                    </span>
                    <span className="team-card__title" title={displayName}>
                        {displayName}
                    </span>
                    {featured && (
                        <Sparkles
                            className="team-card__featured"
                            size={14}
                            aria-label="featured"
                        />
                    )}
                </div>
                <span className="team-card__status" data-status={status}>
                    {statusLabels[status] || status}
                </span>
            </div>

            <p className="team-card__description" title={description}>
                {description || "尚未填写描述"}
            </p>

            <div className="team-card__footer">
                <div className="team-card__meta">
                    <span
                        className="team-card__meta-chip"
                        title={`该 Team 包含 ${agentCount} 个 Agent`}
                    >
                        🤖 {agentCount} Agent
                    </span>
                    <span
                        className="team-card__meta-chip"
                        title={`该 Team 使用 ${skillCount} 个 Skill`}
                    >
                        🛠 {skillCount} Skill
                    </span>
                </div>
                <span className="team-card__cta">
                    启动
                    <ArrowRight size={14} aria-hidden="true" />
                </span>
            </div>
        </div>
    );
};

export default TeamCard;
