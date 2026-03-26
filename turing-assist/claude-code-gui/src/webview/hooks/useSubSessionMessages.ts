/**
 * @module hooks/useSubSessionMessages
 * @description 查询子会话消息的 hook（支持实时流式更新）
 *
 * 通过订阅 store 获取子会话消息的实时更新，用于 Agent 执行过程的流式输出
 */

import { useEffect, useMemo, useState } from "react";
import { useOpenCodeStore } from "../stores/opencodeStore";
import type { OpenCodeMessage } from "../../shared/types/session";

/**
 * 获取子会话消息的 hook（支持实时流式更新）
 *
 * @param sessionId 子会话 ID
 * @param parentSessionId 父会话 ID（用于注册子会话关系）
 * @returns { messages, isLoading, error }
 */
export function useSubSessionMessages(
    sessionId: string | null,
    parentSessionId?: string,
): {
    messages: OpenCodeMessage[];
    isLoading: boolean;
    error: string | null;
} {
    const [isLoading, setIsLoading] = useState(false);
    const [_error] = useState<string | null>(null);

    // 从 store 获取子会话消息
    const storeMessages = useOpenCodeStore((state) =>
        sessionId ? state.messages.get(sessionId) : undefined,
    );

    // 注册子会话（当有 parentSessionId 时）
    useEffect(() => {
        if (!sessionId || !parentSessionId) {
            return;
        }

        // 注册子会话关系
        const { registerSubSession, unregisterSubSession } = useOpenCodeStore.getState();
        registerSubSession(sessionId, parentSessionId);

        console.log("[useSubSessionMessages] 注册子会话:", { sessionId, parentSessionId });

        return () => {
            // 组件卸载时注销子会话
            unregisterSubSession(sessionId);
            console.log("[useSubSessionMessages] 注销子会话:", sessionId);
        };
    }, [sessionId, parentSessionId]);

    // 当有 sessionId 但 store 中没有消息时，标记为加载中
    useEffect(() => {
        if (sessionId && !storeMessages) {
            setIsLoading(true);
        } else {
            setIsLoading(false);
        }
    }, [sessionId, storeMessages]);

    // 使用 useMemo 优化性能，避免不必要的重新渲染
    const messages = useMemo(() => {
        return storeMessages || [];
    }, [storeMessages]);

    return {
        messages,
        isLoading,
        error: _error,
    };
}

/**
 * 清除子会话消息缓存（保留兼容性，但不再需要）
 */
export function clearSubSessionCache(_sessionId?: string): void {
    // 不再需要本地缓存，消息直接存储在 store 中
}
