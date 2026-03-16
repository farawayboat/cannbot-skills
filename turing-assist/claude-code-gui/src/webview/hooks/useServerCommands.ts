/**
 * useServerCommands Hook
 *
 * 使用 React Query 管理服务器命令列表的获取和缓存
 * 与现有 VS Code 消息机制集成
 *
 * @module webview/hooks/useServerCommands
 */

import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";

// ============================================================================
// Types
// ============================================================================

/**
 * 服务器命令类型（从 SDK 获取）
 */
export interface ServerCommand {
    name: string;
    description?: string;
    source: "command" | "mcp" | "skill";
}

interface UseServerCommandsOptions {
    /** 是否启用查询 */
    enabled?: boolean;
    /** 工作目录 */
    directory: string | null;
    /** 缓存时间（毫秒），默认 60 秒 */
    staleTime?: number;
}

interface UseServerCommandsResult {
    /** 命令列表 */
    commands: ServerCommand[];
    /** 是否正在加载 */
    isLoading: boolean;
    /** 错误信息 */
    error: string | null;
    /** 手动刷新 */
    refetch: () => void;
}

// ============================================================================
// Query Keys
// ============================================================================

export const queryKeys = {
    commands: (directory: string) => ["commands", directory] as const,
};

// ============================================================================
// Hook Implementation
// ============================================================================

/**
 * 服务器命令获取 Hook
 *
 * 使用 React Query 的 QueryClient 进行缓存管理
 * 与现有 VS Code 消息机制集成
 */
export function useServerCommands(
    options: UseServerCommandsOptions
): UseServerCommandsResult {
    const { enabled = true, directory, staleTime = 60_000 } = options;

    const queryClient = useQueryClient();
    const [commands, setCommands] = useState<ServerCommand[]>([]);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [lastFetchTime, setLastFetchTime] = useState(0);

    // 获取缓存键
    const cacheKey = queryKeys.commands(directory || "");

    // 检查缓存是否过期
    const isCacheStale = useCallback(() => {
        return Date.now() - lastFetchTime > staleTime;
    }, [lastFetchTime, staleTime]);

    // 发送请求到后端
    const fetchCommands = useCallback(() => {
        if (!directory || !enabled) return;

        // 检查 React Query 缓存
        const cachedData = queryClient.getQueryData<ServerCommand[]>(cacheKey);
        if (cachedData && cachedData.length > 0 && !isCacheStale()) {
            setCommands(cachedData);
            return;
        }

        setIsLoading(true);
        setError(null);

        (window as any).vscode?.postMessage({
            type: "opencode.getCommands",
        });
    }, [directory, enabled, queryClient, cacheKey, isCacheStale]);

    // 监听后端返回的命令列表
    useEffect(() => {
        const handler = (event: MessageEvent) => {
            const msg = event.data;
            if (msg?.type === "opencode.commands") {
                setIsLoading(false);
                if (msg.error) {
                    setError(msg.error);
                } else {
                    const serverCommands = (msg.commands || []).map((cmd: any) => ({
                        name: cmd.name,
                        description: cmd.description,
                        source: cmd.source || "command",
                    }));
                    setCommands(serverCommands);
                    setLastFetchTime(Date.now());
                    // 更新 React Query 缓存
                    queryClient.setQueryData(cacheKey, serverCommands);
                    setError(null);
                }
            }
        };

        window.addEventListener("message", handler);
        return () => window.removeEventListener("message", handler);
    }, [queryClient, cacheKey]);

    // 初始加载
    useEffect(() => {
        if (enabled && directory) {
            // 先尝试从缓存加载
            const cachedData = queryClient.getQueryData<ServerCommand[]>(cacheKey);
            if (cachedData && cachedData.length > 0) {
                setCommands(cachedData);
                // 如果缓存未过期，不重新请求
                if (!isCacheStale()) {
                    return;
                }
            }
            fetchCommands();
        }
    }, [enabled, directory, queryClient, cacheKey, fetchCommands, isCacheStale]);

    // 手动刷新
    const refetch = useCallback(() => {
        // 清除缓存
        queryClient.removeQueries({ queryKey: cacheKey });
        setLastFetchTime(0);
        fetchCommands();
    }, [queryClient, cacheKey, fetchCommands]);

    return {
        commands,
        isLoading,
        error,
        refetch,
    };
}

export default useServerCommands;
