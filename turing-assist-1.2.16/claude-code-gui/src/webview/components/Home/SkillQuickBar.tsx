/**
 * SkillQuickBar
 *
 * Horizontal pill strip of featured skills with an overflow "更多 Skill →" entry.
 * Keeps at most MAX_SKILLS visible; the rest go to the Skill market (Phase 5).
 */

import React from "react";
import { ArrowRight } from "lucide-react";
import type { SkillIndex } from "../../../shared/types/marketplace";
import "./home.css";

const MAX_SKILLS = 8;

export interface SkillQuickBarProps {
    skills: SkillIndex[];
    onSelect: (skillName: string) => void;
    onMore?: () => void;
    loading?: boolean;
}

function shortTitle(skill: SkillIndex): string {
    return skill.title || skill.name;
}

export const SkillQuickBar: React.FC<SkillQuickBarProps> = ({
    skills,
    onSelect,
    onMore,
    loading,
}) => {
    if (loading) {
        return (
            <div className="skill-quickbar" aria-busy="true">
                {Array.from({ length: 5 }).map((_, i) => (
                    <div key={i} className="home-skeleton-chip shimmer" />
                ))}
            </div>
        );
    }

    const featured = skills.filter((s) => s.featured !== false).slice(0, MAX_SKILLS);

    if (featured.length === 0 && !onMore) {
        return null;
    }

    return (
        <div className="skill-quickbar" role="toolbar" aria-label="常用 Skill">
            {featured.map((skill) => {
                const label = shortTitle(skill);
                const tooltip = skill.description || label;
                return (
                    <button
                        key={skill.name}
                        type="button"
                        className="skill-button"
                        title={tooltip}
                        onClick={() => onSelect(skill.name)}
                    >
                        {skill.icon && skill.icon.length <= 4 && (
                            <span className="skill-button__icon" aria-hidden="true">
                                {skill.icon}
                            </span>
                        )}
                        <span className="skill-button__label">{label}</span>
                    </button>
                );
            })}
            {onMore && (
                <button
                    type="button"
                    className="skill-button skill-quickbar__more"
                    title="浏览全部 Skill"
                    onClick={onMore}
                >
                    <span className="skill-button__label">更多 Skill</span>
                    <ArrowRight size={12} aria-hidden="true" />
                </button>
            )}
        </div>
    );
};

export default SkillQuickBar;
