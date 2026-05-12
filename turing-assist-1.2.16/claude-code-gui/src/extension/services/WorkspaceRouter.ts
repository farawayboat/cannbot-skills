/**
 * WorkspaceRouter — Phase 2: 消息路由中间层
 *
 * 职责:
 *   1. 统一入口: 所有 handler 通过 router 路由到正确的 workspace entry
 *   2. 安全校验: sessionId 找不到时 throw（H-01），禁止 fallback
 *   3. 单 workspace 兼容: 单 workspace 场景下自动匹配唯一 entry
 *
 * 安全约束:
 *   - getEntryForSession 找不到时必须 throw，不能 fallback（H-01）
 *   - 所有 directory 参数必须经 fs.realpath 归一化（由 WorkspaceManager 保证）
 */

import type { PerWorkspaceEntry, WorkspaceManager } from "./workspace-manager";

export class WorkspaceRouter {
    constructor(private _workspaceManager: WorkspaceManager) {}

    /**
     * 统一路由入口: 按 sessionId 查找 entry，执行操作。
     *
     * @param sessionId 会话 ID（必须携带）
     * @param fn 在找到的 entry 上执行的操作
     * @throws Error 如果 sessionId 找不到对应的 workspace entry
     */
    async route<T>(
        sessionId: string,
        fn: (entry: PerWorkspaceEntry) => Promise<T>,
    ): Promise<T> {
        const entry = this._workspaceManager.getEntryForSessionOrThrow(sessionId);
        return fn(entry);
    }

    /**
     * 同步路由入口: 用于不需要异步操作的场景。
     */
    routeSync<T>(
        sessionId: string,
        fn: (entry: PerWorkspaceEntry) => T,
    ): T {
        const entry = this._workspaceManager.getEntryForSessionOrThrow(sessionId);
        return fn(entry);
    }

    /**
     * 按 workspaceUri 路由。
     */
    async routeByWorkspaceUri<T>(
        workspaceUri: string,
        fn: (entry: PerWorkspaceEntry) => Promise<T>,
    ): Promise<T> {
        const entry = this._workspaceManager.getEntryForWorkspace(workspaceUri);
        if (!entry) {
            throw new Error(
                `[WorkspaceRouter] workspaceUri=${workspaceUri} 无对应 entry`,
            );
        }
        return fn(entry);
    }

    /**
     * 获取所有注册的 workspace entry。
     * 用于列举场景（如获取所有 sessions）。
     */
    getAllEntries(): PerWorkspaceEntry[] {
        return this._workspaceManager.getAllEntries();
    }

    /**
     * 获取 entry 数量。
     */
    get entryCount(): number {
        return this._workspaceManager.entryCount;
    }
}
