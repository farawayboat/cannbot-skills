/**
 * Parallel Running Indicator
 *
 * R4.5 M3-4：StatusBar 右侧的"多并行"指示。
 * 当 ≥ 2 个 session 在 running / waiting 时显示 `⟳ ×N` 按钮。
 * 点击展开 popover：列出所有在跑 session（tab 名 + 已运行时间）+ 点行直接切 tab。
 *
 * @module components/OpenCode/ParallelRunningIndicator
 */

import React, { memo, useCallback, useMemo, useState } from "react";
import { Loader2 } from "lucide-react";
import { useShallow } from "zustand/react/shallow";
import { useOpenCodeStore } from "../../stores/opencodeStore";
import type { OpenCodeSessionInfo } from "../../../shared/types/session";

// ============================================================================
// Helpers
// ============================================================================

function isRunning(status: OpenCodeSessionInfo["status"] | undefined): boolean {
    return status === "running" || status === "waiting";
}

function formatElapsed(ms: number): string {
    if (ms < 1000) return "刚刚";
    const s = Math.floor(ms / 1000);
    if (s < 60) return `${s}s`;
    const m = Math.floor(s / 60);
    if (m < 60) return `${m}m ${s % 60}s`;
    const h = Math.floor(m / 60);
    return `${h}h ${m % 60}m`;
}

function getTabTitle(session: OpenCodeSessionInfo): string {
    if (session.title) return session.title;
    if (session.projectName) return session.projectName;
    if (session.teamName) return session.teamName;
    return session.sessionId.slice(0, 8);
}

// ============================================================================
// Component
// ============================================================================

export interface ParallelRunningIndicatorProps {
    /** 当用户点击某行切 tab 时调用（M3-2 handleTabClick） */
    onSwitchTo: (sessionId: string) => void;
}

export const ParallelRunningIndicator = memo(function ParallelRunningIndicator({
    onSwitchTo,
}: ParallelRunningIndicatorProps) {
    const [open, setOpen] = useState(false);

    // 订阅所有 session 中 running 的子集（useShallow 防止每次 store 变化都返回新数组引用）
    const runningSessions = useOpenCodeStore(
        useShallow((state) => {
            const list: OpenCodeSessionInfo[] = [];
            if (state.sessions instanceof Map) {
                state.sessions.forEach((s) => {
                    if (isRunning(s.status)) list.push(s);
                });
            }
            return list;
        })
    );

    const openTabs = useOpenCodeStore((state) => state.openTabs);
    const activeTabId = useOpenCodeStore((state) => state.activeTabId);

    // 仅统计在 openTabs 内的 session（避免后台隐藏 session 干扰计数）
    const visibleRunningSessions = useMemo(() => {
        const tabSet = new Set(openTabs);
        return runningSessions.filter((s) => tabSet.has(s.sessionId));
    }, [runningSessions, openTabs]);

    const handleToggle = useCallback(() => setOpen((v) => !v), []);
    const handleSelect = useCallback(
        (sid: string) => {
            setOpen(false);
            onSwitchTo(sid);
        },
        [onSwitchTo],
    );

    if (visibleRunningSessions.length < 2) {
        return null;
    }

    const now = Date.now();

    return (
        <div className="relative">
            <button
                type="button"
                onClick={handleToggle}
                className="flex shrink-0 items-center gap-1 rounded-md px-2 py-1 text-[11px] text-muted-foreground transition-colors hover:bg-white/5 hover:text-foreground"
                title="并行会话"
                aria-haspopup="dialog"
                aria-expanded={open}
            >
                <Loader2 className="size-3 animate-spin text-emerald-400/80" aria-hidden="true" />
                <span>×{visibleRunningSessions.length}</span>
            </button>

            {open && (
                <>
                    {/* Backdrop */}
                    <div
                        className="fixed inset-0 z-40"
                        onClick={() => setOpen(false)}
                        aria-hidden="true"
                    />
                    {/* Popover */}
                    <div
                        role="dialog"
                        aria-label="并行会话列表"
                        className="bg-popover border-border absolute bottom-full right-0 z-50 mb-1 min-w-[240px] rounded-md border shadow-lg"
                    >
                        <div className="border-b border-white/5 px-3 py-2 text-xs font-semibold text-foreground">
                            正在运行的会话
                        </div>
                        <ul className="max-h-[240px] overflow-y-auto py-1">
                            {visibleRunningSessions.map((s) => {
                                const elapsed = Math.max(0, now - (s.updatedAt ?? now));
                                const isCurrent = s.sessionId === activeTabId;
                                return (
                                    <li key={s.sessionId}>
                                        <button
                                            type="button"
                                            onClick={() => handleSelect(s.sessionId)}
                                            disabled={isCurrent}
                                            className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs transition-colors hover:bg-white/5 disabled:opacity-50"
                                        >
                                            <span
                                                className="size-1.5 shrink-0 rounded-full bg-emerald-400"
                                                aria-hidden="true"
                                            />
                                            <span className="min-w-0 flex-1 truncate text-foreground">
                                                {getTabTitle(s)}
                                            </span>
                                            <span className="shrink-0 text-muted-foreground">
                                                {formatElapsed(elapsed)}
                                            </span>
                                        </button>
                                    </li>
                                );
                            })}
                        </ul>
                    </div>
                </>
            )}
        </div>
    );
});

export default ParallelRunningIndicator;
