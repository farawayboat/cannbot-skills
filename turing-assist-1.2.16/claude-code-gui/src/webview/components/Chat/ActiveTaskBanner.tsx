import React from "react";
import { useActiveExecutionStore } from "../../stores/activeExecutionStore";
import "./ActiveTaskBanner.css";

interface ActiveTaskBannerProps {
    onViewSession: () => void;
}

export const ActiveTaskBanner: React.FC<ActiveTaskBannerProps> = ({ onViewSession }) => {
    const team = useActiveExecutionStore((s) => s.team);

    if (!team) return null;

    const { displayName, teamName, step, totalSteps, stepLabel } = team;
    const name = displayName || teamName;

    let pct = 0;
    const hasProgress = typeof step === "number" && typeof totalSteps === "number" && totalSteps > 0;
    if (hasProgress) {
        pct = Math.min(100, Math.round((step / totalSteps!) * 100));
    }

    const stepText = hasProgress
        ? `步骤 ${step}/${totalSteps}`
        : typeof step === "number"
        ? `步骤 ${step}`
        : null;

    return (
        <div
            className="active-task-banner"
            onClick={onViewSession}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") onViewSession(); }}
            title="点击查看当前会话"
            aria-label={`正在执行: ${name}，点击查看详情`}
        >
            <span className="active-task-banner__dot" aria-hidden="true" />
            <div className="active-task-banner__body">
                <div className="active-task-banner__title">
                    <span>{name}</span>
                    {stepText && <span className="active-task-banner__step">· {stepText}</span>}
                </div>
                {stepLabel && (
                    <div className="active-task-banner__label">{stepLabel}</div>
                )}
                <div className="active-task-banner__track">
                    <div
                        className="active-task-banner__fill"
                        style={{ width: hasProgress ? `${pct}%` : "40%" }}
                        data-indeterminate={!hasProgress ? "true" : undefined}
                    />
                </div>
            </div>
            <span className="active-task-banner__action">查看当前会话 →</span>
        </div>
    );
};

export default ActiveTaskBanner;
