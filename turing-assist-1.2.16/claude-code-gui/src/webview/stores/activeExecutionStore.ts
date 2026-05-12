/**
 * activeExecutionStore
 *
 * Tracks the currently executing mode (Ask / Agent / Team) plus, when a Team
 * is running, the team name and step progress. Driven by extension messages:
 *   - `activeModeChanged` { mode, team?, step?, totalSteps?, stepLabel? }
 *   - `teamStarted`       { teamName, displayName?, totalSteps? }
 *   - `teamProgress`      { step, totalSteps, stepLabel? }
 *   - `teamEnded`         {}
 *
 * The message listener auto-installs on first use. Backend signatures may be
 * tuned when `developer` finishes the extension side; this store treats
 * unknown fields gracefully.
 */

import { create } from "zustand";

import { useUIStore } from "@webview/stores/uiStore";
import { useSessionManagerStore } from "./sessionManagerStore";
import { SessionMode } from "../../shared/types/session";

export type ExecutionMode = "ask" | "agent" | "team";

export interface ActiveTeamInfo {
    teamName: string;
    displayName?: string;
    step?: number;
    totalSteps?: number;
    stepLabel?: string;
}

export interface ActiveExecutionState {
    mode: ExecutionMode;
    team: ActiveTeamInfo | null;
    updatedAt: number;
}

export interface ActiveExecutionActions {
    setMode: (mode: ExecutionMode) => void;
    setTeam: (team: ActiveTeamInfo | null) => void;
    updateTeamProgress: (update: Partial<ActiveTeamInfo>) => void;
    reset: () => void;
}

export type ActiveExecutionStore = ActiveExecutionState & ActiveExecutionActions;

const initialState: ActiveExecutionState = {
    mode: "ask",
    team: null,
    updatedAt: 0,
};

export const useActiveExecutionStore = create<ActiveExecutionStore>((set) => ({
    ...initialState,
    setMode: (mode) => set({ mode, updatedAt: Date.now() }),
    setTeam: (team) =>
        set({
            team,
            mode: team ? "team" : "ask",
            updatedAt: Date.now(),
        }),
    updateTeamProgress: (update) =>
        set((s) => ({
            team: s.team ? { ...s.team, ...update } : null,
            updatedAt: Date.now(),
        })),
    reset: () => set({ ...initialState, updatedAt: Date.now() }),
}));

let listenerInstalled = false;

export function ensureActiveExecutionListener(): void {
    if (listenerInstalled || typeof window === "undefined") {
        return;
    }
    listenerInstalled = true;

    window.addEventListener("message", (event: MessageEvent) => {
        const msg = event.data;
        if (!msg || typeof msg !== "object" || typeof msg.type !== "string") {
            return;
        }
        const store = useActiveExecutionStore.getState();

        switch (msg.type) {
            case "activeModeChanged": {
                if (typeof msg.mode === "string") {
                    if (msg.mode === "team" && msg.team) {
                        store.setTeam(msg.team as ActiveTeamInfo);
                    } else if (msg.mode === "ask" || msg.mode === "agent") {
                        store.setMode(msg.mode);
                        store.setTeam(null);
                    }
                    // 同步 sessionManager 的模式，确保 Header.isOpenCodeMode 正确
                    useSessionManagerStore.getState().setModeSilently(SessionMode.OPENCODE);
                }
                break;
            }
            case "teamStarted": {
                // New contract: flat structure with an `ok` discriminator.
                //   ok=true  → { teamName, displayName?, step?, totalSteps?, stepLabel?, teamDir?, sessionId }
                //   ok=false → { teamName?, error }
                // On failure we reset the team (the optimistic switch set by
                // HomeShell must be reverted so ModeTag doesn't lie).
                if (msg.ok === false) {
                    store.setTeam(null);
                    break;
                }
                if (typeof msg.teamName === "string") {
                    store.setTeam({
                        teamName: msg.teamName,
                        displayName: msg.displayName,
                        step: msg.step ?? 1,
                        totalSteps: msg.totalSteps,
                        stepLabel: msg.stepLabel,
                    });
                }
                break;
            }
            case "teamProgress": {
                // Backend derives progress from todo events and may omit
                // totalSteps / stepLabel on some pushes. Preserve prior values
                // when a field is absent so the ProgressBar doesn't lose its
                // denominator between ticks.
                //
                // For `source: "todo"` the step is a best-effort count over
                // completed todos and can rebound (e.g. a todo gets re-opened).
                // Clamp it to be monotonic so the UI doesn't jitter backward;
                // "explicit" pushes are authoritative and may legitimately
                // decrease (workflow restart, phase rewind).
                const update: Partial<ActiveTeamInfo> = {};
                if (typeof msg.step === "number") {
                    const incoming = msg.step;
                    const prevStep = store.team?.step;
                    if (
                        msg.source === "todo" &&
                        typeof prevStep === "number" &&
                        prevStep > incoming
                    ) {
                        update.step = prevStep;
                    } else {
                        update.step = incoming;
                    }
                }
                if (typeof msg.totalSteps === "number") update.totalSteps = msg.totalSteps;
                if (typeof msg.stepLabel === "string") update.stepLabel = msg.stepLabel;
                if (Object.keys(update).length > 0) {
                    store.updateTeamProgress(update);
                }
                break;
            }
            case "teamEnded": {
                // ok=false → 3s error toast to surface the reason briefly
                // instead of the default 10s error timeout).
                // ok=true  → no toast; the ProgressBar unmount is the success
                // feedback.
                const prevTeam = store.team;
                if (msg.ok === false) {
                    const teamLabel =
                        prevTeam?.displayName ||
                        prevTeam?.teamName ||
                        (typeof msg.teamName === "string" ? msg.teamName : "Team");
                    const reason = typeof msg.reason === "string" ? msg.reason : "";
                    useUIStore.getState().addNotification({
                        type: "error",
                        title: `Team "${teamLabel}" 已停止${reason ? ` (${reason})` : ""}`,
                        timeout: 3000,
                    });
                }
                store.setTeam(null);
                break;
            }
        }
    });
}
