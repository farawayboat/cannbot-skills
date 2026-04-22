/**
 * Session Tab Bar Component
 *
 * 多 session tab 并发聊天的顶部标签栏
 * 水平排列、overflow 滚动、状态指示、软告警
 *
 * @module components/OpenCode/SessionTabBar
 */

import React, { memo, useCallback } from "react";
import { AlertTriangle, Loader2, Plus, X } from "lucide-react";
import { cn } from "../../../shared/utils/cn";
import type { OpenCodeSessionInfo, OpenCodeSessionStatus } from "../../../shared/types/session";

// ============================================================================
// Types
// ============================================================================

export interface SessionTabBarProps {
    /** 已打开的 tab sessionId 列表 */
    openTabs: string[];
    /** 当前激活的 tab */
    activeTabId: string | null;
    /** 所有会话信息 */
    sessions: Map<string, OpenCodeSessionInfo>;
    /** 点击 tab 切换 */
    onTabClick: (sessionId: string) => void;
    /** 关闭 tab（不 kill server 端） */
    onTabClose: (sessionId: string) => void;
    /** 新建会话 */
    onNewTab: () => void;
    /** 是否触发软告警（>10 个 tab） */
    tabLimitWarning: boolean;
}

// ============================================================================
// Helpers
// ============================================================================

/**
 * 从 session 信息中提取显示标题
 */
function getSessionTitle(session: OpenCodeSessionInfo | undefined): string {
    if (!session) return "未知会话";
    // 优先用 projectName，其次用 directory 最后一段，最后用 sessionId 前 8 位
    if (session.projectName) return session.projectName;
    if (session.directory) {
        const parts = session.directory.split(/[/\\]/);
        return parts[parts.length - 1] || session.sessionId.slice(0, 8);
    }
    return session.sessionId.slice(0, 8);
}

/**
 * 判断 session 是否正在运行（有活跃任务）
 */
function isSessionActive(status: OpenCodeSessionStatus | undefined): boolean {
    return status === "running" || status === "waiting";
}

// ============================================================================
// Tab Item Component
// ============================================================================

interface TabItemProps {
    sessionId: string;
    isActive: boolean;
    isSessionActive: boolean;
    title: string;
    onClick: () => void;
    onClose: (e: React.MouseEvent) => void;
}

function TabItem({ sessionId, isActive, isSessionActive, title, onClick, onClose }: TabItemProps) {
    return (
        <button
            type="button"
            onClick={onClick}
            className={cn(
                "group flex shrink-0 items-center gap-1.5 rounded-md px-3 py-1.5 text-xs transition-colors max-w-[180px] overflow-hidden",
                isActive
                    ? "bg-white/10 text-foreground"
                    : "text-muted-foreground hover:bg-white/5 hover:text-foreground/80",
            )}
            title={sessionId}
        >
            {/* 状态指示点 */}
            <span
                className={cn(
                    "size-1.5 rounded-full shrink-0 transition-colors",
                    isSessionActive
                        ? "bg-emerald-400 animate-pulse"
                        : "bg-muted-foreground/40",
                )}
            />

            {/* 标题 */}
            <span className="min-w-0 truncate">{title}</span>

            {/* 生成中 spinner（替换状态点旁边的 loading 指示） */}
            {isSessionActive && (
                <Loader2 className="size-3 shrink-0 animate-spin text-emerald-400/70" />
            )}

            {/* 关闭按钮 */}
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
                    "ml-auto flex size-4 shrink-0 items-center justify-center rounded transition-colors",
                    "opacity-0 group-hover:opacity-100 focus:opacity-100",
                    "hover:bg-white/10 hover:text-foreground",
                    isActive && "opacity-60 hover:opacity-100",
                )}
                aria-label={`关闭标签页`}
            >
                <X className="size-3" />
            </span>
        </button>
    );
}

// ============================================================================
// Main Component
// ============================================================================

export const SessionTabBar = memo(function SessionTabBar({
    openTabs,
    activeTabId,
    sessions,
    onTabClick,
    onTabClose,
    onNewTab,
    tabLimitWarning,
}: SessionTabBarProps) {
    const handleTabClose = useCallback(
        (sessionId: string) => (e: React.MouseEvent) => {
            e.stopPropagation();
            onTabClose(sessionId);
        },
        [onTabClose],
    );

    if (openTabs.length === 0) {
        return null;
    }

    return (
        <div className="flex items-center gap-1 border-b border-white/5 bg-white/[0.02] px-2 py-1">
            {/* Tab 列表 */}
            <div
                className="flex min-w-0 flex-1 items-center gap-0.5 overflow-x-auto scrollbar-thin"
                role="tablist"
                aria-label="会话标签页"
            >
                {openTabs.map((sessionId) => {
                    const session = sessions.get(sessionId);
                    const isActive = sessionId === activeTabId;
                    const active = isSessionActive(session?.status);
                    const title = getSessionTitle(session);

                    return (
                        <TabItem
                            key={sessionId}
                            sessionId={sessionId}
                            isActive={isActive}
                            isSessionActive={active}
                            title={title}
                            onClick={() => onTabClick(sessionId)}
                            onClose={handleTabClose(sessionId)}
                        />
                    );
                })}
            </div>

            {/* 软告警图标 */}
            {tabLimitWarning && (
                <div
                    className="flex shrink-0 items-center gap-1 rounded-md bg-amber-500/10 px-2 py-1 text-[10px] text-amber-400"
                    title="打开的会话较多，可能影响性能"
                >
                    <AlertTriangle className="size-3" />
                    <span>{openTabs.length} 个会话</span>
                </div>
            )}

            {/* 新建 tab 按钮 */}
            <button
                type="button"
                onClick={onNewTab}
                className="flex shrink-0 items-center justify-center rounded-md p-1 text-muted-foreground transition-colors hover:bg-white/5 hover:text-foreground"
                title="新建会话"
                aria-label="新建会话"
            >
                <Plus className="size-3.5" />
            </button>
        </div>
    );
});

export default SessionTabBar;
