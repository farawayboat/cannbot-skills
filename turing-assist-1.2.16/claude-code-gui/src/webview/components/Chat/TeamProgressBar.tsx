/**
 * TeamProgressBar
 *
 * Sticky header rendered above the chat transcript while a Team is running.
 * Mirrors `activeExecutionStore.team`; absent team → component returns null
 * so callers don't need to guard mount order.
 *
 * Data flow:
 *   extension → activeModeChanged / teamStarted / teamProgress / teamEnded
 *     → activeExecutionStore → this component.
 *
 * Actions:
 *   - "查看详情" → navigates the home shell to TeamDetail (caller decides).
 *   - "停止"     → postMessage `{ type: 'stopActiveTask' }`. The extension
 *                 is responsible for tearing down the Team and echoing
 *                 `teamEnded`, which naturally unmounts this component.
 */

import React, { useEffect } from "react";
import { ExternalLink, Square } from "lucide-react";
import {
    ensureActiveExecutionListener,
    useActiveExecutionStore,
} from "../../stores/activeExecutionStore";
import { postMessageToExtension } from "../../hooks/useVSCode";
import "./team-progress.css";

export interface TeamProgressBarProps {
    /** Invoked when user clicks "查看详情". Typically switches the sidebar back to HomeShell detail view. */
    onViewDetail?: (teamName: string) => void;
    /** Optional custom stop handler. Default posts `stopActiveTask`. */
    onStop?: (teamName: string) => void;
    className?: string;
}

function clampPercent(step: number | undefined, total: number | undefined): number {
    if (!step || !total || total <= 0) return 0;
    const pct = Math.round((step / total) * 100);
    return Math.max(0, Math.min(100, pct));
}

export const TeamProgressBar: React.FC<TeamProgressBarProps> = ({
    onViewDetail,
    onStop,
    className,
}) => {
    const team = useActiveExecutionStore((s) => s.team);

    useEffect(() => {
        ensureActiveExecutionListener();
    }, []);

    if (!team) return null;

    const name = team.displayName || team.teamName;
    const step = typeof team.step === "number" ? team.step : undefined;
    const total = typeof team.totalSteps === "number" ? team.totalSteps : undefined;
    const pct = clampPercent(step, total);
    const hasProgress = typeof step === "number";

    const handleStop = () => {
        if (onStop) {
            onStop(team.teamName);
        } else {
            postMessageToExtension({ type: "stopActiveTask" });
        }
    };

    return (
        <div
            className={`team-progress ${className ?? ""}`}
            role="status"
            aria-live="polite"
            aria-label={`${name} 正在运行`}
        >
            <div className="team-progress__row">
                <span className="team-progress__name" title={team.teamName}>
                    {name}
                </span>
                {hasProgress && (
                    <>
                        <span className="team-progress__sep">·</span>
                        <span className="team-progress__step">
                            步骤 {step}
                            {total !== undefined && <>/{total}</>}
                        </span>
                    </>
                )}
                {team.stepLabel && (
                    <>
                        <span className="team-progress__sep">·</span>
                        <span className="team-progress__step-label">{team.stepLabel}</span>
                    </>
                )}

                <div className="team-progress__actions">
                    {onViewDetail && (
                        <button
                            type="button"
                            className="team-progress__action"
                            onClick={() => onViewDetail(team.teamName)}
                            title="查看 Team 详情"
                        >
                            <ExternalLink size={11} aria-hidden="true" />
                            <span>查看详情</span>
                        </button>
                    )}
                    <button
                        type="button"
                        className="team-progress__stop"
                        onClick={handleStop}
                        title="停止当前任务"
                    >
                        <Square size={10} aria-hidden="true" fill="currentColor" />
                        <span>停止</span>
                    </button>
                </div>
            </div>

            <div
                className="team-progress__track"
                role="progressbar"
                aria-valuenow={pct}
                aria-valuemin={0}
                aria-valuemax={100}
            >
                <div
                    className="team-progress__fill"
                    style={{ width: `${pct}%` }}
                    data-indeterminate={!hasProgress ? "true" : "false"}
                />
                {hasProgress && <span className="team-progress__pct">{pct}%</span>}
            </div>
        </div>
    );
};

export default TeamProgressBar;
