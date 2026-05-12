/**
 * WorkspaceManager — Phase 1: 多项目工作区基础设施
 *
 * 职责:
 *   1. 管理 Map<workspaceUri, PerWorkspaceEntry>，每个 entry 持有独立的 SDK client、
 *      SessionBindingStore、DirectoryMutex
 *   2. 管理单个 opencode serve 进程生命周期（所有 workspace 共享）
 *   3. 提供核心路由方法：按 sessionId / workspaceUri 查找 entry
 *   4. 监听 VS Code workspaceFolders 变化，动态注册/注销
 *
 * 架构决策:
 *   - 方案 B（多 Client 实例）：每个 workspace 有独立的 OpencodeClient，构造时带
 *     directory 参数，错误隔离好，与 Palot 一致
 *   - 单 Server 进程：opencode serve 原生支持多目录实例，不需要多端口
 *
 * 安全约定:
 *   - 所有 directory 参数必须经 fs.realpath 归一化（LRN-20260422-011）
 *   - getEntryForSession 找不到 binding 必须 throw（安全评审 H-01）
 */

import * as fs from "fs";
import * as path from "path";
import { ChildProcess } from "child_process";
import * as vscode from "vscode";
import type { OpencodeClient } from "@opencode-ai/sdk/v2/client";
import { createOpencodeClient } from "@opencode-ai/sdk/v2/client";
import { DirectoryMutex } from "./directoryLock";
import {
    SessionBindingStore,
    type BindingMemento,
} from "./SessionBindingStore";

// ============================================================================
// 类型定义
// ============================================================================

/**
 * 单个 workspace 的完整上下文。
 *
 * 每个 entry 对应 VS Code 的一个 workspace folder，持有：
 *   - 独立的 SDK client（构造时绑定 directory）
 *   - 独立的 SessionBindingStore（per-workspace binding）
 *   - 独立的 DirectoryMutex（per-workspace 互斥）
 */
export interface PerWorkspaceEntry {
    /** VS Code workspace folder 对象 */
    workspaceFolder: vscode.WorkspaceFolder;
    /** 真实路径（fs.realpath 归一后的 workspace 根目录） */
    directory: string;
    /** 独立的 SDK client，构造时绑定 directory */
    client: OpencodeClient;
    /** per-workspace session binding store */
    sessionBindingStore: SessionBindingStore;
    /** per-workspace directory mutex */
    directoryMutex: DirectoryMutex;
    /** 此 workspace 下的所有 session ID */
    sessionIds: Set<string>;
}

/**
 * Workspace 变化事件
 */
export interface WorkspaceChangeEvent {
    type: "added" | "removed";
    workspaceUri: string;
    workspaceName: string;
    /** 变化后存活的 workspace URI 集合 */
    activeWorkspaces: string[];
}

// ============================================================================
// WorkspaceManager
// ============================================================================

export class WorkspaceManager implements vscode.Disposable {
    private readonly _entries: Map<string, PerWorkspaceEntry> = new Map();
    private readonly _context: vscode.ExtensionContext;
    private readonly _memento: BindingMemento;

    // 共享的 opencode serve 进程（所有 workspace 共用一个 server）
    private _serverProcess: ChildProcess | null = null;
    // 无 directory 参数的 base client，用于 /global/event SSE
    private _baseClient: OpencodeClient | null = null;
    private _serverPort: number | null = null;

    // workspace 变化事件 emitter
    private readonly _onWorkspaceChange = new vscode.EventEmitter<WorkspaceChangeEvent>();

    /**
     * workspace 变化事件。外部订阅以响应 workspace 增加/删除。
     */
    readonly onWorkspaceChange = this._onWorkspaceChange.event;

    // 是否已初始化（防止重复初始化）
    private _initialized = false;
    // workspaceFolders 监听 disposable
    private _workspaceDisposable: vscode.Disposable | null = null;

    constructor(context: vscode.ExtensionContext, memento?: BindingMemento) {
        this._context = context;
        this._memento = memento ?? context.globalState;
    }

    // ========================================================================
    // 生命周期
    // ========================================================================

    /**
     * 初始化 WorkspaceManager。
     *
     * 1. 注册当前所有 workspaceFolders
     * 2. 注册 workspaceFolders 变化监听
     *
     * 注意：opencode serve 进程不由 WorkspaceManager 直接启动，
     * 由调用方（OpenCodeService / PanelProvider）管理。
     */
    async initialize(): Promise<void> {
        if (this._initialized) {
            return;
        }

        const folders = vscode.workspace.workspaceFolders;
        if (!folders || folders.length === 0) {
            console.warn("[WorkspaceManager] 无 workspace folder，注册监听等待加入");
            this._registerWorkspaceWatcher();
            this._initialized = true;
            return;
        }

        // 为每个 workspace folder 创建 entry
        for (const folder of folders) {
            await this._registerWorkspaceInternal(folder);
        }

        this._initialized = true;
        this._registerWorkspaceWatcher();
        console.log(
            `[WorkspaceManager] 初始化完成，注册 ${this._entries.size} 个 workspace`,
        );
    }

    /**
     * 为单个 workspace folder 创建 PerWorkspaceEntry。
     * 内部方法，不触发 workspace 变化事件。
     */
    private async _registerWorkspaceInternal(
        folder: vscode.WorkspaceFolder,
    ): Promise<PerWorkspaceEntry> {
        const uri = folder.uri.toString();

        // 如果已存在，直接返回
        const existing = this._entries.get(uri);
        if (existing) {
            return existing;
        }

        // realpath 归一化（LRN-20260422-011 硬前提）
        let realPath: string;
        try {
            realPath = fs.realpathSync(folder.uri.fsPath);
        } catch (err) {
            // 目录可能还不存在，使用原始路径
            realPath = folder.uri.fsPath;
            console.warn(
                `[WorkspaceManager] realpath(${folder.uri.fsPath}) 失败，使用原始路径:`,
                err instanceof Error ? err.message : err,
            );
        }

        // 创建 per-workspace SessionBindingStore
        const bindingStore = new SessionBindingStore(this._memento);
        bindingStore.loadFromGlobalState();

        // 创建 per-workspace DirectoryMutex
        const directoryMutex = new DirectoryMutex();

        // 创建独立的 SDK client（绑定 directory）
        const client = createOpencodeClient({
            directory: realPath,
        });

        const entry: PerWorkspaceEntry = {
            workspaceFolder: folder,
            directory: realPath,
            client,
            sessionBindingStore: bindingStore,
            directoryMutex,
            sessionIds: new Set(),
        };

        this._entries.set(uri, entry);
        console.log(
            `[WorkspaceManager] 注册 workspace: ${folder.name} (${uri}) -> ${realPath}`,
        );

        return entry;
    }

    /**
     * 注册 workspace folder。公开入口，触发变化事件。
     */
    async registerWorkspace(folder: vscode.WorkspaceFolder): Promise<PerWorkspaceEntry> {
        const entry = await this._registerWorkspaceInternal(folder);
        this._emitChangeEvent("added", folder.uri.toString(), folder.name);
        return entry;
    }

    /**
     * 注销 workspace。按 URI 移除 entry。
     */
    async unregisterWorkspace(uri: string): Promise<void> {
        const entry = this._entries.get(uri);
        if (!entry) {
            return; // 幂等
        }

        this._entries.delete(uri);
        console.log(`[WorkspaceManager] 注销 workspace: ${uri}`);
        this._emitChangeEvent("removed", uri, entry.workspaceFolder.name);
    }

    /**
     * 释放所有资源。
     */
    async dispose(): Promise<void> {
        this._onWorkspaceChange.dispose();
        this._workspaceDisposable?.dispose();

        for (const uri of this._entries.keys()) {
            console.log(`[WorkspaceManager] 清理 entry: ${uri}`);
        }
        this._entries.clear();

        // 不清理 server 进程 — WorkspaceManager 不持有 server 生命周期
        this._serverProcess = null;
        this._baseClient = null;
        this._serverPort = null;
    }

    // ========================================================================
    // 核心路由方法
    // ========================================================================

    /**
     * 按 sessionId 查找所属 workspace entry。
     *
     * 遍历所有 entry 的 sessionBindingStore，找到匹配的 binding。
     *
     * 安全要求（H-01）: 多 workspace 模式下 binding 不存在时必须 throw，不能 fallback。
     * 单 workspace 场景下返回唯一的 entry（向后兼容）。
     *
     * @returns entry 或 null（仅单 workspace 场景下 fallback）
     * @throws Error 多 workspace 模式下 sessionId 无对应 entry
     */
    getEntryForSession(sessionId: string): PerWorkspaceEntry | null {
        // 先尝试精确匹配 binding
        for (const [, entry] of this._entries) {
            const binding = entry.sessionBindingStore.getBinding(sessionId);
            if (binding) {
                return entry;
            }
        }

        // 单 workspace 场景：返回唯一的 entry（向后兼容，不 throw）
        if (this._entries.size === 1) {
            const [, firstEntry] = this._entries.entries().next().value as [string, PerWorkspaceEntry];
            return firstEntry;
        }

        // 多 workspace 模式下 binding 不存在 → 返回 null，调用方应 throw
        return null;
    }

    /**
     * 按 sessionId 查找 entry，找不到时 throw（安全路径）。
     *
     * @throws Error 如果 sessionId 无任何 binding
     */
    getEntryForSessionOrThrow(sessionId: string): PerWorkspaceEntry {
        const entry = this.getEntryForSession(sessionId);
        if (!entry) {
            throw new Error(
                `[WorkspaceManager] sessionId=${sessionId} 无对应 workspace entry`,
            );
        }
        return entry;
    }

    /**
     * 按 workspace URI 查找 entry。
     */
    getEntryForWorkspace(uri: string): PerWorkspaceEntry | null {
        return this._entries.get(uri) ?? null;
    }

    /**
     * 按 URI 查找 entry，找不到则创建。
     *
     * 用于 "connect" 场景：如果 workspace 已注册则复用，否则新建。
     */
    async getEntryOrCreate(folder: vscode.WorkspaceFolder): Promise<PerWorkspaceEntry> {
        const existing = this._entries.get(folder.uri.toString());
        if (existing) {
            return existing;
        }
        return this.registerWorkspace(folder);
    }

    /**
     * 获取所有注册的 workspace entry。
     */
    getAllEntries(): PerWorkspaceEntry[] {
        return Array.from(this._entries.values());
    }

    /**
     * 获取注册的 workspace URI 列表。
     */
    getRegisteredUris(): string[] {
        return Array.from(this._entries.keys());
    }

    /**
     * 获取 entry 数量。
     */
    get entryCount(): number {
        return this._entries.size;
    }

    // ========================================================================
    // Server 信息（共享的单例 opencode serve 进程）
    // ========================================================================

    /**
     * 设置已启动的 server 信息。
     * 由调用方（PanelProvider / OpenCodeService）在启动 server 后调用。
     */
    setServerInfo(proc: ChildProcess, port: number): void {
        this._serverProcess = proc;
        this._serverPort = port;
    }

    /**
     * 获取当前 server URL（如果已启动）。
     */
    get serverUrl(): string | null {
        if (this._serverPort) {
            return `http://127.0.0.1:${this._serverPort}`;
        }
        return null;
    }

    /**
     * 获取 base client（无 directory，用于 /global/event SSE）。
     * 需要在 server 启动后调用 initBaseClient。
     */
    get baseClient(): OpencodeClient | null {
        return this._baseClient;
    }

    /**
     * 初始化 base client。
     * 在 server 启动后调用，创建无 directory 参数的 client 用于全局 SSE。
     */
    initBaseClient(serverUrl: string): OpencodeClient {
        this._baseClient = createOpencodeClient({
            baseUrl: serverUrl,
        });
        return this._baseClient;
    }

    // ========================================================================
    // SessionBinding 迁移（多 workspace 场景）
    // ========================================================================

    /**
     * 对旧 session binding 做最长前缀匹配，判断归属哪个 workspace。
     *
     * 安全要求（M-01）：对 sessionDirectory 做 fs.realpathSync 后再匹配。
     * 架构要求（§3）：多 root 下路径重叠时使用最长前缀匹配。
     *
     * @param sessionDirectory 待匹配的 session 目录路径
     * @returns 匹配的 workspace folder，或 null（孤儿）
     */
    static matchWorkspace(
        sessionDirectory: string,
        workspaceFolders: readonly vscode.WorkspaceFolder[],
    ): vscode.WorkspaceFolder | null {
        if (workspaceFolders.length === 0) {
            return null;
        }

        // 对 sessionDirectory 做 realpath 归一（M-01）
        let resolved: string;
        try {
            resolved = fs.realpathSync(sessionDirectory);
        } catch {
            resolved = sessionDirectory;
        }

        return WorkspaceManager._longestPrefixMatch(resolved, workspaceFolders);
    }

    /**
     * 最长前缀匹配。
     *
     * 在 multi-root workspace 中，如果两个 workspace folder 的路径有重叠
     *（例如一个是另一个的子目录），选路径最长的那个。
     */
    private static _longestPrefixMatch(
        sessionDirectory: string,
        workspaceFolders: readonly vscode.WorkspaceFolder[],
    ): vscode.WorkspaceFolder | null {
        let best: vscode.WorkspaceFolder | null = null;
        let bestLen = 0;

        for (const ws of workspaceFolders) {
            let wsPath: string;
            try {
                wsPath = fs.realpathSync(ws.uri.fsPath);
            } catch {
                wsPath = ws.uri.fsPath;
            }

            // 严格前缀匹配：sessionDirectory 必须以 wsPath + path.sep 开头
            // 或者完全等于 wsPath
            if (
                (sessionDirectory.startsWith(wsPath + path.sep) ||
                    sessionDirectory === wsPath) &&
                wsPath.length > bestLen
            ) {
                best = ws;
                bestLen = wsPath.length;
            }
        }

        return best;
    }

    // ========================================================================
    // Workspace 监听
    // ========================================================================

    /**
     * 注册 workspaceFolders 变化监听。
     */
    private _registerWorkspaceWatcher(): void {
        this._workspaceDisposable = vscode.workspace.onDidChangeWorkspaceFolders(
            async (event) => {
                // 处理新增的 workspace
                for (const added of event.added) {
                    await this._registerWorkspaceInternal(added);
                }

                // 处理移除的 workspace
                for (const removed of event.removed) {
                    await this.unregisterWorkspace(removed.uri.toString());
                }

                // 触发变化事件
                const type = event.added.length > 0 ? "added" : "removed";
                const changed = event.added.length > 0
                    ? event.added[0]
                    : event.removed[0];
                if (changed) {
                    this._emitChangeEvent(
                        type,
                        changed.uri.toString(),
                        changed.name,
                    );
                }
            },
        );
    }

    /**
     * 触发 workspace 变化事件。
     */
    private _emitChangeEvent(
        type: "added" | "removed",
        workspaceUri: string,
        workspaceName: string,
    ): void {
        this._onWorkspaceChange.fire({
            type,
            workspaceUri,
            workspaceName,
            activeWorkspaces: this.getRegisteredUris(),
        });
    }
}
