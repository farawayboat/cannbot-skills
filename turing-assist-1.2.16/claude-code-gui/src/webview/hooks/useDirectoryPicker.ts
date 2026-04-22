/**
 * useDirectoryPicker
 *
 * Wraps the extension's directory picker with a localStorage-backed recent list.
 * `pickDirectory` opens the native VS Code `showOpenDialog`; `scanCandidates`
 * returns workspace directories that look like operator folders.
 */

import { useCallback, useEffect, useState } from "react";
import {
    ensureMarketplaceListener,
    useMarketplaceStore,
} from "../stores/marketplaceStore";

const STORAGE_KEY = "cannbot.directoryPicker.lastUsed";
const MAX_RECENT = 10;

function readRecent(): string[] {
    if (typeof window === "undefined") {
        return [];
    }
    try {
        const raw = window.localStorage.getItem(STORAGE_KEY);
        if (!raw) {
            return [];
        }
        const parsed = JSON.parse(raw);
        return Array.isArray(parsed) ? parsed.filter((p): p is string => typeof p === "string") : [];
    } catch {
        return [];
    }
}

function writeRecent(paths: string[]): void {
    if (typeof window === "undefined") {
        return;
    }
    try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(paths.slice(0, MAX_RECENT)));
    } catch {
        // ignore quota / serialization errors
    }
}

export interface UseDirectoryPickerReturn {
    /** Open the native OS directory picker and return the selected path (empty string if cancelled). */
    pickDirectory: () => Promise<string>;
    /** Scan the workspace for candidate operator directories. */
    scanCandidates: (glob?: string[]) => Promise<string[]>;
    /** Recently picked directories (persisted to localStorage). */
    lastUsed: string[];
    /** Remove an entry from the recent list. */
    forgetRecent: (path: string) => void;
}

export function useDirectoryPicker(): UseDirectoryPickerReturn {
    const [lastUsed, setLastUsed] = useState<string[]>(() => readRecent());
    const pickDirectoryAction = useMarketplaceStore((s) => s.pickDirectory);

    useEffect(() => {
        ensureMarketplaceListener();
    }, []);

    const remember = useCallback((path: string) => {
        if (!path) {
            return;
        }
        setLastUsed((prev) => {
            const deduped = [path, ...prev.filter((p) => p !== path)].slice(0, MAX_RECENT);
            writeRecent(deduped);
            return deduped;
        });
    }, []);

    const pickDirectory = useCallback(async (): Promise<string> => {
        const paths = await pickDirectoryAction();
        const picked = paths[0] ?? "";
        if (picked) {
            remember(picked);
        }
        return picked;
    }, [pickDirectoryAction, remember]);

    const scanCandidates = useCallback(
        async (glob?: string[]): Promise<string[]> => {
            const paths = await pickDirectoryAction({ candidates: true, glob });
            return paths;
        },
        [pickDirectoryAction],
    );

    const forgetRecent = useCallback((path: string) => {
        setLastUsed((prev) => {
            const filtered = prev.filter((p) => p !== path);
            writeRecent(filtered);
            return filtered;
        });
    }, []);

    return { pickDirectory, scanCandidates, lastUsed, forgetRecent };
}
