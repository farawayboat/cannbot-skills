/**
 * Per-session 草稿 hook
 *
 * 参考 Palot use-draft.ts 实现：
 * - setDraft 使用 500ms 防抖，避免高频写入 localStorage
 * - clearDraft 立即清除
 * - 组件卸载时自动 flush 待处理草稿
 * - getDraft 为同步读取（非响应式 snapshot）
 */

import { useCallback, useEffect, useRef } from "react";

const DRAFT_PREFIX = "claude-code-gui-draft-";

function draftKey(sessionId: string): string {
    return `${DRAFT_PREFIX}${sessionId}`;
}

function getDraft(sessionId: string): string {
    if (typeof localStorage === "undefined") return "";
    try {
        return localStorage.getItem(draftKey(sessionId)) ?? "";
    } catch {
        return "";
    }
}

function setDraftRaw(sessionId: string, text: string): void {
    if (typeof localStorage === "undefined") return;
    try {
        if (text) {
            localStorage.setItem(draftKey(sessionId), text);
        } else {
            localStorage.removeItem(draftKey(sessionId));
        }
    } catch {
        // localStorage 满或不可用，静默失败
    }
}

function clearDraftRaw(sessionId: string): void {
    if (typeof localStorage === "undefined") return;
    try {
        localStorage.removeItem(draftKey(sessionId));
    } catch {
        // 静默失败
    }
}

export interface UseSessionDraftReturn {
    getDraft: (sessionId: string) => string;
    setDraft: (sessionId: string, text: string) => void;
    clearDraft: (sessionId: string) => void;
}

export function useSessionDraft(): UseSessionDraftReturn {
    const timerRef = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());
    const latestTextRef = useRef<Map<string, string | null>>(new Map());

    const flush = useCallback((sessionId: string) => {
        const timer = timerRef.current.get(sessionId);
        if (timer !== undefined) {
            clearTimeout(timer);
            timerRef.current.delete(sessionId);
        }
        const text = latestTextRef.current.get(sessionId);
        if (text !== undefined && text !== null) {
            latestTextRef.current.delete(sessionId);
            setDraftRaw(sessionId, text);
        }
    }, []);

    const setDraft = useCallback(
        (sessionId: string, text: string) => {
            latestTextRef.current.set(sessionId, text);
            const existing = timerRef.current.get(sessionId);
            if (existing !== undefined) {
                clearTimeout(existing);
            }
            const timer = setTimeout(() => flush(sessionId), 500);
            timerRef.current.set(sessionId, timer);
        },
        [flush],
    );

    const clearDraft = useCallback(
        (sessionId: string) => {
            const timer = timerRef.current.get(sessionId);
            if (timer !== undefined) {
                clearTimeout(timer);
                timerRef.current.delete(sessionId);
            }
            latestTextRef.current.delete(sessionId);
            clearDraftRaw(sessionId);
        },
        [],
    );

    // 卸载时 flush 所有待处理草稿
    useEffect(() => {
        return () => {
            const timers = timerRef.current;
            timerRef.current = new Map();
            for (const [sessionId, timer] of timers) {
                clearTimeout(timer);
                const text = latestTextRef.current.get(sessionId);
                if (text !== undefined && text !== null) {
                    latestTextRef.current.delete(sessionId);
                    setDraftRaw(sessionId, text);
                }
            }
            latestTextRef.current.clear();
        };
    }, []);

    return { getDraft, setDraft, clearDraft };
}
