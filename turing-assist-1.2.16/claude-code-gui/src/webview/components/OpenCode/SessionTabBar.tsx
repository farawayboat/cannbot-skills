/**
 * Session Tab Bar Component
 *
 * 多 session tab 并发聊天的顶部标签栏
 * 水平排列、overflow 滚动、状态指示、软告警
 *
 * Phase 5 多工作区支持：
 * - 单 workspace：保持当前单行布局（无感知）
 * - 多 workspace：按 workspace 分组显示，带 workspace 颜色标记和名称 header
 *
 * @module components/OpenCode/SessionTabBar
 */

import React, { memo, useCallback, useEffect, useMemo } from "react";
import { AlertTriangle, Loader2, X } from "lucide-react";
import { cn } from "../../../shared/utils/cn";
import type { OpenCodeSessionInfo, OpenCodeSessionStatus } from "../../../shared/types/session";
import {
    useOpenCodeStore,
    useSessionUnreadCount,
    useSessionRecentlyFinishedAt,
    useShallow,
    useTabGroups,
    useIsMultiWorkspace,
    type TabGroup,
} from "../../stores/opencodeStore";

// ============================================================================
// Types
// ============================================================================

export interface SessionTabBarProps {
    /** 已打开的 tab sessionId 列表 */
    openTabs: string[];
    /** 当前激活的 tab */
    activeTabId: string | null;
    /** 会话数量（标量，避免 Map 引用变更导致 memo 失效） */
    sessionsCount: number;
    /** 点击 tab 切换 */
    onTabClick: (sessionId: string) => void;
    /** 关闭 tab（不 kill server 端） */
    onTabClose: (sessionId: string) => void;
    /** 是否触发软告警（>10 个 tab） */
    tabLimitWarning: boolean;
}

// ============================================================================
// Constants
// ============================================================================

/** recentlyFinished 徽章显示的 TTL */
const RECENTLY_FINISHED_TTL_MS = 5000;
/** GC 定时器周期 */
const RECENTLY_FINISHED_PRUNE_INTERVAL_MS = 2000;

// ============================================================================
// Helpers
// ============================================================================

/** 从 session 信息中提取显示标题 */
function getSessionTitle(session: OpenCodeSessionInfo | undefined): string {
    if (!session) return "未知会话";
    if (session.title) return session.title;
    if (session.projectName) return session.projectName;
    if (session.directory) {
        const parts = session.directory.split(/[/\\]/);
        return parts[parts.length - 1] || session.sessionId.slice(0, 8);
    }
    return session.sessionId.slice(0, 8);
}

/** 从 teamName 提取 2-3 字符短名（用于 tab 徽章） */
function getTeamShortLabel(teamName: string | undefined): string {
    if (!teamName) return "";
    const parts = teamName.split(/[-_]/).filter(Boolean);
    if (parts.length === 0) return teamName.slice(0, 3).toLowerCase();
    if (parts.length === 1) return parts[0].slice(0, 3).toLowerCase();
    return parts
        .slice(0, 3)
        .map((p) => p[0])
        .join("")
        .toLowerCase();
}

/** teamName → stable 色（HSL hash，浅/深色可直接用） */
function getTeamColor(teamName: string | undefined): string {
    if (!teamName) return "var(--vscode-descriptionForeground)";
    let hash = 0;
    for (let i = 0; i < teamName.length; i++) {
        hash = (hash << 5) - hash + teamName.charCodeAt(i);
        hash |= 0;
    }
    const hue = Math.abs(hash) % 360;
    return `hsl(${hue} 70% 55%)`;
}

/** versionChannel → 小标字符（仅 latest/user 显示） */
function getChannelBadge(channel: string | undefined): string | null {
    if (!channel || channel === "stable") return null;
    if (channel === "latest") return "L";
    if (channel === "user") return "U";
    return null;
}

/** workspace name → 缩写（2-3 字符，用于分组 header） */
function getWorkspaceAbbrev(name: string): string {
    const parts = name.split(/[\s-_]/).filter(Boolean);
    if (parts.length >= 2) {
        return parts.slice(0, 3).map((p) => p[0].toUpperCase()).join("");
    }
    return name.slice(0, 3).toUpperCase();
}

/** workspace colorIndex → CSS 颜色（与 VS Code 侧颜色索引对齐） */
function getWorkspaceColor(colorIndex: number | undefined): string {
    const colors = [
        "#1abc9c", // teal
        "#2ecc71", // green
        "#3498db", // blue
        "#9b59b6", // purple
        "#e74c3c", // red
        "#e67e22", // orange
        "#f1c40f", // yellow
        "#1f77b4", // dark blue
    ];
    if (colorIndex == null) return "var(--vscode-descriptionForeground)";
    return colors[colorIndex % colors.length];
}

// ============================================================================
// Tiered sorting helpers
// ============================================================================

/** Tier: 0 = active (running/waiting/error/pendingPermission), 1 = idle/completed, 2 = unknown */
function getSessionTier(
    session: OpenCodeSessionInfo | undefined,
    hasPendingPermission: boolean,
): number {
    if (!session) return 2;
    if (hasPendingPermission) return 0;
    const { status } = session;
    if (status === "running" || status === "waiting" || status === "error") return 0;
    return 1;
}

/** Compare two session IDs for tiered sort (Tier → updatedAt desc → title alpha) */
function compareSessionOrder(
    a: string,
    b: string,
    sessions: Map<string, OpenCodeSessionInfo>,
    pendingIds: readonly string[],
): number {
    const sA = sessions.get(a);
    const sB = sessions.get(b);
    const tierA = getSessionTier(sA, pendingIds.includes(a));
    const tierB = getSessionTier(sB, pendingIds.includes(b));
    if (tierA !== tierB) return tierA - tierB;

    const timeA = sA?.updatedAt ?? 0;
    const timeB = sB?.updatedAt ?? 0;
    if (timeA !== timeB) return timeB - timeA;

    return getSessionTitle(sA).localeCompare(getSessionTitle(sB));
}

// ============================================================================
// Workspace Separator Component (Phase 5: Multi-Workspace)
// ============================================================================

interface WorkspaceSeparatorProps {
    group: TabGroup;
}

const WorkspaceSeparator = memo(function WorkspaceSeparator({ group }: WorkspaceSeparatorProps) {
    const color = getWorkspaceColor(group.colorIndex);
    const abbrev = getWorkspaceAbbrev(group.workspaceName);

    return (
        <div className="flex shrink-0 items-center gap-1.5 py-1" title={`工作区: ${group.workspaceName}`}>
            <span
                className="size-2 rounded-full shrink-0"
                style={{ backgroundColor: color }}
                aria-hidden="true"
            />
            <span
                className="text-[9px] font-bold tracking-wider uppercase leading-none"
                style={{ color }}
                aria-hidden="true"
            >
                {abbrev}
            </span>
        </div>
    );
});

// ============================================================================
// Tab Item Component
// ============================================================================

interface TabItemProps {
    sessionId: string;
    isActive: boolean;
    hasPendingPermission: boolean;
    onClick: () => void;
    onClose: (e: React.MouseEvent) => void;
}

const TabItem = memo(function TabItem({
    sessionId,
    isActive,
    hasPendingPermission,
    onClick,
    onClose,
}: TabItemProps) {
    // Per-session reactive 订阅：仅本 session 数据变更时重渲染（palot atomFamily 等价模式）
    const session = useOpenCodeStore(
        useShallow((state) => state.sessions.get(sessionId)),
    );
    const title = getSessionTitle(session);
    const teamLabel = getTeamShortLabel(session?.teamName);
    const teamColor = getTeamColor(session?.teamName);
    const channelBadge = getChannelBadge(session?.versionChannel);
    const status: OpenCodeSessionStatus | undefined = session?.status;
    const isRunning = status === "running" || status === "waiting";
    const isError = status === "error";

    const unread = useSessionUnreadCount(sessionId);
    const finishedAt = useSessionRecentlyFinishedAt(sessionId);
    // R4.5 fix: use local state for time instead of Date.now() in render body.
    // Date.now() in render causes re-render on every store update (Zustand subscriptions),
    // which combined with showRecentlyFinished time-check created infinite re-render loops
    // (React error #300) after closing all tabs.
    const [now, setNow] = React.useState(Date.now());
    useEffect(() => {
        const id = setInterval(() => setNow(Date.now()), RECENTLY_FINISHED_PRUNE_INTERVAL_MS);
        return () => clearInterval(id);
    }, []);
    const showRecentlyFinished =
        !isActive &&
        !isRunning &&
        finishedAt !== undefined &&
        now - finishedAt < RECENTLY_FINISHED_TTL_MS;

    // 状态点颜色优先级：error > pendingPermission > running > recentlyFinished > idle
    let dotClass: string;
    if (isError) {
        dotClass = "bg-[var(--vscode-errorForeground)]";
    } else if (hasPendingPermission) {
        dotClass = "bg-amber-400 animate-pulse";
    } else if (isRunning) {
        dotClass = "bg-emerald-400 animate-pulse";
    } else if (showRecentlyFinished) {
        dotClass = "bg-emerald-500/80";
    } else {
        dotClass = "bg-muted-foreground/40";
    }

    // Phase 5：tooltip 中显示 workspace 信息
    const workspaceName = session?.workspaceUri
        ? session.workspaceUri.split(/[/\\]/).pop()
        : undefined;
    const titleAttr = session?.teamName
        ? `${session.teamName}${session.versionChannel && session.versionChannel !== "stable" ? " · " + session.versionChannel : ""}${workspaceName ? " · " + workspaceName : ""} · ${sessionId}`
        : workspaceName
          ? `${workspaceName} · ${sessionId}`
          : sessionId;

    return (
        <button
            type="button"
            onClick={onClick}
            className={cn(
                "group flex shrink-0 items-center gap-1.5 rounded-md px-3 py-1.5 text-xs transition-colors max-w-[200px] overflow-hidden",
                isActive
                    ? "bg-white/10 text-foreground"
                    : "text-muted-foreground hover:bg-white/5 hover:text-foreground/80",
            )}
            title={titleAttr}
            role="tab"
            aria-selected={isActive}
        >
            {/* 状态指示点 */}
            <span
                className={cn(
                    "size-1.5 rounded-full shrink-0 transition-colors",
                    dotClass,
                )}
                aria-hidden="true"
            />

            {/* Team 短名徽章（有 teamName 时显示） */}
            {teamLabel && (
                <span
                    className="shrink-0 rounded border px-1 py-[1px] text-[9px] font-semibold tracking-wide uppercase leading-tight"
                    style={{ color: teamColor, borderColor: teamColor }}
                    aria-label={`Team ${session?.teamName}`}
                >
                    {teamLabel}
                </span>
            )}

            {/* Channel 小标（仅 latest/user） */}
            {channelBadge && (
                <span
                    className="shrink-0 rounded bg-amber-400/25 px-1 text-[9px] font-semibold leading-tight text-amber-300"
                    title={`版本通道: ${session?.versionChannel}`}
                    aria-label={`channel ${session?.versionChannel}`}
                >
                    {channelBadge}
                </span>
            )}

            {/* 标题 */}
            <span className="min-w-0 truncate">{title}</span>

            {/* 生成中 spinner（无 pendingPermission 且 running/waiting 时） */}
            {isRunning && !hasPendingPermission && (
                <Loader2
                    className="size-3 shrink-0 animate-spin text-emerald-400/70"
                    aria-hidden="true"
                />
            )}

            {/* 权限等待徽章（非 active 才显示，避免自己挡自己） */}
            {!isActive && hasPendingPermission && (
                <span
                    className="ml-auto shrink-0 rounded-full bg-amber-500/80 px-1.5 py-[1px] text-[9px] font-bold leading-tight text-white"
                    aria-label="等待权限确认"
                >
                    !
                </span>
            )}

            {/* 未读消息数（品牌橙，非 active 且无 pendingPermission） */}
            {!isActive && !hasPendingPermission && unread > 0 && (
                <span
                    className="ml-auto shrink-0 rounded-full px-1.5 py-[1px] text-[9px] font-semibold leading-tight text-white"
                    style={{
                        backgroundColor: "var(--brand-orange, #ff7a1a)",
                        opacity: 0.85,
                    }}
                    aria-label={`${unread} 条未读消息`}
                >
                    {unread >= 100 ? "99+" : unread}
                </span>
            )}

            {/* 刚完成（emerald ✓，非 active + 无 pending + 无未读 + 5s 内完成） */}
            {!isActive &&
                !hasPendingPermission &&
                unread === 0 &&
                showRecentlyFinished && (
                    <span
                        className="ml-auto shrink-0 rounded-full bg-emerald-500/75 px-1.5 py-[1px] text-[9px] font-semibold leading-tight text-white"
                        aria-label="已完成"
                    >
                        ✓
                    </span>
                )}

            {/* 关闭按钮（hover 显示） */}
            <span
                role="button"
                tabIndex={0}
                onClick={onClose}
                onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                        onClose(e as unknown as React.MouseEvent);
                    }
                }}
                className={cn(
                    "ml-1 flex size-4 shrink-0 items-center justify-center rounded transition-colors",
                    "opacity-0 group-hover:opacity-100 focus:opacity-100",
                    "hover:bg-white/10 hover:text-foreground",
                    isActive && "opacity-60 hover:opacity-100",
                )}
                aria-label="关闭标签页"
            >
                <X className="size-3" />
            </span>
        </button>
    );
});

// ============================================================================
// Main Component
// ============================================================================

export const SessionTabBar = memo(function SessionTabBar({
    openTabs,
    activeTabId,
    sessionsCount: _sessionsCount,
    onTabClick,
    onTabClose,
    tabLimitWarning,
}: SessionTabBarProps) {
    // 不订阅 sessions Map。排序通过 getState() 非响应式读取，
    // 各 TabItem 通过 per-session selector 独立订阅（palot atomFamily 模式）

    const handleTabClose = useCallback(
        (sessionId: string) => (e: React.MouseEvent) => {
            e.stopPropagation();
            onTabClose(sessionId);
        },
        [onTabClose],
    );

    // R4.5 M3-3：定时 prune 过期的 recentlyFinishedAt
    const pruneRecentlyFinished = useOpenCodeStore((s) => s.pruneRecentlyFinished);
    useEffect(() => {
        const id = setInterval(() => {
            pruneRecentlyFinished(RECENTLY_FINISHED_TTL_MS);
        }, RECENTLY_FINISHED_PRUNE_INTERVAL_MS);
        return () => clearInterval(id);
    }, [pruneRecentlyFinished]);

    // 订阅 pendingPermissions 列表用于检测每个 tab 是否有待处理权限。
    // 返回排序数组 + useShallow 做浅比较，避免每次 new Set() 导致无限重渲染。
    const pendingPermissionSessionIds = useOpenCodeStore(
        useShallow((s) => {
            const ids: string[] = [];
            for (const list of s._pendingPermissionsBySession.values()) {
                for (const p of list) {
                    if (p.sessionId && !ids.includes(p.sessionId)) ids.push(p.sessionId);
                }
            }
            return ids.sort();
        }),
    );

    // Phase 5：多工作区分组
    const tabGroups = useTabGroups();
    const isMultiWorkspace = useIsMultiWorkspace();

    // 三级排序：活跃（running/waiting/error/pendingPermission）→ 空闲（idle/completed）
    // 采用 palot 模式：sort deps 仅跟踪索引（openTabs + permissions），
    // session 数据通过 getState() 非响应式读取，状态变更由各 TabItem 独立订阅驱动
    const sortedTabs = useMemo(() => {
        const currentSessions = useOpenCodeStore.getState().sessions;
        return [...openTabs].sort((a, b) => compareSessionOrder(a, b, currentSessions, pendingPermissionSessionIds));
    }, [openTabs, pendingPermissionSessionIds]);
    const sortedTabGroups = useMemo(() => {
        if (!tabGroups) return null;
        const currentSessions = useOpenCodeStore.getState().sessions;
        return tabGroups.map((group) => {
            const sortedIds = [...group.sessionIds].sort(
                (a, b) => compareSessionOrder(a, b, currentSessions, pendingPermissionSessionIds),
            );
            return { ...group, sessionIds: sortedIds };
        });
    }, [tabGroups, pendingPermissionSessionIds]);

    // 渲染 Tab 项的复用函数 — 必须在 early return 之前定义（React hooks 规则）
    // TabItem 内部自行订阅 per-session 数据（palot atomFamily 等价模式），此处只传轻量 props
    const renderTab = useCallback(
        (sessionId: string) => {
            const isActive = sessionId === activeTabId;
            const hasPendingPermission = pendingPermissionSessionIds.includes(sessionId);

            return (
                <TabItem
                    key={sessionId}
                    sessionId={sessionId}
                    isActive={isActive}
                    hasPendingPermission={hasPendingPermission}
                    onClick={() => onTabClick(sessionId)}
                    onClose={handleTabClose(sessionId)}
                />
            );
        },
        [activeTabId, pendingPermissionSessionIds, onTabClick, handleTabClose],
    );

    if (openTabs.length === 0) {
        return null;
    }

    return (
        <div
            className="flex items-center gap-1 border-b border-white/5 bg-white/[0.02] px-2 py-1"
            role="tablist"
            aria-label="会话标签页"
        >
            {/* Tab 列表 */}
            <div className="flex min-w-0 flex-1 items-center gap-0.5 overflow-x-auto scrollbar-thin">
                {isMultiWorkspace && sortedTabGroups ? (
                    // 多 workspace：按 workspace 分组显示（组内按 tier 排序）
                    sortedTabGroups.flatMap((group, gi) => [
                        <WorkspaceSeparator key={`ws-${group.workspaceUri}`} group={group} />,
                        ...group.sessionIds.map(renderTab),
                        // 在分组之间添加分隔线（非最后一个分组）
                        gi < sortedTabGroups.length - 1 ? (
                            <div
                                key={`sep-${group.workspaceUri}`}
                                className="mx-1 w-px shrink-0 self-stretch bg-white/10"
                                aria-hidden="true"
                            />
                        ) : null,
                    ]).filter(Boolean)
                ) : (
                    // 单 workspace：按 tier 排序
                    sortedTabs.map(renderTab)
                )}
            </div>

            {/* 软告警图标 */}
            {tabLimitWarning && (
                <div
                    className="flex shrink-0 items-center gap-1 rounded-md bg-amber-500/10 px-2 py-1 text-[10px] text-amber-400"
                    title="打开的会话较多，可能影响性能"
                    role="status"
                >
                    <AlertTriangle className="size-3" aria-hidden="true" />
                    <span>{openTabs.length} 个会话</span>
                </div>
            )}
        </div>
    );
});

export default SessionTabBar;
