/**
 * React Query Provider
 *
 * 为应用提供 React Query 的 QueryClient
 *
 * @module webview/providers/QueryClientProvider
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React, { useState } from "react";

// ============================================================================
// Query Client Configuration
// ============================================================================

/**
 * 创建 QueryClient 实例
 */
function createQueryClient(): QueryClient {
    return new QueryClient({
        defaultOptions: {
            queries: {
                // 默认缓存时间 60 秒
                staleTime: 60_000,
                // 缓存保留时间 5 分钟
                gcTime: 5 * 60_000,
                // 窗口聚焦时不自动重新获取
                refetchOnWindowFocus: false,
                // 重试次数
                retry: 1,
                // 重试延迟
                retryDelay: 1000,
            },
            mutations: {
                // 变更操作不重试
                retry: false,
            },
        },
    });
}

// ============================================================================
// Provider Component
// ============================================================================

interface QueryProviderProps {
    children: React.ReactNode;
}

/**
 * React Query Provider 组件
 */
export function QueryProvider({ children }: QueryProviderProps): React.ReactElement {
    // 使用 useState 确保 QueryClient 在组件生命周期内保持稳定
    const [queryClient] = useState(() => createQueryClient());

    return (
        <QueryClientProvider client={queryClient}>
            {children}
        </QueryClientProvider>
    );
}

export default QueryProvider;
