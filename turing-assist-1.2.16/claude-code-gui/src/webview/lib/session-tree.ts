/**
 * 会话树辅助函数
 *
 * 参考 palot/apps/desktop/src/renderer/lib/session-tree.ts 实现
 *
 * 用于遍历会话父子树，将子会话（sub-agent）的交互请求（权限、问题）
 * 冒泡到父会话的 UI。
 *
 * 这些是纯函数，没有 React 或 Zustand 依赖，
 * 可以从 atoms 和测试代码中调用。
 *
 * @module lib/session-tree
 */

// ============================================================
// 树形遍历
// ============================================================

/**
 * 构建父子关系映射
 *
 * @param sessions 会话映射，包含 parentID 字段
 * @returns parentID -> childIDs[] 的映射
 */
export function buildChildrenMap(
    sessions: Map<string, { parentID?: string }>,
): Map<string, string[]> {
    const map = new Map<string, string[]>();

    for (const [id, session] of sessions) {
        if (!session.parentID) continue;

        const existing = map.get(session.parentID);
        if (existing) {
            existing.push(id);
        } else {
            map.set(session.parentID, [id]);
        }
    }

    return map;
}

/**
 * 从 rootSessionId 开始 BFS 遍历，返回所有后代会话 ID（包括根本身）
 *
 * @param childrenMap 父子关系映射
 * @param rootSessionId 根会话 ID
 * @returns 所有后代会话 ID 数组
 */
export function getSessionDescendants(
    childrenMap: Map<string, string[]>,
    rootSessionId: string,
): string[] {
    const seen = new Set([rootSessionId]);
    const ids = [rootSessionId];

    for (const id of ids) {
        const children = childrenMap.get(id);
        if (!children) continue;

        for (const child of children) {
            if (seen.has(child)) continue;
            seen.add(child);
            ids.push(child);
        }
    }

    return ids;
}

/**
 * 遍历以 rootSessionId 为根的完整会话树，返回 requests 中满足 include 条件的第一项
 *
 * 遍历是广度优先的，所以根会话自己的请求会先被检查，然后是其直接子节点，依此类推。
 *
 * @param childrenMap 预构建的 parentID -> childIDs 映射
 * @param requests sessionID -> 请求列表 的映射
 * @param rootSessionId 要搜索子树的会话
 * @param include 可选的过滤条件
 * @returns 找到的请求及其所属会话 ID，或 undefined
 */
export function findTreeRequest<T>(
    childrenMap: Map<string, string[]>,
    requests: Map<string, T[]>,
    rootSessionId: string,
    include: (item: T) => boolean = () => true,
): { request: T; sessionId: string } | undefined {
    const ids = getSessionDescendants(childrenMap, rootSessionId);

    for (const id of ids) {
        const list = requests.get(id);
        if (!list) continue;

        const found = list.find(include);
        if (found !== undefined) {
            return { request: found, sessionId: id };
        }
    }

    return undefined;
}

// ============================================================
// 便捷辅助函数
// ============================================================

/**
 * 返回根会话或其任何后代是否至少有一个满足 include 条件的请求
 */
export function hasTreeRequest<T>(
    childrenMap: Map<string, string[]>,
    requests: Map<string, T[]>,
    rootSessionId: string,
    include?: (item: T) => boolean,
): boolean {
    return findTreeRequest(childrenMap, requests, rootSessionId, include) !== undefined;
}

/**
 * 获取会话的所有后代 ID（不包括自身）
 * 用于通知消除：当用户导航到会话时，也消除其所有子会话的通知
 */
export function getSessionDescendantIds(
    childrenMap: Map<string, string[]>,
    sessionId: string,
): string[] {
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
}
