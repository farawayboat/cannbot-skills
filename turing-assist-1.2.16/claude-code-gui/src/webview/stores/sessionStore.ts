/**
 * sessionStore
 *
 * Holds the "continue last" records surfaced on the home page. Source of truth
 * is the extension's workspaceState; the store only mirrors what the extension
 * pushes via `lastSessionLoaded` (on boot + on explicit `getLastSession`) and
 * via `teamStarted` / `skillInvoked` replies.
 *
 * Do NOT read/write localStorage here — that would create a second source of
 * truth and drift against workspaceState on reload.
 */

import { create } from "zustand";
import { postMessageToExtension } from "../hooks/useVSCode";
import type {
    LastSessionRecord,
    LastSkillRecord,
} from "../../shared/types/marketplace";

export interface SessionState {
    lastSession: LastSessionRecord | null;
    lastSkill: LastSkillRecord | null;
    /** True until the first `lastSessionLoaded` reply arrives. */
    hydrating: boolean;
    error: string | null;
}

export interface SessionActions {
    requestLoad: () => void;
    clear: (scope?: "team" | "skill" | "all") => void;
    _onLastSessionLoaded: (
        lastSession: LastSessionRecord | null,
        lastSkill: LastSkillRecord | null,
        error?: string,
    ) => void;
    _setLastSession: (record: LastSessionRecord | null) => void;
    _setLastSkill: (record: LastSkillRecord | null) => void;
}

export type SessionStore = SessionState & SessionActions;

const initialState: SessionState = {
    lastSession: null,
    lastSkill: null,
    hydrating: true,
    error: null,
};

export const useSessionStore = create<SessionStore>((set) => ({
    ...initialState,

    requestLoad: () => {
        postMessageToExtension({ type: "getLastSession" });
    },

    clear: (scope = "all") => {
        postMessageToExtension({ type: "clearLastSession", scope });
        set((s) => ({
            lastSession: scope === "skill" ? s.lastSession : null,
            lastSkill: scope === "team" ? s.lastSkill : null,
        }));
    },

    _onLastSessionLoaded: (lastSession, lastSkill, error) =>
        set({
            lastSession,
            lastSkill,
            hydrating: false,
            error: error ?? null,
        }),

    _setLastSession: (record) => set({ lastSession: record }),
    _setLastSkill: (record) => set({ lastSkill: record }),
}));

let listenerInstalled = false;

export function ensureSessionListener(): void {
    if (listenerInstalled || typeof window === "undefined") {
        return;
    }
    listenerInstalled = true;

    window.addEventListener("message", (event: MessageEvent) => {
        const msg = event.data;
        if (!msg || typeof msg !== "object" || typeof msg.type !== "string") {
            return;
        }
        const store = useSessionStore.getState();
        switch (msg.type) {
            case "lastSessionLoaded":
                store._onLastSessionLoaded(
                    msg.lastSession ?? null,
                    msg.lastSkill ?? null,
                    msg.error,
                );
                break;
            case "teamStarted":
                if (msg.ok && msg.lastSession) {
                    store._setLastSession(msg.lastSession as LastSessionRecord);
                }
                break;
            case "skillInvoked":
                if (msg.ok && msg.lastSkill) {
                    store._setLastSkill(msg.lastSkill as LastSkillRecord);
                }
                break;
            default:
                break;
        }
    });
}
