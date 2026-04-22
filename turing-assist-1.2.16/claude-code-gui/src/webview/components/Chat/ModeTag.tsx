/**
 * ModeTag
 *
 * Read-only capsule badge rendered above the input. Reflects the currently
 * executing mode (Ask / Agent / Team). In Team mode it also surfaces the
 * team name and step progress. An optional "停止" button is shown when
 * `onStop` is provided and an active execution exists.
 *
 * Data source: activeExecutionStore (fed by extension messages). Falls back
 * to defaults when the backend hasn't emitted yet.
 */

import React, { useEffect } from "react";
import { Square } from "lucide-react";
import {
    ensureActiveExecutionListener,
    useActiveExecutionStore,
    type ActiveTeamInfo,
    type ExecutionMode,
} from "../../stores/activeExecutionStore";
import "./ModeTag.css";

export interface ModeTagProps {
    /** Override the store mode (useful when MessageInput already has its own source of truth). */
    modeOverride?: ExecutionMode;
    /** Override the team info. */
    teamOverride?: ActiveTeamInfo | null;
    /** Called when the "停止当前任务" button is clicked. Button hidden if undefined. */
    onStop?: () => void;
    /** Called when the tag itself is clicked (e.g., to jump back to the chat view). */
    onClick?: () => void;
    /** Disable interactive elements. */
    disabled?: boolean;
    className?: string;
}

const MODE_CONFIG: Record<ExecutionMode, { emoji: string; label: string }> = {
    ask: { emoji: "📝", label: "Ask 模式" },
    agent: { emoji: "🤖", label: "Agent 模式" },
    team: { emoji: "👥", label: "Team 模式" },
};

export const ModeTag: React.FC<ModeTagProps> = ({
    modeOverride,
    teamOverride,
    onStop,
    onClick,
    disabled,
    className,
}) => {
    const storeMode = useActiveExecutionStore((s) => s.mode);
    const storeTeam = useActiveExecutionStore((s) => s.team);

    useEffect(() => {
        ensureActiveExecutionListener();
    }, []);

    const mode = modeOverride ?? storeMode;
    const team = teamOverride !== undefined ? teamOverride : storeTeam;

    const effectiveMode: ExecutionMode = team ? "team" : mode;
    const config = MODE_CONFIG[effectiveMode];

    const hasActiveExecution = effectiveMode === "team" && team !== null;

    let stepText: string | null = null;
    if (team) {
        if (typeof team.step === "number" && typeof team.totalSteps === "number") {
            stepText = `步骤 ${team.step}/${team.totalSteps}`;
        } else if (typeof team.step === "number") {
            stepText = `步骤 ${team.step}`;
        } else if (team.stepLabel) {
            stepText = team.stepLabel;
        }
    }

    const teamName = team ? team.displayName || team.teamName : null;

    return (
        <div
            className={`mode-tag mode-tag--${effectiveMode} ${className ?? ""}${onClick ? " mode-tag--clickable" : ""}`}
            role="status"
            aria-live="polite"
            onClick={onClick}
            title={onClick ? "点击查看当前会话" : undefined}
            style={onClick ? { cursor: "pointer" } : undefined}
        >
            <span className="mode-tag__emoji" aria-hidden="true">
                {config.emoji}
            </span>
            <span className="mode-tag__label">{config.label}</span>
            {teamName && (
                <>
                    <span className="mode-tag__separator">·</span>
                    <span className="mode-tag__team" title={team?.teamName}>
                        {teamName}
                    </span>
                </>
            )}
            {stepText && (
                <>
                    <span className="mode-tag__separator">·</span>
                    <span className="mode-tag__step">{stepText}</span>
                </>
            )}
            {hasActiveExecution && onStop && (
                <button
                    type="button"
                    className="mode-tag__stop"
                    title="停止当前任务"
                    aria-label="停止当前任务"
                    disabled={disabled}
                    onClick={onStop}
                >
                    <Square size={10} aria-hidden="true" fill="currentColor" />
                    <span>停止</span>
                </button>
            )}
        </div>
    );
};

export default ModeTag;
