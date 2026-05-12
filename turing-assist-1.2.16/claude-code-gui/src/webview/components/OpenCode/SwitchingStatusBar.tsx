/**
 * Switching Status Bar Component
 *
 * R4.5 切 tab UX §2.3 阶段 C：行内状态条。
 * 当切 tab 超过 2s 未 ack 时渲染，分三级降级：
 *   - 2s–5s : 灰色 info 条（vscode-editorInfo）
 *   - 5s–10s: 琥珀色（vscode-editorWarning）
 *   - >10s  : 红色 + 重启 OpenCode 链接（vscode-editorError）
 *
 * 位置：tab bar 和 message list 之间（内嵌式，不是 floating toast）。
 *
 * @module components/OpenCode/SwitchingStatusBar
 */

import React, { memo, useEffect, useMemo, useState } from "react";
import { Loader2, AlertTriangle, RotateCcw, X } from "lucide-react";
import { cn } from "../../../shared/utils/cn";

// ============================================================================
// Types
// ============================================================================

export type SwitchingPhase =
    | "idle"
    | "switching" // 阶段 A/B：正常切换中，不渲染本组件
    | "C-neutral" // 2–5s
    | "C-amber" // 5–10s
    | "C-error"; // >10s 或失败

export interface SwitchingStatusBarProps {
    /** 当前阶段；idle/switching 不渲染本条 */
    phase: SwitchingPhase;
    /** 目标 team 显示名（失败时可省） */
    teamDisplayName?: string;
    /** 开始切换的时间戳（ms），用于计算 elapsed；idle 时可为 null */
    startedAt: number | null;
    /** 可选的失败原因文案（phase=C-error 时显示） */
    errorReason?: string;
    /** 用户点取消 → 回滚 activeTabId 到原 tab */
    onCancel: () => void;
    /** 用户点重试 → 重发 switchSession */
    onRetry: () => void;
    /** 用户点"重启 OpenCode"链接（仅 C-error 且 teamDisplayName 已知时有意义） */
    onRestartServer?: () => void;
}

// ============================================================================
// Helpers
// ============================================================================

/** 根据 elapsed 计算阶段色（供 phase 自动判断时使用） */
export function computePhaseByElapsed(
    elapsedMs: number,
    hasError: boolean,
): SwitchingPhase {
    if (hasError) return "C-error";
    if (elapsedMs < 2000) return "switching";
    if (elapsedMs < 5000) return "C-neutral";
    if (elapsedMs < 10000) return "C-amber";
    return "C-error";
}

/** 每 500ms 重算 elapsed，避免 1s tick 抖动 */
function useElapsedTick(startedAt: number | null, enabled: boolean): number {
    const [elapsed, setElapsed] = useState(0);
    useEffect(() => {
        if (!enabled || startedAt === null) {
            setElapsed(0);
            return;
        }
        const tick = () => setElapsed(Date.now() - startedAt);
        tick();
        const id = setInterval(tick, 500);
        return () => clearInterval(id);
    }, [startedAt, enabled]);
    return elapsed;
}

// ============================================================================
// Component
// ============================================================================

export const SwitchingStatusBar = memo(function SwitchingStatusBar({
    phase,
    teamDisplayName,
    startedAt,
    errorReason,
    onCancel,
    onRetry,
    onRestartServer,
}: SwitchingStatusBarProps) {
    const visible = phase !== "idle" && phase !== "switching";
    const elapsed = useElapsedTick(startedAt, visible);

    const { borderColor, textColor, icon, ariaLive } = useMemo(() => {
        switch (phase) {
            case "C-neutral":
                return {
                    borderColor: "var(--vscode-editorInfo-border, rgba(100,150,255,0.6))",
                    textColor: "var(--vscode-foreground)",
                    icon: (
                        <Loader2
                            className="size-3.5 shrink-0 animate-spin"
                            aria-hidden="true"
                        />
                    ),
                    ariaLive: "polite" as const,
                };
            case "C-amber":
                return {
                    borderColor:
                        "var(--vscode-editorWarning-border, rgba(255,180,60,0.7))",
                    textColor:
                        "var(--vscode-editorWarning-foreground, var(--vscode-foreground))",
                    icon: (
                        <AlertTriangle
                            className="size-3.5 shrink-0"
                            aria-hidden="true"
                        />
                    ),
                    ariaLive: "polite" as const,
                };
            case "C-error":
                return {
                    borderColor:
                        "var(--vscode-editorError-border, var(--vscode-errorForeground))",
                    textColor:
                        "var(--vscode-errorForeground, var(--vscode-foreground))",
                    icon: (
                        <AlertTriangle
                            className="size-3.5 shrink-0"
                            aria-hidden="true"
                        />
                    ),
                    ariaLive: "assertive" as const,
                };
            default:
                return {
                    borderColor: "transparent",
                    textColor: "var(--vscode-foreground)",
                    icon: null,
                    ariaLive: "polite" as const,
                };
        }
    }, [phase]);

    if (!visible) return null;

    const elapsedSec = Math.max(0, Math.floor(elapsed / 1000));
    const showRestart = phase === "C-error" && !!onRestartServer;

    const headline =
        phase === "C-error"
            ? errorReason
                ? `切换失败：${errorReason}`
                : "切换失败"
            : teamDisplayName
              ? `正在切换到 ${teamDisplayName} 环境`
              : "正在切换会话环境";

    return (
        <div
            role="status"
            aria-live={ariaLive}
            className={cn(
                "flex items-center gap-2 border-l-[3px] bg-[var(--vscode-editorInfo-background,rgba(255,255,255,0.04))] px-3 py-1.5 text-xs",
                "animate-in fade-in duration-150",
            )}
            style={{
                borderLeftColor: borderColor,
                color: textColor,
            }}
        >
            {icon}

            <span className="min-w-0 flex-1 truncate">
                <span>{headline}</span>
                {phase !== "C-error" && (
                    <span className="ml-2 opacity-70">· 已等待 {elapsedSec}s</span>
                )}
            </span>

            {phase !== "C-error" && (
                <button
                    type="button"
                    onClick={onRetry}
                    className="inline-flex shrink-0 items-center gap-1 rounded px-1.5 py-0.5 text-[var(--vscode-textLink-foreground)] hover:bg-white/5"
                    title="重试切换"
                >
                    <RotateCcw className="size-3" aria-hidden="true" />
                    <span>重试</span>
                </button>
            )}

            <button
                type="button"
                onClick={onCancel}
                className="inline-flex shrink-0 items-center gap-1 rounded px-1.5 py-0.5 text-[var(--vscode-textLink-foreground)] hover:bg-white/5"
                title="取消切换，回原会话"
            >
                <X className="size-3" aria-hidden="true" />
                <span>取消切换</span>
            </button>

            {showRestart && (
                <button
                    type="button"
                    onClick={onRestartServer}
                    className="inline-flex shrink-0 items-center rounded px-1.5 py-0.5 text-[var(--vscode-textLink-foreground)] underline hover:bg-white/5"
                    title="重启 OpenCode 服务"
                >
                    重启 OpenCode
                </button>
            )}
        </div>
    );
});

export default SwitchingStatusBar;
