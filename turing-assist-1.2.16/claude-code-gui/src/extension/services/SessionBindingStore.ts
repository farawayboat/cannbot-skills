/**
 * SessionBindingStore - R4.5 M0 基础设施
 *
 * 会话-Team 永久绑定的 L1 权威源。见架构文档：
 *   plan/会话并行/R4.5-架构设计.md §Q3 / §3.1 / §3.3 / §4.3
 *
 * 核心职责：
 *   1. 维护 sessionId -> SessionBinding 的唯一映射
 *   2. globalState 持久化（key: cannbot.sessionBindings）
 *   3. 归一化入口（teamName.trim().toLowerCase()；sessionDirectory path.resolve）
 *   4. purgeOrphanBindings：启动期对账清理
 *   5. L2 → L1 恢复：从 session.metadata.team 反向重建缺失 binding
 *
 * M0 与 R4.5 后续 milestone 的边界：
 *   - M0：本文件仅创建类与 API；消费者接入放到 M2/M3
 *   - M2：OpenCodeService._withSession / _withDirectory 会调
 *     resolveDirectoryForSession
 *   - M3：前端 opencodeStore 在 openTabsRestored 时读取 listBindings
 *   - M4：partialize 持久化 activeTabId 后，调用 setActiveSessionId
 */

import * as path from "path";

/**
 * 会话绑定结构（v2-final §Q3）。
 *
 * 字段约定：
 *   - sessionId: OpenCode server 返回的 session.id
 *   - workspaceUri: NEW (Phase 1): 关联的 workspace folder URI (可选，兼容旧数据)
 *   - teamName: 归一化小写 + trim（LRN-20260422-006）
 *   - teamDir: 团队 source 目录的绝对路径
 *   - sessionDirectory: v2 下等于 VS Code workspace 根（SDK 请求的 ?directory=）
 *   - createdAt: epoch ms
 *   - versionChannel: R4 预留（§Q5 per-session）；M0 默认 "stable"
 *   - isMigrated: NEW (Phase 1, M-01): true 表示此 binding 由迁移逻辑补全 workspaceUri
 */
export interface SessionBinding {
    sessionId: string;
    workspaceUri?: string;  // NEW: 关联到 workspace folder (可选，兼容旧数据)
    teamName: string;
    teamDir: string;
    sessionDirectory: string;
    createdAt: number;
    versionChannel?: "stable" | "latest" | "user";
    isMigrated?: boolean;  // NEW: 区分原生写入和迁移补全 (安全评审 M-01)
}

/**
 * setBinding 的入参。字段允许未归一化 / 未 resolve，
 * 由 store 内部统一归一化（LRN-20260422-006）。
 */
export interface SessionBindingInput {
    teamName: string;
    teamDir: string;
    sessionDirectory: string;
    createdAt?: number;
    versionChannel?: "stable" | "latest" | "user";
    workspaceUri?: string;  // NEW: Phase 1, 创建时写入
}

/**
 * 持久化后端抽象。真机用 vscode.ExtensionContext.globalState；
 * 单测用内存 mock 注入，避免 jsdom + vscode 依赖。
 */
export interface BindingMemento {
    get<T>(key: string): T | undefined;
    update(key: string, value: unknown): Thenable<void> | Promise<void>;
}

/**
 * L2 恢复时需要的最小 session 形态
 * （SDK 的 session.list + metadata.team 投影到此）。
 */
export interface L2SessionSnapshot {
    id: string;
    createdAt?: number;
    metadata?: {
        team?: {
            teamName?: string;
            teamDir?: string;
            versionChannel?: "stable" | "latest" | "user";
        };
    };
}

const GLOBAL_STATE_KEY = "cannbot.sessionBindings";
const ACTIVE_SESSION_KEY = "cannbot.activeSessionId";

/**
 * SessionBinding 的归一化入口。
 * 集中在一处，便于审计 / 未来扩展 schema。
 */
function normalizeBinding(
    sessionId: string,
    input: SessionBindingInput,
): SessionBinding {
    const teamName = input.teamName?.trim().toLowerCase();
    if (!teamName) {
        throw new Error(
            `[SessionBindingStore] setBinding: teamName 不能为空 (sessionId=${sessionId})`,
        );
    }
    if (!input.teamDir || !path.isAbsolute(input.teamDir)) {
        throw new Error(
            `[SessionBindingStore] setBinding: teamDir 必须为绝对路径 (got: ${input.teamDir})`,
        );
    }
    if (!input.sessionDirectory) {
        throw new Error(
            `[SessionBindingStore] setBinding: sessionDirectory 不能为空 (sessionId=${sessionId})`,
        );
    }
    return {
        sessionId,
        teamName,
        teamDir: path.resolve(input.teamDir),
        sessionDirectory: path.resolve(input.sessionDirectory),
        createdAt: input.createdAt ?? Date.now(),
        versionChannel: input.versionChannel ?? "stable",
        workspaceUri: input.workspaceUri,
    };
}

/**
 * SessionBindingStore - L1 权威源
 *
 * 线程模型：VS Code extension host 单线程事件循环；
 * 所有方法同步访问内存 Map，仅 persist() 返回 Promise。
 */
export class SessionBindingStore {
    private readonly _memento: BindingMemento;
    private readonly _bindings: Map<string, SessionBinding> = new Map();
    private _activeSessionId: string | null = null;
    private _loaded = false;

    constructor(memento: BindingMemento) {
        this._memento = memento;
    }

    /**
     * 从 globalState 读取并填充内存 Map。
     * 可重入：幂等。典型在 extension activate 阶段调用一次。
     */
    loadFromGlobalState(): void {
        try {
            const raw = this._memento.get<Record<string, SessionBinding>>(
                GLOBAL_STATE_KEY,
            );
            if (raw && typeof raw === "object") {
                this._bindings.clear();
                for (const [sid, binding] of Object.entries(raw)) {
                    if (!binding || typeof binding !== "object") continue;
                    if (binding.sessionId !== sid) continue; // 防串
                    this._bindings.set(sid, binding);
                }
            }
            const activeId = this._memento.get<string>(ACTIVE_SESSION_KEY);
            this._activeSessionId = typeof activeId === "string" ? activeId : null;
        } catch (err) {
            console.warn(
                "[SessionBindingStore] loadFromGlobalState 失败，退回空 map:",
                err,
            );
            this._bindings.clear();
            this._activeSessionId = null;
        }
        this._loaded = true;
    }

    /**
     * Phase 1: 迁移旧 binding（无 workspaceUri）到当前 workspace。
     *
     * 对每个没有 workspaceUri 的 binding，调用 resolveWorkspaceUri 回调
     * 以确定归属的 workspace。回调应使用 WorkspaceManager.matchWorkspace
     * 做最长前缀匹配 + realpath 归一。
     *
     * 安全要求（M-01）：
     *   - 对 sessionDirectory 做 fs.realpathSync 后匹配
     *   - 迁移失败的 binding 不立即清除，标记 needsReview（此处返回 orphan 列表）
     *   - 迁移成功的 binding 设置 isMigrated=true
     *
     * @param resolveWorkspaceUri 回调：(sessionDirectory: string) => string | null
     * @returns { migrated: 成功数, orphaned: 孤儿 sessionId 列表 }
     */
    async migrateWorkspaceUris(
        resolveWorkspaceUri: (sessionDirectory: string) => string | null,
    ): Promise<{ migrated: number; orphaned: string[] }> {
        let migrated = 0;
        const orphaned: string[] = [];

        for (const [sid, binding] of this._bindings) {
            // 已经有 workspaceUri 的跳过
            if (binding.workspaceUri) continue;

            const resolved = resolveWorkspaceUri(binding.sessionDirectory);
            if (resolved) {
                binding.workspaceUri = resolved;
                binding.isMigrated = true;
                migrated++;
            } else {
                orphaned.push(sid);
            }
        }

        if (migrated > 0) {
            await this._persistBindings();
        }

        return { migrated, orphaned };
    }

    /**
     * 获取 binding；无对应 session 返回 undefined。
     */
    getBinding(sessionId: string): SessionBinding | undefined {
        return this._bindings.get(sessionId);
    }

    /**
     * 写入 binding。唯一写入口（§3.3 禁止直写 Map / globalState）。
     * 自动归一化 + 持久化。
     */
    async setBinding(
        sessionId: string,
        input: SessionBindingInput,
    ): Promise<SessionBinding> {
        if (!sessionId) {
            throw new Error("[SessionBindingStore] setBinding: sessionId 不能为空");
        }
        const binding = normalizeBinding(sessionId, input);
        this._bindings.set(sessionId, binding);
        await this._persistBindings();
        return binding;
    }

    /**
     * 删除 binding。幂等：不存在时静默返回 false。
     */
    async removeBinding(sessionId: string): Promise<boolean> {
        if (!this._bindings.has(sessionId)) return false;
        this._bindings.delete(sessionId);
        if (this._activeSessionId === sessionId) {
            this._activeSessionId = null;
            await this._persistActive();
        }
        await this._persistBindings();
        return true;
    }

    /**
     * 列出所有 binding（只读快照）。
     */
    listBindings(): SessionBinding[] {
        return Array.from(this._bindings.values());
    }

    /**
     * 对账清理：清除 server 已 GC 的孤儿 binding。
     * 调用方通常在 extension activate 时，先 session.list 拿到存活 id 集合传入。
     * @returns 被清理的 sessionId 数组
     */
    async purgeOrphanBindings(liveSessionIds: Iterable<string>): Promise<string[]> {
        const liveSet = new Set(liveSessionIds);
        const orphans: string[] = [];
        for (const sid of this._bindings.keys()) {
            if (!liveSet.has(sid)) orphans.push(sid);
        }
        if (orphans.length === 0) return [];
        for (const sid of orphans) {
            this._bindings.delete(sid);
            if (this._activeSessionId === sid) {
                this._activeSessionId = null;
            }
        }
        await this._persistBindings();
        await this._persistActive();
        return orphans;
    }

    /**
     * 由 sessionId 派生 directory（§3.7 _withSession 的底层）。
     * 无 binding 返回 undefined；调用方决定是否 throw。
     */
    resolveDirectoryForSession(sessionId: string): string | undefined {
        return this._bindings.get(sessionId)?.sessionDirectory;
    }

    /**
     * 当前活跃 sessionId（§3.3 权威源）。
     */
    getActiveSessionId(): string | null {
        return this._activeSessionId;
    }

    /**
     * 切换活跃 sessionId。null 表示无活跃（启动期 / 全部关闭）。
     *
     * 如果 sessionId 不存在于 binding 中：
     *   - 单 workspace / 非 team 场景：静默设置 activeId（允许无 binding）
     *   - team 场景：调用方负责先注册 binding
     */
    async setActiveSessionId(sessionId: string | null): Promise<void> {
        if (sessionId !== null && !this._bindings.has(sessionId)) {
            // 非 team 场景：允许设置 activeId 而不需要 binding
            console.log(
                `[SessionBindingStore] setActiveSessionId: sessionId=${sessionId.slice(0, 8)} 无 binding，静默设置 activeId（非 team 场景）`,
            );
        }
        this._activeSessionId = sessionId;
        await this._persistActive();
    }

    /**
     * L2 → L1 恢复（架构 §3.3.2 / §4.3）。
     * 传入 server session.list 的快照；凡带 metadata.team 且本地无 binding 的，
     * 经 setBinding 归一化入口写回 L1。
     *
     * @param serverSessions SDK session.list 结果
     * @param fallbackSessionDirectory 当 metadata 不含 sessionDirectory 时的兜底
     *        （典型传 VS Code workspace 根）
     * @returns 实际新增的 sessionId 列表
     */
    async rebuildFromL2(
        serverSessions: readonly L2SessionSnapshot[],
        fallbackSessionDirectory: string,
    ): Promise<string[]> {
        const restored: string[] = [];
        for (const s of serverSessions) {
            if (!s.id) continue;
            if (this._bindings.has(s.id)) continue;
            const teamMeta = s.metadata?.team;
            if (!teamMeta?.teamName || !teamMeta?.teamDir) continue;
            try {
                await this.setBinding(s.id, {
                    teamName: teamMeta.teamName,
                    teamDir: teamMeta.teamDir,
                    sessionDirectory: fallbackSessionDirectory,
                    createdAt: s.createdAt ?? Date.now(),
                    versionChannel: teamMeta.versionChannel ?? "stable",
                });
                restored.push(s.id);
            } catch (err) {
                console.warn(
                    `[SessionBindingStore] rebuildFromL2: 跳过 ${s.id}:`,
                    err,
                );
            }
        }
        return restored;
    }

    /** loadFromGlobalState 是否已被调用 */
    get loaded(): boolean {
        return this._loaded;
    }

    // ---- 私有持久化 ----

    private async _persistBindings(): Promise<void> {
        const obj: Record<string, SessionBinding> = {};
        for (const [sid, binding] of this._bindings) obj[sid] = binding;
        await this._memento.update(GLOBAL_STATE_KEY, obj);
    }

    private async _persistActive(): Promise<void> {
        await this._memento.update(ACTIVE_SESSION_KEY, this._activeSessionId);
    }
}

/**
 * 给单测 / 非 VS Code 环境用的内存 Memento。
 * 不放在 tests/ 目录，方便生产代码也能用在 CLI 场景（如未来 headless 模式）。
 */
export class InMemoryBindingMemento implements BindingMemento {
    private readonly _store: Map<string, unknown> = new Map();
    get<T>(key: string): T | undefined {
        return this._store.get(key) as T | undefined;
    }
    async update(key: string, value: unknown): Promise<void> {
        if (value === undefined) {
            this._store.delete(key);
        } else {
            this._store.set(key, value);
        }
    }
    /** 测试辅助：快照内部状态 */
    snapshot(): Record<string, unknown> {
        return Object.fromEntries(this._store);
    }
}
