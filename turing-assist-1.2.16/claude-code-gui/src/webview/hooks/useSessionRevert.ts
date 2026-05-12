/**
 * useSessionRevert Hook
 *
 * 处理会话撤销/重做逻辑的 hook
 * 参考 palot 项目的 use-commands.ts 实现
 *
 * @module hooks/useSessionRevert
 */

import { useCallback, useMemo } from "react";
import { useShallow } from "zustand/react/shallow";
import { useOpenCodeStore } from "../stores/opencodeStore";
import type { OpenCodeMessage, OpenCodeTextPart, OpenCodeRevertInfo } from "../../shared/types/session";

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 找到要撤销到的目标消息
 * 返回最后的用户消息 ID（在 revertMessageId 之前）
 */
function findUndoTarget(
    messages: OpenCodeMessage[],
    revertMessageId?: string
): string | null {
    if (!messages || messages.length === 0) return null;

    let lastUserMsgId: string | null = null;
    for (let i = messages.length - 1; i >= 0; i--) {
        const msg = messages[i];
        if (msg.role !== "user") continue;
        // 如果有 revert 状态，跳过 revert 点之后的消息
        if (revertMessageId && msg.id >= revertMessageId) continue;
        lastUserMsgId = msg.id;
        break;
    }
    return lastUserMsgId;
}

/**
 * 找到要重做的目标消息
 * 返回 revert 点之后的第一个用户消息 ID
 */
function findRedoTarget(
    messages: OpenCodeMessage[],
    revertMessageId: string
): string | null {
    if (!messages) return null;

    let foundRevertPoint = false;
    for (const msg of messages) {
        if (msg.id === revertMessageId) {
            foundRevertPoint = true;
            continue;
        }
        if (foundRevertPoint && msg.role === "user") {
            return msg.id;
        }
    }
    return null;
}

/**
 * 获取用户消息的文本内容
 */
function getUserMessageText(message: OpenCodeMessage): string {
    if (!message.parts) return "";
    return message.parts
        .filter((p): p is OpenCodeTextPart => p.type === "text")
        .map((p) => p.text)
        .join("\n");
}

// ============================================================================
// Types
// ============================================================================

export interface UseSessionRevertResult {
    /** 是否处于撤销状态 */
    isReverted: boolean;
    /** 撤销信息 */
    revertInfo: OpenCodeRevertInfo | undefined;
    /** 是否可以撤销 */
    canUndo: boolean;
    /** 是否可以重做 */
    canRedo: boolean;
    /** 执行撤销，返回被撤销的用户消息文本 */
    undo: () => Promise<string | undefined>;
    /** 执行重做 */
    redo: () => Promise<void>;
    /** 撤销到指定消息 */
    revertToMessage: (messageId: string) => Promise<void>;
    /** 设置 revert 状态 */
    setRevertInfo: (sessionId: string, revertInfo: OpenCodeRevertInfo | undefined) => void;
}

// ============================================================================
// Hook Implementation
// ============================================================================

export function useSessionRevert(
    sessionId: string | null
): UseSessionRevertResult {
    // Per-session 订阅：仅本 session 数据变更时重渲染，不因其他 session 的消息/状态变化触发
    const session = useOpenCodeStore(
        useShallow((state) => {
            if (!sessionId) return null;
            return state.sessions.get(sessionId) ?? null;
        }),
    );
    const messages = useOpenCodeStore(
        useShallow((state) => {
            if (!sessionId) return [] as OpenCodeMessage[];
            return state.messages.get(sessionId) ?? ([] as OpenCodeMessage[]);
        }),
    );
    const updateSession = useOpenCodeStore((state) => state.updateSession);

    const revertInfo = session?.revert;

    // 判断是否可以撤销
    const canUndo = useMemo(() => {
        if (!sessionId || messages.length === 0) return false;
        const target = findUndoTarget(messages, revertInfo?.messageID);
        return target !== null;
    }, [sessionId, messages, revertInfo]);

    // 判断是否可以重做
    const canRedo = !!revertInfo;

    // 设置 revert 状态
    const setRevertInfo = useCallback(
        (sid: string, info: OpenCodeRevertInfo | undefined) => {
            updateSession(sid, { revert: info, updatedAt: Date.now() });
        },
        [updateSession]
    );

    // 执行撤销
    const undo = useCallback(async (): Promise<string | undefined> => {
        if (!sessionId) return undefined;

        const targetId = findUndoTarget(messages, revertInfo?.messageID);
        if (!targetId) return undefined;

        // 获取用户消息文本（用于恢复到输入框）
        const targetMessage = messages.find((m) => m.id === targetId);
        const userText = targetMessage ? getUserMessageText(targetMessage) : "";

        // 发送撤销请求到后端
        if (typeof window !== "undefined" && (window as any).vscode) {
            (window as any).vscode.postMessage({
                type: "opencode.undoSession",
                sessionId: sessionId,
                messageId: targetId,
            });
        }

        return userText;
    }, [sessionId, messages, revertInfo]);

    // 执行重做
    const redo = useCallback(async () => {
        if (!sessionId || !revertInfo) return;

        const nextTarget = findRedoTarget(messages, revertInfo.messageID);

        if (nextTarget) {
            // 重做到下一个用户消息
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "opencode.undoSession",
                    sessionId: sessionId,
                    messageId: nextTarget,
                });
            }
        } else {
            // 完全取消撤销（unrevert）
            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "opencode.redoSession",
                    sessionId: sessionId,
                });
            }
        }
    }, [sessionId, messages, revertInfo]);

    // 撤销到指定消息
    const revertToMessage = useCallback(
        async (messageId: string) => {
            if (!sessionId) return;

            if (typeof window !== "undefined" && (window as any).vscode) {
                (window as any).vscode.postMessage({
                    type: "opencode.undoSession",
                    sessionId: sessionId,
                    messageId: messageId,
                });
            }
        },
        [sessionId]
    );

    return {
        isReverted: !!revertInfo,
        revertInfo,
        canUndo,
        canRedo,
        undo,
        redo,
        revertToMessage,
        setRevertInfo,
    };
}

export default useSessionRevert;
