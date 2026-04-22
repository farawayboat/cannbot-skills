/**
 * Marketplace hooks
 *
 * Thin wrappers around `useMarketplaceStore` that also trigger lazy loads when
 * inputs change. They install the extension message listener on first use.
 */

import { useEffect, useRef, useState } from "react";
import {
    ensureMarketplaceListener,
    useMarketplaceStore,
} from "../stores/marketplaceStore";
import { postMessageToExtension } from "./useVSCode";
import type {
    CategoryDef,
    MarketplaceIndex,
    PluginIndex,
    SkillForm,
    SkillIndex,
    SkillMeta,
    TeamDetail,
} from "../../shared/types/marketplace";

// Stable empty-array sentinels. Using `?? []` inline creates a new array
// reference on every call, which causes useMemo/useEffect deps to see a
// "changed" value every render and can trigger React error #185 via
// useLayoutEffect → setState loops in consumers (e.g. CategoryTabs).
const EMPTY_CATEGORIES: CategoryDef[] = [];
const EMPTY_PLUGINS: PluginIndex[] = [];
const EMPTY_SKILLS: SkillIndex[] = [];

export interface UseMarketplaceReturn {
    index: MarketplaceIndex | null;
    categories: CategoryDef[];
    plugins: PluginIndex[];
    skills: SkillIndex[];
    loading: boolean;
    error: string | null;
    reload: () => void;
}

export function useMarketplace(): UseMarketplaceReturn {
    const index = useMarketplaceStore((s) => s.index);
    const loading = useMarketplaceStore((s) => s.loading);
    const error = useMarketplaceStore((s) => s.error);
    const loadIndex = useMarketplaceStore((s) => s.loadIndex);
    const invalidateAll = useMarketplaceStore((s) => s.invalidateAll);
    const retryMarketplace = useMarketplaceStore((s) => s.retryMarketplace);

    useEffect(() => {
        ensureMarketplaceListener();
        // Guard: skip auto-load when an error is already present so we don't
        // spin into an infinite loop when marketplace.json is missing or
        // malformed. The user must call reload() explicitly to retry.
        if (!index && !loading && !error) {
            loadIndex();
        }
    }, [index, loading, loadIndex, error]);

    return {
        index,
        categories: index?.categories ?? EMPTY_CATEGORIES,
        plugins: index?.plugins ?? EMPTY_PLUGINS,
        skills: index?.skills ?? EMPTY_SKILLS,
        loading,
        error,
        // On error we go through `retryMarketplace` so the extension re-reads
        // sources from disk (picks up edits to marketplace.json). On cold reloads
        // (no error) we just hit the existing loader.
        reload: () => {
            if (error) {
                retryMarketplace();
                return;
            }
            invalidateAll();
            loadIndex();
        },
    };
}

export interface UseTeamDetailReturn {
    detail: TeamDetail | null;
    loading: boolean;
    error: string | null;
}

export function useTeamDetail(teamName: string | null): UseTeamDetailReturn {
    const detail = useMarketplaceStore((s) =>
        teamName ? s.teamDetails[teamName] ?? null : null,
    );
    const hasKey = useMarketplaceStore((s) =>
        teamName ? teamName in s.teamDetails : false,
    );
    const loading = useMarketplaceStore((s) =>
        teamName ? Boolean(s.loadingTeams[teamName]) : false,
    );
    const error = useMarketplaceStore((s) => s.error);
    const loadTeamDetail = useMarketplaceStore((s) => s.loadTeamDetail);

    useEffect(() => {
        ensureMarketplaceListener();
        if (teamName && !hasKey && !loading) {
            loadTeamDetail(teamName);
        }
    }, [teamName, hasKey, loading, loadTeamDetail]);

    return { detail, loading, error };
}

export interface UseSkillFormReturn {
    form: SkillForm | null;
    loading: boolean;
    error: string | null;
    hasForm: boolean;
}

export function useSkillForm(skillName: string | null): UseSkillFormReturn {
    const form = useMarketplaceStore((s) =>
        skillName ? s.skillForms[skillName] ?? null : null,
    );
    const hasKey = useMarketplaceStore((s) =>
        skillName ? skillName in s.skillForms : false,
    );
    const loading = useMarketplaceStore((s) =>
        skillName ? Boolean(s.loadingSkills[skillName]) : false,
    );
    const error = useMarketplaceStore((s) => s.error);
    const loadSkillForm = useMarketplaceStore((s) => s.loadSkillForm);

    useEffect(() => {
        ensureMarketplaceListener();
        if (skillName && !hasKey && !loading) {
            loadSkillForm(skillName);
        }
    }, [skillName, hasKey, loading, loadSkillForm]);

    return {
        form,
        loading,
        // hasForm is true only when loaded AND non-null
        hasForm: hasKey && form !== null,
        error,
    };
}

export interface UseSkillMetaReturn {
    meta: SkillMeta | null;
    loading: boolean;
}

/**
 * Fetch SKILL.md frontmatter (title/description/icon) for a Skill that has
 * no FORM.json. The result is best-effort: if the extension never replies or
 * returns `data: null`, the caller should fall back to marketplace index
 * fields. Correlated by `requestId` so a rapid skill-switch doesn't clobber
 * the pending request.
 */
export function useSkillMeta(skillName: string | null): UseSkillMetaReturn {
    const [meta, setMeta] = useState<SkillMeta | null>(null);
    const [loading, setLoading] = useState(false);
    const currentRequestId = useRef<string | null>(null);

    useEffect(() => {
        if (!skillName) {
            setMeta(null);
            setLoading(false);
            return;
        }

        const requestId = `skill-meta-${skillName}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
        currentRequestId.current = requestId;
        setMeta(null);
        setLoading(true);

        const onMessage = (event: MessageEvent) => {
            const msg = event.data;
            if (!msg || typeof msg !== "object" || msg.type !== "skillMeta") return;
            if (msg.requestId !== requestId) return;
            if (currentRequestId.current !== requestId) return;
            setMeta((msg.data ?? null) as SkillMeta | null);
            setLoading(false);
        };
        window.addEventListener("message", onMessage);
        postMessageToExtension({ type: "getSkillMeta", requestId, skillName });

        return () => {
            window.removeEventListener("message", onMessage);
            if (currentRequestId.current === requestId) {
                currentRequestId.current = null;
            }
        };
    }, [skillName]);

    return { meta, loading };
}
