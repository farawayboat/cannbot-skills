/**
 * HomeShell
 *
 * View router between HomePage / TeamDetail / SkillMarket driven by
 * `uiStore.view`. Skill modal state stays local (it's a transient overlay
 * on top of whatever view is active), but the primary route lives in the
 * store so outside components (e.g., TeamProgressBar "查看详情") can
 * navigate without going through a callback tree.
 *
 * The launch handler is wired in two steps:
 *   1. Optimistically set `activeExecutionStore.team` so the ModeTag switches
 *      immediately (the "隐式模式切换" visual feedback the team-lead asked for).
 *   2. Post a `startTeam` message to the extension. The extension acknowledges
 *      with `teamStarted { ok, sessionId?, mode, teamName, teamDir, lastSession? }`.
 *      On ok we clear the `launching` flag and hop back to the home feed; on
 *      failure we surface the error via the ModeTag (store reset) + inline hint.
 */

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useMarketplaceStore } from "../../stores/marketplaceStore";
import { useActiveExecutionStore } from "../../stores/activeExecutionStore";
import { useSessionStore } from "../../stores/sessionStore";
import { useUIStore } from "../../stores/uiStore";
import { useOpenCodeStore } from "../../stores/opencodeStore";
import { postMessageToExtension } from "../../hooks/useVSCode";
import type {
    LastSessionRecord,
    PluginIndex,
    SkillIndex,
} from "../../../shared/types/marketplace";
import { HomePage } from "./HomePage";
import { SkillForm } from "./SkillForm";
import { SkillMarket } from "./SkillMarket";
import { TeamDetail, type TeamDetailLaunchPayload } from "./TeamDetail";

// Stable empty-array sentinels. Using `?? []` inline in a Zustand selector
// creates a new array reference on every call, causing useSyncExternalStore
// to see a "changed" snapshot every render → React error #185.
const EMPTY_PLUGINS: PluginIndex[] = [];
const EMPTY_SKILLS: SkillIndex[] = [];

export interface HomeShellProps {
    /**
     * Optional hook called just before posting `startTeam` to the extension.
     * Return `false` to cancel the launch (e.g., show a modal first).
     */
    onRequestLaunch?: (payload: TeamDetailLaunchPayload, plugin: PluginIndex) => boolean | void;
    /** Invoked after the extension acknowledges `teamStarted { ok: true }`. */
    onTeamStarted?: (teamName: string) => void;
    /** Invoked when the user picks a Skill from the home feed. Phase 4 will wire this. */
    onSelectSkill?: (skillName: string) => void;
    /** Invoked after the extension acks `skillInvoked { ok: true }`. */
    onSkillInvoked?: (skillName: string) => void;
    /** Invoked when the user clicks "继续" on the continue card. */
    onContinueLast?: (session: LastSessionRecord) => void;
}

export const HomeShell: React.FC<HomeShellProps> = ({
    onRequestLaunch,
    onTeamStarted,
    onSelectSkill,
    onSkillInvoked,
    onContinueLast,
}) => {
    const plugins = useMarketplaceStore((s) => s.index?.plugins ?? EMPTY_PLUGINS);
    const skills = useMarketplaceStore((s) => s.index?.skills ?? EMPTY_SKILLS);
    const view = useUIStore((s) => s.view);
    const viewTeamName = useUIStore((s) => s.viewTeamName);
    const setView = useUIStore((s) => s.setView);
    const selectedTeamName = view === "team-detail" ? viewTeamName : null;
    const marketOpen = view === "skill-market";
    const [activeSkillName, setActiveSkillName] = useState<string | null>(null);
    const [launching, setLaunching] = useState(false);
    const [launchError, setLaunchError] = useState<string | null>(null);

    const selectedPlugin: PluginIndex | null = React.useMemo(() => {
        if (!selectedTeamName) return null;
        return plugins.find((p) => p.name === selectedTeamName) ?? null;
    }, [plugins, selectedTeamName]);

    const activeSkill: SkillIndex | null = useMemo(() => {
        if (!activeSkillName) return null;
        // Fallback: even when the marketplace index has no entry (unlikely), we
        // still want the modal to render against the provided name so the user
        // isn't left with a dead click.
        return (
            skills.find((s) => s.name === activeSkillName) ?? {
                name: activeSkillName,
                path: "",
                category: "",
            }
        );
    }, [skills, activeSkillName]);

    // React to the extension's `teamStarted` ack: ok → navigate home + reset
    // launch flag; error → surface the reason and revert the optimistic mode
    // switch so ModeTag doesn't lie. Failure payloads may omit `teamName`, so
    // we only require a name match on the success branch.
    useEffect(() => {
        const handler = (event: MessageEvent) => {
            const msg = event.data;
            if (!msg || typeof msg !== "object" || msg.type !== "teamStarted") return;

            if (msg.ok) {
                if (typeof msg.teamName !== "string" || msg.teamName !== selectedTeamName) return;
                setLaunching(false);
                setLaunchError(null);
                onTeamStarted?.(msg.teamName);
                // Hop back to the home feed so the chat thread is visible.
                setView("home");
            } else {
                // Failure: teamName is optional. If it's present, make sure it
                // matches the launch we kicked off; otherwise swallow stray errors
                // from unrelated launches.
                if (
                    typeof msg.teamName === "string" &&
                    msg.teamName !== selectedTeamName
                ) {
                    return;
                }
                setLaunching(false);
                setLaunchError(
                    typeof msg.error === "string" ? msg.error : "Team 启动失败，请重试",
                );
                useActiveExecutionStore.getState().setTeam(null);
            }
        };
        window.addEventListener("message", handler);
        return () => window.removeEventListener("message", handler);
    }, [selectedTeamName, onTeamStarted, setView]);

    const handleSelectTeam = useCallback(
        (teamName: string) => {
            setLaunchError(null);
            setView("team-detail", teamName);
        },
        [setView],
    );

    const handleBack = useCallback(() => {
        setView("home");
        setLaunchError(null);
    }, [setView]);

    const handleLaunch = useCallback(
        (payload: TeamDetailLaunchPayload) => {
            if (!selectedPlugin) return;

            // Guard: a Team is already running. Double-posting startTeam would
            // make OpenCodeService re-send `/team-start …` to the agent even
            // though `enterTeamMode` is idempotent — producing duplicate
            // workflow instructions. Surface a notification instead.
            const activeTeam = useActiveExecutionStore.getState().team;
            if (activeTeam) {
                useUIStore
                    .getState()
                    .showInfo(
                        `Team "${activeTeam.displayName || activeTeam.teamName}" 正在运行`,
                        "请先停止当前任务再启动新 Team",
                    );
                return;
            }

            const consent = onRequestLaunch?.(payload, selectedPlugin);
            if (consent === false) return;

            // Optimistic ModeTag: immediately switch to "Team 模式 · {name}".
            // The extension will push `activeModeChanged` / update
            // `sessionStore.lastSession` on success; the teamStarted failure
            // branch above reverts this if the launch errors out.
            useActiveExecutionStore.getState().setTeam({
                teamName: payload.teamName,
                displayName: selectedPlugin.displayName,
                step: 1,
            });

            // Optimistic sessionStore seed: lets "继续上次" light up immediately
            // even before the extension echoes `teamStarted.lastSession`. The
            // extension's authoritative record overwrites this on ack.
            useSessionStore.getState()._setLastSession({
                teamName: payload.teamName,
                teamDisplayName: selectedPlugin.displayName,
                teamIcon: selectedPlugin.icon,
                directory: payload.directory,
                description: payload.task || undefined,
                startedAt: Date.now(),
                step: 1,
            });

            setLaunching(true);
            setLaunchError(null);

            // 标记正在创建新会话，防止 ChatView 自动选择最近的已有会话
            useOpenCodeStore.getState().setIsCreatingNewChat(true);
            useOpenCodeStore.getState().setCurrentSessionId(null);

            postMessageToExtension({
                type: "startTeam",
                teamName: payload.teamName,
                directory: payload.directory,
                description: payload.task || undefined,
            });
        },
        [selectedPlugin, onRequestLaunch],
    );

    const handleSelectSkill = useCallback(
        (skillName: string) => {
            setActiveSkillName(skillName);
            onSelectSkill?.(skillName);
        },
        [onSelectSkill],
    );

    const handleCloseSkillForm = useCallback(() => {
        setActiveSkillName(null);
    }, []);

    const handleOpenMarket = useCallback(() => {
        setView("skill-market");
    }, [setView]);

    const handleCloseMarket = useCallback(() => {
        setView("home");
    }, [setView]);

    const handleSelectSkillFromMarket = useCallback(
        (skillName: string) => {
            setActiveSkillName(skillName);
            onSelectSkill?.(skillName);
        },
        [onSelectSkill],
    );

    const handleSkillInvoked = useCallback((_skillName: string) => {
        onSkillInvoked?.(_skillName);
    }, [onSkillInvoked]);

    const handleContinueLast = useCallback(
        (session: LastSessionRecord) => {
            if (onContinueLast) {
                onContinueLast(session);
                return;
            }
            // 标记正在创建新会话，防止自动选择最近的已有会话
            useOpenCodeStore.getState().setIsCreatingNewChat(true);
            useOpenCodeStore.getState().setCurrentSessionId(null);
            postMessageToExtension({
                type: "startTeam",
                teamName: session.teamName,
                directory: session.directory ?? "",
                description: session.description,
            });
        },
        [onContinueLast],
    );

    // Make sure the session store starts hydrating as soon as the shell mounts.
    useEffect(() => {
        const { lastSession, hydrating, requestLoad } = useSessionStore.getState();
        if (hydrating && !lastSession) {
            requestLoad();
        }
    }, []);

    if (selectedPlugin) {
        return (
            <>
                <TeamDetail
                    plugin={selectedPlugin}
                    onBack={handleBack}
                    onLaunch={handleLaunch}
                    launching={launching}
                    launchError={launchError}
                />
                {activeSkill && (
                    <SkillForm
                        skill={activeSkill}
                        onClose={handleCloseSkillForm}
                        onInvoked={handleSkillInvoked}
                    />
                )}
            </>
        );
    }

    if (marketOpen) {
        return (
            <>
                <SkillMarket
                    onSelect={handleSelectSkillFromMarket}
                    onBack={handleCloseMarket}
                />
                {activeSkill && (
                    <SkillForm
                        skill={activeSkill}
                        onClose={handleCloseSkillForm}
                        onInvoked={handleSkillInvoked}
                    />
                )}
            </>
        );
    }

    return (
        <>
            <HomePage
                onSelectTeam={handleSelectTeam}
                onSelectSkill={handleSelectSkill}
                onContinueLast={handleContinueLast}
                onOpenMarket={handleOpenMarket}
            />
            {activeSkill && (
                <SkillForm
                    skill={activeSkill}
                    onClose={handleCloseSkillForm}
                    onInvoked={handleSkillInvoked}
                />
            )}
        </>
    );
};

export default HomeShell;
