/**
 * useOpenCodeSkills Hook
 *
 * 封装 OpenCode Skills 获取逻辑，使用 @tanstack/react-query
 * 提供 30 秒缓存和手动刷新功能
 *
 * @module webview/hooks/useOpenCodeSkills
 */

import { useQuery } from "@tanstack/react-query";
import { useCallback, useRef } from "react";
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
    /** 是否正在加载（首次） */
    isLoading: boolean;
    /** 是否正在重新获取（后台刷新） */
    isRefetching: boolean;
    /** 错误信息 */
    error: string | null;
    /** 手动刷新 */
    refetch: () => void;
}

// ============================================================================
// Message Promise Manager
// ============================================================================

/**
 * 管理消息请求的 Promise resolve/reject
 * 使用单例模式确保全局只有一个管理器
 */
class SkillsMessageManager {
    private static instance: SkillsMessageManager;
    private resolveRef: ((value: Skill[]) => void) | null = null;
    private rejectRef: ((error: Error) => void) | null = null;
    private listenerAttached = false;

    private constructor() {
        this.setupListener();
    }

    static getInstance(): SkillsMessageManager {
        if (!SkillsMessageManager.instance) {
            SkillsMessageManager.instance = new SkillsMessageManager();
        }
        return SkillsMessageManager.instance;
    }

    private setupListener(): void {
        if (this.listenerAttached || typeof window === "undefined") {
            return;
        }

        const handler = (event: MessageEvent) => {
            const msg = event.data;
            if (msg?.type === "opencode.skills") {
                if (msg.error) {
                    this.rejectRef?.(new Error(msg.error));
                } else {
                    this.resolveRef?.(msg.skills || []);
                }
                this.resolveRef = null;
                this.rejectRef = null;
            }
        };

        window.addEventListener("message", handler);
        this.listenerAttached = true;
    }

    /**
     * 创建一个新的 Promise 并返回其 resolve/reject
     * 同时发送消息请求 skills
     */
    createRequest(): {
        promise: Promise<Skill[]>;
        send: () => void;
    } {
        const promise = new Promise<Skill[]>((resolve, reject) => {
            this.resolveRef = resolve;
            this.rejectRef = reject;
        });

        const send = () => {
            console.log("[useOpenCodeSkills] Sending opencode.getSkills message");
            (window as any).vscode?.postMessage({
                type: "opencode.getSkills",
            });
        };

        return { promise, send };
    }

    /**
     * 清理当前的 Promise（用于取消请求）
     */
    cleanup(): void {
        this.resolveRef = null;
        this.rejectRef = null;
    }
}

// ============================================================================
// Hook Implementation
// ============================================================================

/**
 * OpenCode Skills 获取 Hook
 *
 * 使用 react-query 管理缓存和状态
 *
 * @param options 配置选项
 * @returns skills 列表和操作方法
 */
export function useOpenCodeSkills(
    options: UseOpenCodeSkillsOptions = {}
): UseOpenCodeSkillsResult {
    const { enabled = true, staleTime = 30_000 } = options;

    // 使用 ref 存储 message manager 单例
    const managerRef = useRef<SkillsMessageManager | null>(null);
    if (!managerRef.current) {
        managerRef.current = SkillsMessageManager.getInstance();
    }

    const { data, isLoading, isRefetching, error, refetch } = useQuery({
        queryKey: ["opencode", "skills"],
        queryFn: async () => {
            const manager = managerRef.current!;
            const { promise, send } = manager.createRequest();

            // 发送消息请求
            send();

            // 等待响应，设置超时
            const timeout = 30_000;
            const result = await Promise.race([
                promise,
                new Promise<Skill[]>((_, reject) =>
                    setTimeout(() => reject(new Error("请求超时")), timeout)
                ),
            ]);

            console.log("[useOpenCodeSkills] Received skills:", result.length);
            return result;
        },
        enabled,
        staleTime,
        gcTime: 5 * 60 * 1000, // 缓存保留 5 分钟
        retry: 1,
        retryDelay: 1000,
        refetchOnWindowFocus: false,
    });

    // 包装 refetch 以便清理旧请求
    const handleRefetch = useCallback(() => {
        console.log("[useOpenCodeSkills] Manual refetch triggered");
        managerRef.current?.cleanup();
        refetch();
    }, [refetch]);

    return {
        skills: data ?? [],
        isLoading,
        isRefetching,
        error: error?.message ?? null,
        refetch: handleRefetch,
    };
}

export default useOpenCodeSkills;
