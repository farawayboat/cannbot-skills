/**
 * Marketplace Store
 *
 * Holds the CANNBot Team/Skill marketplace index plus lazily loaded Team detail
 * (plugin.json) and Skill form (FORM.json) responses from the extension.
 *
 * Invariant: null in `teamDetails` / `skillForms` means "loaded, but extension
 * returned no data" (degraded). Missing key means "not yet requested".
 */

import { create } from "zustand";
import { postMessageToExtension } from "../hooks/useVSCode";
import type {
    MarketplaceIndex,
    PickDirectoryOptions,
    SkillForm,
    TeamDetail,
} from "../../shared/types/marketplace";

interface PendingDirectoryRequest {
    resolve: (paths: string[]) => void;
    reject: (reason: Error) => void;
}

export interface MarketplaceState {
    index: MarketplaceIndex | null;
    teamDetails: Record<string, TeamDetail | null>;
    skillForms: Record<string, SkillForm | null>;
    loading: boolean;
    loadingTeams: Record<string, boolean>;
    loadingSkills: Record<string, boolean>;
    error: string | null;
    /** Correlation id -> pending pick handlers (in-memory only) */
    _pendingDirectoryPicks: Map<string, PendingDirectoryRequest>;
}

export interface MarketplaceActions {
    loadIndex: () => void;
    loadTeamDetail: (teamName: string) => void;
    loadSkillForm: (skillName: string) => void;
    pickDirectory: (options?: PickDirectoryOptions) => Promise<string[]>;
    invalidateAll: () => void;
    /**
     * Ask the extension to reload marketplace index from disk. Preferred over
     * `loadIndex` when the failure is on the extension side (config parse error,
     * missing file) — the extension re-reads sources before echoing
     * `marketplaceLoaded`.
     */
    retryMarketplace: () => void;
    // Handlers invoked by message listener
    _onMarketplaceLoaded: (index: MarketplaceIndex | null, error?: string) => void;
    _onMarketplaceError: (code: string | undefined, message: string) => void;
    _onTeamDetailLoaded: (
        teamName: string | null,
        detail: TeamDetail | null,
        error?: string,
    ) => void;
    _onSkillFormLoaded: (
        skillName: string | null,
        form: SkillForm | null,
        error?: string,
    ) => void;
    _onDirectoryPicked: (requestId: string, paths: string[], error?: string) => void;
}

export type MarketplaceStore = MarketplaceState & MarketplaceActions;

const initialState: MarketplaceState = {
    index: null,
    teamDetails: {},
    skillForms: {},
    loading: false,
    loadingTeams: {},
    loadingSkills: {},
    error: null,
    _pendingDirectoryPicks: new Map(),
};

export const useMarketplaceStore = create<MarketplaceStore>((set, get) => ({
    ...initialState,

    loadIndex: () => {
        const state = get();
        if (state.loading) {
            return;
        }
        set({ loading: true, error: null });
        postMessageToExtension({ type: "getMarketplace" });
    },

    loadTeamDetail: (teamName: string) => {
        const state = get();
        if (state.loadingTeams[teamName] || teamName in state.teamDetails) {
            return;
        }
        set((s) => ({
            loadingTeams: { ...s.loadingTeams, [teamName]: true },
        }));
        postMessageToExtension({ type: "getTeamDetail", teamName });
    },

    loadSkillForm: (skillName: string) => {
        const state = get();
        if (state.loadingSkills[skillName] || skillName in state.skillForms) {
            return;
        }
        set((s) => ({
            loadingSkills: { ...s.loadingSkills, [skillName]: true },
        }));
        postMessageToExtension({ type: "getSkillForm", skillName });
    },

    pickDirectory: (options?: PickDirectoryOptions) => {
        const requestId =
            typeof crypto !== "undefined" && "randomUUID" in crypto
                ? crypto.randomUUID()
                : `dir-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
        return new Promise<string[]>((resolve, reject) => {
            const map = get()._pendingDirectoryPicks;
            map.set(requestId, { resolve, reject });
            postMessageToExtension({
                type: "pickDirectory",
                requestId,
                options,
            });
        });
    },

    invalidateAll: () => {
        // Preserve in-flight pick promises; only drop data caches.
        set((s) => ({
            index: null,
            teamDetails: {},
            skillForms: {},
            loadingTeams: {},
            loadingSkills: {},
            loading: false,
            error: null,
            _pendingDirectoryPicks: s._pendingDirectoryPicks,
        }));
    },

    retryMarketplace: () => {
        set({ loading: true, error: null });
        postMessageToExtension({ type: "retryMarketplace" });
    },

    _onMarketplaceLoaded: (index, error) => {
        set({ index, loading: false, error: error ?? null });
    },

    _onMarketplaceError: (_code, message) => {
        set({ loading: false, error: message });
    },

    _onTeamDetailLoaded: (teamName, detail, error) => {
        if (!teamName) {
            return;
        }
        set((s) => ({
            teamDetails: { ...s.teamDetails, [teamName]: detail },
            loadingTeams: { ...s.loadingTeams, [teamName]: false },
            error: error ?? s.error,
        }));
    },

    _onSkillFormLoaded: (skillName, form, error) => {
        if (!skillName) {
            return;
        }
        set((s) => ({
            skillForms: { ...s.skillForms, [skillName]: form },
            loadingSkills: { ...s.loadingSkills, [skillName]: false },
            error: error ?? s.error,
        }));
    },

    _onDirectoryPicked: (requestId, paths, error) => {
        const map = get()._pendingDirectoryPicks;
        const pending = map.get(requestId);
        if (!pending) {
            return;
        }
        map.delete(requestId);
        if (error) {
            pending.reject(new Error(error));
        } else {
            pending.resolve(paths);
        }
    },
}));

// ============================================================================
// Global message listener: connects extension -> store
// ============================================================================

let listenerInstalled = false;

export function ensureMarketplaceListener(): void {
    if (listenerInstalled || typeof window === "undefined") {
        return;
    }
    listenerInstalled = true;

    window.addEventListener("message", (event: MessageEvent) => {
        const msg = event.data;
        if (!msg || typeof msg !== "object" || typeof msg.type !== "string") {
            return;
        }
        const store = useMarketplaceStore.getState();
        switch (msg.type) {
            case "marketplaceLoaded":
                store._onMarketplaceLoaded(msg.index ?? null, msg.error);
                break;
            case "marketplaceError":
                store._onMarketplaceError(
                    typeof msg.code === "string" ? msg.code : undefined,
                    typeof msg.message === "string" && msg.message.length > 0
                        ? msg.message
                        : "marketplace 加载失败",
                );
                break;
            case "teamDetailLoaded":
                store._onTeamDetailLoaded(msg.teamName ?? null, msg.detail ?? null, msg.error);
                break;
            case "skillFormLoaded":
                store._onSkillFormLoaded(msg.skillName ?? null, msg.form ?? null, msg.error);
                break;
            case "directoryPicked":
                store._onDirectoryPicked(msg.requestId ?? "", msg.paths ?? [], msg.error);
                break;
            case "marketplaceInvalidated":
                store.invalidateAll();
                break;
            default:
                break;
        }
    });
}

// ============================================================================
// Selectors
// ============================================================================

export const selectMarketplaceIndex = (s: MarketplaceStore) => s.index;
export const selectCategories = (s: MarketplaceStore) => s.index?.categories ?? [];
export const selectPlugins = (s: MarketplaceStore) => s.index?.plugins ?? [];
export const selectSkills = (s: MarketplaceStore) => s.index?.skills ?? [];
