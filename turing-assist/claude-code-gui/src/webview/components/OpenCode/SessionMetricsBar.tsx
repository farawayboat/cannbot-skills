/**
 * Session Metrics Bar Component
 *
 * 显示会话工作时间和成本的紧凑指标栏
 * 参考 Palot 的 session-metrics-bar.tsx 设计
 *
 * @module components/OpenCode/SessionMetricsBar
 */

import React, { memo, useEffect, useState } from "react";
import { Timer, Coins, BarChart3 } from "lucide-react";
import { cn } from "../../../shared/utils/cn";
import { Tooltip, TooltipContent, TooltipTrigger } from "../../ui/tooltip";
import { Dialog, DialogTrigger, DialogContent, DialogTitle } from "../../ui/dialog";
import type { OpenCodeSessionMetrics, OpenCodeMessage } from "../../../shared/types/session";
import { formatWorkDuration, formatCost, formatTokens } from "../../lib/session-metrics";

// ============================================================================
// Types
// ============================================================================

interface SessionMetricsBarProps {
    /** 会话 ID */
    sessionId: string;
    /** 会话指标数据 */
    metrics: OpenCodeSessionMetrics | null;
    /** 是否正在工作 */
    isWorking?: boolean;
    /** 是否紧凑模式 */
    compact?: boolean;
}

// ============================================================================
// Separator Component
// ============================================================================

function Separator() {
    return (
        <span className="text-muted-foreground/20" aria-hidden="true">
            ·
        </span>
    );
}

// ============================================================================
// Live Work Time Ticker
// ============================================================================

interface LiveWorkTimeProps {
    completedMs: number;
    activeStartMs: number;
}

/**
 * 实时更新工作时间显示
 */
function LiveWorkTime({ completedMs, activeStartMs }: LiveWorkTimeProps) {
    const [display, setDisplay] = useState(() =>
        formatWorkDuration(completedMs + (Date.now() - activeStartMs)),
    );

    useEffect(() => {
        const tick = () =>
            setDisplay(formatWorkDuration(completedMs + (Date.now() - activeStartMs)));
        tick();
        const id = setInterval(tick, 1000);
        return () => clearInterval(id);
    }, [completedMs, activeStartMs]);

    return <>{display}</>;
}

// ============================================================================
// Metric Cell Component
// ============================================================================

interface MetricCellProps {
    label: string;
    value: string;
}

function MetricCell({ label, value }: MetricCellProps) {
    return (
        <div className="flex flex-col items-center gap-0.5">
            <span className="text-[10px] text-muted-foreground">{label}</span>
            <span className="tabular-nums text-foreground">{value}</span>
        </div>
    );
}

// ============================================================================
// Metrics Popover Content
// ============================================================================

interface MetricsPopoverProps {
    metrics: OpenCodeSessionMetrics;
}

function MetricsPopover({ metrics }: MetricsPopoverProps) {
    const raw = metrics.tokens;

    return (
        <DialogContent className="w-64 gap-0 p-0">
            <DialogTitle className="sr-only">Session Metrics</DialogTitle>
            <div className="space-y-3 p-3 text-xs">
                {/* Summary row */}
                <div className="grid grid-cols-3 gap-2">
                    <MetricCell label="Time" value={formatWorkDuration(metrics.workTimeMs)} />
                    <MetricCell label="Cost" value={formatCost(metrics.cost)} />
                    <MetricCell label="Tokens" value={formatTokens(raw.total)} />
                </div>

                {/* Token breakdown */}
                {raw.total > 0 && (
                    <div>
                        <p className="mb-1.5 font-medium text-foreground/80">Token Breakdown</p>
                        <div className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-muted-foreground">
                            <span>Input</span>
                            <span className="text-right tabular-nums">
                                {formatTokens(raw.input)}
                            </span>
                            <span>Output</span>
                            <span className="text-right tabular-nums">
                                {formatTokens(raw.output)}
                            </span>
                            {raw.reasoning > 0 && (
                                <>
                                    <span>Reasoning</span>
                                    <span className="text-right tabular-nums">
                                        {formatTokens(raw.reasoning)}
                                    </span>
                                </>
                            )}
                            <span>Cache read</span>
                            <span className="text-right tabular-nums">
                                {formatTokens(raw.cacheRead)}
                            </span>
                            {raw.cacheWrite > 0 && (
                                <>
                                    <span>Cache write</span>
                                    <span className="text-right tabular-nums">
                                        {formatTokens(raw.cacheWrite)}
                                    </span>
                                </>
                            )}
                        </div>
                        {metrics.cacheEfficiency > 0 && (
                            <p className="mt-1 text-muted-foreground">
                                Cache hit rate: {metrics.cacheEfficiency.toFixed(1)}%
                            </p>
                        )}
                    </div>
                )}

                {/* Exchanges */}
                <div>
                    <p className="mb-1.5 font-medium text-foreground/80">Exchanges</p>
                    <div className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-muted-foreground">
                        <span>User messages</span>
                        <span className="text-right tabular-nums">{metrics.userMessageCount}</span>
                        <span>Agent responses</span>
                        <span className="text-right tabular-nums">
                            {metrics.assistantMessageCount}
                        </span>
                    </div>
                </div>

                {/* Averages */}
                <div className="border-t border-border/50 pt-2">
                    <div className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-muted-foreground">
                        <span>Avg cost / exchange</span>
                        <span className="text-right tabular-nums">
                            {formatCost(metrics.avgExchangeCost)}
                        </span>
                        <span>Avg time / exchange</span>
                        <span className="text-right tabular-nums">
                            {formatWorkDuration(metrics.avgExchangeTimeMs)}
                        </span>
                    </div>
                </div>
            </div>
        </DialogContent>
    );
}

// ============================================================================
// Main Component
// ============================================================================

export const SessionMetricsBar = memo(function SessionMetricsBar({
    sessionId,
    metrics,
    isWorking,
    compact = false,
}: SessionMetricsBarProps) {
    if (!metrics || (metrics.exchangeCount === 0 && metrics.assistantMessageCount === 0)) {
        return null;
    }

    const hasTokens = metrics.tokens.total > 0;
    const hasToolCalls = (metrics.toolCallCount ?? 0) > 0;

    return (
        <div
            className={cn(
                "flex min-w-0 flex-wrap items-center",
                compact ? "gap-x-1 gap-y-0.5" : "gap-x-1.5 gap-y-0.5",
            )}
        >
            {/* Work time */}
            <Tooltip>
                <TooltipTrigger
                    render={
                        <span className="inline-flex cursor-default items-center gap-1 text-xs tabular-nums text-muted-foreground/60" />
                    }
                >
                    <Timer className="size-3" aria-hidden="true" />
                    {metrics.activeStartMs != null ? (
                        <LiveWorkTime
                            completedMs={metrics.completedWorkTimeMs}
                            activeStartMs={metrics.activeStartMs}
                        />
                    ) : (
                        formatWorkDuration(metrics.workTimeMs)
                    )}
                </TooltipTrigger>
                <TooltipContent side="bottom" align="end">
                    <div className="space-y-1 text-xs">
                        <p className="font-medium">Work Time</p>
                        <p className="text-background/60">
                            Avg per exchange: {formatWorkDuration(metrics.avgExchangeTimeMs)}
                        </p>
                    </div>
                </TooltipContent>
            </Tooltip>

            {/* Cost */}
            {metrics.cost > 0 && (
                <>
                    <Separator />
                    <Tooltip>
                        <TooltipTrigger
                            render={
                                <span className="inline-flex cursor-default items-center gap-1 text-xs tabular-nums text-muted-foreground/60" />
                            }
                        >
                            <Coins className="size-3" aria-hidden="true" />
                            {formatCost(metrics.cost)}
                        </TooltipTrigger>
                        <TooltipContent side="bottom" align="end">
                            <div className="space-y-1 text-xs">
                                <p className="font-medium">Cost</p>
                                <p className="text-background/60">
                                    Avg per exchange: {formatCost(metrics.avgExchangeCost)}
                                </p>
                            </div>
                        </TooltipContent>
                    </Tooltip>
                </>
            )}

            {/* Details popover — full stats breakdown */}
            {(hasTokens || hasToolCalls) && (
                <>
                    <Separator />
                    <Dialog>
                        <DialogTrigger
                            render={
                                <button
                                    type="button"
                                    className="inline-flex cursor-pointer items-center gap-1 text-xs text-muted-foreground/60 transition-colors hover:text-muted-foreground"
                                />
                            }
                        >
                            <BarChart3 className="size-3" aria-hidden="true" />
                        </DialogTrigger>
                        <MetricsPopover metrics={metrics} />
                    </Dialog>
                </>
            )}
        </div>
    );
});

export default SessionMetricsBar;
