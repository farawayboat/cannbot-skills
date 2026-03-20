/**
 * useOpenCodeSkills Hook
 *
 * 封装 OpenCode Skills 获取和缓存逻辑
 * 提供 30 秒缓存和手动刷新功能
 *
 * @module webview/hooks/useOpenCodeSkills
 */

import { useCallback, useEffect, useRef, useState } from "react";
import type { Skill } from "@shared/types/slash-commands";

// ============================================================================
// Types
// ============================================================================

interface UseOpenCodeSkillsOptions {
    /** 是否启用自动获取 */
    enabled?: boolean;
    /** 缓存时间（毫秒），默认 30 秒 */
    staleTime?: number;
}

interface UseOpenCodeSkillsResult {
    /** skills 列表 */
    skills: Skill[];
    /** 是否正在加载 */
    isLoading: boolean;
    /** 错误信息 */
    error: string | null;
    /** 手动刷新 */
    refetch: () => void;
}

// ============================================================================
// Hook Implementation
// ============================================================================

/**
 * OpenCode Skills 获取 Hook
 *
 * @param options 配置选项
 * @returns skills 列表和操作方法
 */
export function useOpenCodeSkills(
    options: UseOpenCodeSkillsOptions = {}
): UseOpenCodeSkillsResult {
    const { enabled = true, staleTime = 30_000 } = options;

    const [skills, setSkills] = useState<Skill[]>([]);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    // 使用 ref 追踪上次获取时间和请求状态
    const lastFetchTimeRef = useRef<number>(0);
    const fetchInProgressRef = useRef(false);
    const mountedRef = useRef(true);

    // 发送获取请求的函数
    const fetchSkills = useCallback(() => {
        if (fetchInProgressRef.current) {
            console.log("[useOpenCodeSkills] fetchSkills: already in progress, skipping");
            return;
        }

        console.log("[useOpenCodeSkills] fetchSkills: sending opencode.getSkills message");
        fetchInProgressRef.current = true;
        setIsLoading(true);
        setError(null);

        // 发送消息到后端获取 skills
        (window as any).vscode?.postMessage({
            type: "opencode.getSkills",
        });
    }, []);

    // 强制刷新（立即触发获取）
    const refetch = useCallback(() => {
        console.log("[useOpenCodeSkills] refetch called, triggering immediate fetch");
        lastFetchTimeRef.current = 0;
        fetchSkills();
    }, [fetchSkills]);

    // 请求获取 skills（带缓存检查）
    useEffect(() => {
        if (!enabled) return;

        const checkAndFetch = () => {
            const now = Date.now();
            const shouldFetch = now - lastFetchTimeRef.current > staleTime;

            console.log("[useOpenCodeSkills] checkAndFetch:", {
                shouldFetch,
                fetchInProgress: fetchInProgressRef.current,
                timeSinceLastFetch: now - lastFetchTimeRef.current,
                staleTime,
            });

            if (shouldFetch && !fetchInProgressRef.current) {
                fetchSkills();
            }
        };

        // 立即检查
        checkAndFetch();

        // 设置定时器定期检查（每秒检查一次是否需要刷新）
        const intervalId = setInterval(checkAndFetch, 1000);

        return () => {
            clearInterval(intervalId);
        };
    }, [enabled, staleTime, fetchSkills]);

    // 监听后端返回的 skills
    useEffect(() => {
        mountedRef.current = true;

        const handler = (event: MessageEvent) => {
            const msg = event.data;
            if (msg?.type === "opencode.skills") {
                if (!mountedRef.current) return;

                console.log("[useOpenCodeSkills] Received skills:", msg.skills?.length || 0);
                fetchInProgressRef.current = false;
                setIsLoading(false);

                if (msg.error) {
                    setError(msg.error);
                } else {
                    setSkills(msg.skills || []);
                    lastFetchTimeRef.current = Date.now();
                    setError(null);
                }
            }
        };

        window.addEventListener("message", handler);
        return () => {
            mountedRef.current = false;
            window.removeEventListener("message", handler);
        };
    }, []);

    return { skills, isLoading, error, refetch };
}

export default useOpenCodeSkills;
