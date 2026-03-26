/**
 * 会话请求派生状态
 *
 * 当 agent 生成子 agent（通过 Task 工具）时，子会话的权限和问题请求
 * 需要"冒泡"到父会话的 UI，以便用户可以在不离开当前页面的情况下响应。
 *
 * 架构：
 *   1. useChildrenMap() - 父ID → 子ID[] 的映射
 *   2. useEffectivePermission(sessionId) - 会话子树中的第一个待处理权限
 *   3. useEffectiveQuestion(sessionId) - 会话子树中的第一个待处理问题
 *   4. useSessionBlocked(sessionId) - 会话是否被阻塞（有待处理的权限或问题）
 *
 * @module stores/derived/session-requests
 */

import { useMemo } from "react";
import { useShallow } from "zustand/react/shallow";
import type { PermissionRequest, QuestionRequest } from "@opencode-ai/sdk/v2/client";
import { useOpenCodeStore } from "../opencodeStore";
import { buildChildrenMap, findTreeRequest } from "../../lib/session-tree";

// ============================================================
// 类型定义
// ============================================================

/**
 * 有效权限请求结果
 */
export interface EffectivePermission {
    request: PermissionRequest;
    sessionId: string;
}

/**
 * 有效问题请求结果
 */
export interface EffectiveQuestion {
    request: QuestionRequest;
    sessionId: string;
}

// ============================================================
// 子会话映射 Hook
// ============================================================

/**
 * 获取子会话映射的 hook
 * 返回 parentID → childIDs[] 的映射
 */
export function useChildrenMap(): Map<string, string[]> {
    const subSessions = useOpenCodeStore((state) => state.subSessions);

    return useMemo(() => {
        const childrenMap = new Map<string, string[]>();
        for (const [childId, parentId] of subSessions.entries()) {
            const existing = childrenMap.get(parentId);
            if (existing) {
                existing.push(childId);
            } else {
                childrenMap.set(parentId, [childId]);
            }
        }
        return childrenMap;
    }, [subSessions]);
}

// ============================================================
// 权限请求冒泡
// ============================================================

/**
 * 构建权限请求映射
 */
function buildPermissionMap(
    sessions: Map<string, { permissions?: PermissionRequest[] }>,
): Map<string, PermissionRequest[]> {
    const map = new Map<string, PermissionRequest[]>();
    for (const [id, session] of sessions) {
        if (session.permissions && session.permissions.length > 0) {
            map.set(id, session.permissions);
        }
    }
    return map;
}

/**
 * 获取会话子树中的第一个待处理权限请求
 * 包括会话本身及其所有后代子会话
 *
 * @param sessionId 根会话 ID
 * @returns 找到的权限请求及其所属会话 ID，或 undefined
 */
export function useEffectivePermission(
    sessionId: string | null | undefined,
): EffectivePermission | undefined {
    const sessions = useOpenCodeStore((state) => state.sessions);
    const childrenMap = useChildrenMap();

    return useMemo(() => {
        if (!sessionId) return undefined;

        // 构建包含 parentID 的会话映射
        const sessionsWithParent = new Map<string, { parentID?: string; permissions?: PermissionRequest[] }>();
        for (const [id, session] of sessions) {
            // 从 subSessions 反向查找 parentID
            let parentID: string | undefined;
            for (const [childId, parentId] of useOpenCodeStore.getState().subSessions.entries()) {
                if (childId === id) {
                    parentID = parentId;
                    break;
                }
            }
            sessionsWithParent.set(id, {
                parentID,
                permissions: session.permissions,
            });
        }

        const map = buildChildrenMap(sessionsWithParent);
        const permissionMap = buildPermissionMap(sessions);

        return findTreeRequest(map, permissionMap, sessionId);
    }, [sessionId, sessions, childrenMap]);
}

// ============================================================
// 问题请求冒泡
// ============================================================

/**
 * 构建问题请求映射
 */
function buildQuestionMap(
    sessions: Map<string, { questions?: QuestionRequest[] }>,
): Map<string, QuestionRequest[]> {
    const map = new Map<string, QuestionRequest[]>();
    for (const [id, session] of sessions) {
        if (session.questions && session.questions.length > 0) {
            map.set(id, session.questions);
        }
    }
    return map;
}

/**
 * 获取会话子树中的第一个待处理问题请求
 * 包括会话本身及其所有后代子会话
 *
 * @param sessionId 根会话 ID
 * @returns 找到的问题请求及其所属会话 ID，或 undefined
 */
export function useEffectiveQuestion(
    sessionId: string | null | undefined,
): EffectiveQuestion | undefined {
    const sessions = useOpenCodeStore((state) => state.sessions);
    const childrenMap = useChildrenMap();

    return useMemo(() => {
        if (!sessionId) return undefined;

        // 构建包含 parentID 的会话映射
        const sessionsWithParent = new Map<string, { parentID?: string; questions?: QuestionRequest[] }>();
        for (const [id, session] of sessions) {
            // 从 subSessions 反向查找 parentID
            let parentID: string | undefined;
            for (const [childId, parentId] of useOpenCodeStore.getState().subSessions.entries()) {
                if (childId === id) {
                    parentID = parentId;
                    break;
                }
            }
            sessionsWithParent.set(id, {
                parentID,
                questions: session.questions,
            });
        }

        const map = buildChildrenMap(sessionsWithParent);
        const questionMap = buildQuestionMap(sessions);

        return findTreeRequest(map, questionMap, sessionId);
    }, [sessionId, sessions, childrenMap]);
}

// ============================================================
// 会话阻塞状态
// ============================================================

/**
 * 检查会话或其任何后代是否有待处理的权限或问题
 * 用于阻塞提示输入并显示"等待"状态
 *
 * @param sessionId 根会话 ID
 * @returns 会话是否被阻塞
 */
export function useSessionBlocked(sessionId: string | null | undefined): boolean {
    const effectivePermission = useEffectivePermission(sessionId);
    const effectiveQuestion = useEffectiveQuestion(sessionId);

    return effectivePermission !== undefined || effectiveQuestion !== undefined;
}

// ============================================================
// 后代会话 ID
// ============================================================

/**
 * 获取会话的所有后代会话 ID（不包括自身）
 * 用于通知消除：当用户导航到会话时，也消除其所有子会话的通知
 */
export function useSessionDescendantIds(sessionId: string | null | undefined): string[] {
    const childrenMap = useChildrenMap();

    return useMemo(() => {
        if (!sessionId) return [];

        const ids: string[] = [];
        const queue = [sessionId];
        const seen = new Set([sessionId]);

        for (const id of queue) {
            const children = childrenMap.get(id) ?? [];
            for (const child of children) {
                if (seen.has(child)) continue;
                seen.add(child);
                queue.push(child);
                ids.push(child);
            }
        }

        return ids;
    }, [sessionId, childrenMap]);
}
