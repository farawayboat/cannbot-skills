/**
 * Switch Progress Bar
 *
 * R4.5 M3-4：StatusBar 底部 4px 进度条。
 * - phase === "idle"：不渲染
 * - indeterminate：扫光（2s 周期）
 * - determinate：按 step/total 计算百分比
 *
 * 颜色用 VS Code 原生 `--vscode-progressBar-background`，自动适配浅/深主题。
 *
 * @module components/OpenCode/SwitchProgressBar
 */

import React, { memo } from "react";
import { cn } from "../../../shared/utils/cn";

export type SwitchProgressPhase =
    | "idle"
    | "indeterminate" // 阶段 A/B 早期，扫光
    | "determinate"; // 阶段 B 后期，真实百分比

export interface SwitchProgressBarProps {
    phase: SwitchProgressPhase;
    /** determinate 时的百分比（0-100）；phase != determinate 时忽略 */
    percent?: number;
}

const DEFAULT_CLASS =
    "relative h-[4px] w-full overflow-hidden bg-transparent transition-opacity duration-150";

export const SwitchProgressBar = memo(function SwitchProgressBar({
    phase,
    percent = 0,
}: SwitchProgressBarProps) {
    if (phase === "idle") {
        return null;
    }

    if (phase === "indeterminate") {
        return (
            <div
                className={DEFAULT_CLASS}
                role="progressbar"
                aria-label="切换进度"
                aria-busy="true"
                aria-valuemin={0}
                aria-valuemax={100}
            >
                <div className="switch-progress-indeterminate absolute inset-y-0 left-0 w-[30%] rounded-sm bg-[var(--vscode-progressBar-background,#0e70c0)]" />
                <style>{`
                    @keyframes switchProgressSweep {
                        0% { transform: translateX(-100%); }
                        50% { transform: translateX(200%); }
                        100% { transform: translateX(400%); }
                    }
                    .switch-progress-indeterminate {
                        animation: switchProgressSweep 2s linear infinite;
                    }
                    @media (prefers-reduced-motion: reduce) {
                        .switch-progress-indeterminate {
                            animation-duration: 6s;
                        }
                    }
                `}</style>
            </div>
        );
    }

    // determinate
    const clamped = Math.max(0, Math.min(100, percent));
    return (
        <div
            className={DEFAULT_CLASS}
            role="progressbar"
            aria-label="切换进度"
            aria-valuenow={Math.round(clamped)}
            aria-valuemin={0}
            aria-valuemax={100}
        >
            <div
                className={cn(
                    "h-full bg-[var(--vscode-progressBar-background,#0e70c0)] transition-[width] duration-200 ease-out",
                )}
                style={{ width: `${clamped}%` }}
            />
        </div>
    );
});

export default SwitchProgressBar;
