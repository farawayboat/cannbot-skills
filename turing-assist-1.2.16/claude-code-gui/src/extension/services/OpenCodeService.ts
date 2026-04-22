/**
 * OpenCode 服务适配器
 * 使用 OpenCode SDK 与服务器通信，包括自动启动服务器
 */

import type { OpencodeClient } from "@opencode-ai/sdk/v2/client";
import { createOpencodeClient } from "@opencode-ai/sdk/v2/client";
import { ChildProcess, spawn, exec, execFile } from "child_process";
import { EventEmitter } from "events";
import * as net from "net";
import * as path from "path";
import * as vscode from "vscode";
import { promisify } from "util";

const execAsync = promisify(exec);
const execFileAsync = promisify(execFile);
import {
    DEFAULT_OPENCODE_PROMPT_MODE,
    getOpenCodeSystemPrompt,
    type OpenCodePromptMode,
} from "../../shared/constants/opencode-prompts";
import {
    OpenCodeConnectionStatus,
    OpenCodeSessionInfo,
    OpenCodeSessionStatus
} from "../../shared/types/session";
import { getUserEnv } from "../utils/userEnv";
import * as fs from "fs";
import { randomUUID } from "crypto";
import {
    writeLock,
    removeLock,
    scanOrphanLocks,
    isProcessAlive,
    readOwnLock,
    deleteLockFile,
} from "../utils/opencodeLockfile";
import {
    computeAllowList,
    matchAny,
    readCannbotManifest,
    readUserAllowlist,
} from "./teamAllowlist";

/**
 * OpenCode 启动流程类型化错误
 * 前端按 kind 分类型 toast，避免"未安装"误报
 */
export class OpenCodeStartError extends Error {
    constructor(
        public readonly kind:
            | "OpenCodeCliNotInstalled"
            | "OpenCodeCliBroken"
            | "OpenCodePortExhausted"
            | "OpenCodeSpawnFailed",
        message: string,
    ) {
        super(message);
        this.name = "OpenCodeStartError";
    }
}

const DEFAULT_PORT_MIN = 40000;
const DEFAULT_PORT_MAX = 60000;

function getPortRange(): { min: number; max: number } {
    try {
        const cfg = vscode.workspace.getConfiguration("claudeCodeGui.opencode");
        const range = cfg.get<{ min?: number; max?: number }>("portRange");
        const min = range?.min ?? DEFAULT_PORT_MIN;
        const max = range?.max ?? DEFAULT_PORT_MAX;
        if (!Number.isFinite(min) || !Number.isFinite(max) || min >= max || min < 1024 || max > 65535) {
            return { min: DEFAULT_PORT_MIN, max: DEFAULT_PORT_MAX };
        }
        return { min, max };
    } catch {
        return { min: DEFAULT_PORT_MIN, max: DEFAULT_PORT_MAX };
    }
}

function pickRandomStartPort(): number {
    const { min, max } = getPortRange();
    return min + Math.floor(Math.random() * (max - min));
}

/**
 * 杀掉进程组（整个 session）
 *
 * opencode CLI 是 Node wrapper，会 fork 真正的 `.opencode` 子进程。
 * 只杀 wrapper 会导致 `.opencode` 被 init 收养变成孤儿（已实测到）。
 * 必须杀整个进程组（pgid = spawn 时 detached:true 产生的组）。
 *
 * 前提：spawn 时必须带 detached: true，此时 child.pid 同时就是 pgid。
 * 兜底：若组已不存在（ESRCH）或无权限，回退到只杀主进程。
 */
function killProcessGroup(pid: number, signal: NodeJS.Signals | number = "SIGTERM"): void {
    if (!pid || pid <= 1) {
        return; // 安全校验：不允许对 init 或无效 pid 操作
    }
    try {
        process.kill(-pid, signal);
    } catch (err: unknown) {
        const code = (err as NodeJS.ErrnoException)?.code;
        if (code === "ESRCH") {
            return; // 整个组都没了
        }
        // 回退到只杀主进程
        try {
            process.kill(pid, signal);
        } catch {
            /* ignore */
        }
    }
}

// Team 模式用的文件系统 promisified 函数
const mkdirAsync = promisify(fs.mkdir);
const readdirAsync = fs.promises.readdir;
const lstatAsync = fs.promises.lstat;
const renameAsync = fs.promises.rename;
const symlinkAsync = fs.promises.symlink;
const unlinkAsync = fs.promises.unlink;
async function existsAsync(p: string): Promise<boolean> {
    try { await fs.promises.access(p); return true; } catch { return false; }
}

// ============================================================
// Debug Logging - 仅在开发环境启用
// ============================================================

/** 是否启用调试日志 */
const DEBUG = process.env.NODE_ENV === "development" || process.env.OPENCODE_DEBUG === "true";

/**
 * 条件性日志输出 - 仅在 DEBUG 模式下输出
 */
const log = {
    info: DEBUG ? (...args: unknown[]) => console.log("[OpenCodeService]", ...args) : () => {},
    warn: (...args: unknown[]) => console.warn("[OpenCodeService]", ...args),
    error: (...args: unknown[]) => console.error("[OpenCodeService]", ...args),
};

/**
 * 检查端口是否被占用
 */
function isPortInUse(port: number): Promise<boolean> {
    return new Promise((resolve) => {
        const server = net.createServer();

        server.once("error", () => {
            resolve(true); // 端口被占用
        });

        server.once("listening", () => {
            server.once("close", () => {
                resolve(false); // 端口可用
            });
            server.close();
        });

        server.listen(port, "127.0.0.1");
    });
}

/**
 * 查找可用端口
 */
async function findAvailablePort(startPort: number, maxAttempts: number = 10): Promise<number> {
    for (let i = 0; i < maxAttempts; i++) {
        const port = startPort + i;
        if (!(await isPortInUse(port))) {
            return port;
        }
    }
    throw new Error(`无法在 ${startPort} 到 ${startPort + maxAttempts - 1} 范围内找到可用端口`);
}

/**
 * OpenCode 服务类
 * 使用 OpenCode SDK 管理与 OpenCode 服务器的所有通信
 */
export class OpenCodeService extends EventEmitter {
    private _client: OpencodeClient | null = null;
    private _connectionStatus: OpenCodeConnectionStatus = OpenCodeConnectionStatus.DISCONNECTED;
    private _activeSessions: Map<string, OpenCodeSessionInfo> = new Map();
    private _abortControllers: Map<string, AbortController> = new Map();
    private _currentSessionId: string | null = null;
    private _eventSource: EventSource | null = null;
    private _eventController: AbortController | null = null;
    private _cwd: string | null = null; // 当前工作目录
    private _originalCwd: string | null = null; // 进入 team 前保存原始 cwd（已废弃，保留兼容）
    private _activeTeamDir: string | null = null; // 当前活跃的 team 目录

    // Phase 5: lightweight team progress tracking.
    // Best-effort: we don't get precise step markers from the OpenCode Team SDK,
    // so we derive step from todo completion while in team mode. Explicit
    // callers (tests, future orchestrator) can override via reportTeamProgress.
    private _activeTeamContext: {
        teamName: string;
        totalSteps?: number;
        step: number;
        stepLabel?: string;
    } | null = null;

    // Skills 缓存
    private _skillsCache: Map<string, {
        name: string;
        description: string;
        location?: string;
        isSymlink?: boolean;
        symlinkTarget?: string;
    }> | null = null;
    private _skillsCacheTime: number = 0;
    private readonly _skillsCacheTTL = 30000; // 30 秒缓存

    // 服务器进程管理
    private _serverProcess: ChildProcess | null = null;
    // 首次 startServer 才真正随机选端口；未启动前为 0 代表"未分配"
    private _serverPort: number = 0;
    private _isManagedServer: boolean = false; // 是否为自动启动的服务器
    private _serverUrl: string | null = null;
    // 当前持有的 lock 对应的 instanceId（startServer 成功后写入）
    private _lockInstanceId: string | null = null;

    // 消息角色跟踪：`${sessionId}:${messageId}` -> role ("user" | "assistant")
    // Phase 2: key 从 messageId 改为 sessionId:messageId，避免跨 session 冲突
    private _messageRoles: Map<string, "user" | "assistant"> = new Map();

    // 当前活动的助手消息 ID（按 session 隔离，用于关联 diff 事件）
    private _activeAssistantMessageIds: Map<string, string> = new Map();

    // 标志：是否已停止生成（Phase 2: 按 session 隔离）
    private _generationStopped: Map<string, boolean> = new Map();

    // 标志：是否正在发送消息（Phase 2: 按 session 隔离）
    private _messageSending: Map<string, boolean> = new Map();

    // 工具执行超时检测
    private _runningTools: Map<string, { toolName: string; startTime: number; timeoutId: NodeJS.Timeout }> = new Map();
    private _toolTimeoutMs: number = 120000; // 2 分钟超时

    // 会话级别的"始终允许"权限缓存
    // Key: `${sessionId}:${permissionName}:${pattern}` -> true
    private _sessionAlwaysAllowedPermissions: Map<string, boolean> = new Map();

    // 会话级权限规则集（从 opencode.json 配置文件读取）
    // Key: sessionId -> 权限规则数组
    // 用于在 permission.asked 事件中自动评估权限，避免重复弹窗
    private _sessionPermissionRulesets: Map<string, Array<{
        permission: string;
        pattern: string;
        action: "allow" | "deny" | "ask";
    }>> = new Map();

    // 请求超时配置
    private _promptTimeoutMs: number = 300000; // 5 分钟超时（流式请求可能需要较长时间）

    /**
     * 获取当前连接状态
     */
    get connectionStatus(): OpenCodeConnectionStatus {
        return this._connectionStatus;
    }

    /**
     * 获取当前工作目录
     */
    get cwd(): string | null {
        return this._cwd;
    }

    /**
     * 设置当前工作目录
     */
    setCwd(directory: string): void {
        this._cwd = directory;
        console.log("[OpenCodeService] 设置工作目录:", directory);
    }

    /**
     * 获取当前会话 ID
     */
    get sessionId(): string | null {
        return this._currentSessionId;
    }

    /**
     * 设置会话 ID
     */
    setSessionId(sessionId: string): void {
        this._currentSessionId = sessionId;
    }

    // ============================================================
    // Phase 2: 多 Tab 并发 — 按 session 隔离的辅助方法
    // ============================================================

    /** 获取 per-session boolean 标志 */
    private _getSessionFlag(sessionId: string, flag: "generationStopped" | "messageSending"): boolean {
        const map = flag === "generationStopped" ? this._generationStopped : this._messageSending;
        return map.get(sessionId) ?? false;
    }

    /** 设置 per-session boolean 标志 */
    private _setSessionFlag(sessionId: string, flag: "generationStopped" | "messageSending", value: boolean): void {
        const map = flag === "generationStopped" ? this._generationStopped : this._messageSending;
        map.set(sessionId, value);
    }

    /** 清除单个 session 的本地状态（关 tab / 删 session 时调用） */
    private _clearSessionState(sessionId: string): void {
        this._abortControllers.delete(sessionId);
        this._activeAssistantMessageIds.delete(sessionId);
        this._generationStopped.delete(sessionId);
        this._messageSending.delete(sessionId);
        // 清 messageRoles（sessionId:messageId 前缀）
        const prefix = `${sessionId}:`;
        for (const key of this._messageRoles.keys()) {
            if (key.startsWith(prefix)) {
                this._messageRoles.delete(key);
            }
        }
        // 清 runningTools（sessionId:callID 前缀）
        for (const key of this._runningTools.keys()) {
            if (key.startsWith(prefix)) {
                const tool = this._runningTools.get(key);
                if (tool) {
                    clearTimeout(tool.timeoutId);
                }
                this._runningTools.delete(key);
            }
        }
    }

    /**
     * 获取 SDK 客户端
     */
    get client(): OpencodeClient | null {
        return this._client;
    }

    /**
     * L1：是否能找到 opencode 可执行文件（which/where）
     */
    private async _detectOpenCodeOnPath(): Promise<boolean> {
        const platform = process.platform;
        const userEnv = getUserEnv();
        const lookupCmd = platform === "win32" ? "where opencode" : "which opencode";
        try {
            const { execSync } = await import("child_process");
            execSync(lookupCmd, { stdio: "ignore", env: userEnv });
            return true;
        } catch {
            return false;
        }
    }

    /**
     * L2：CLI 能否正常返回版本号（验证可执行）
     */
    private async _probeOpenCodeVersion(): Promise<{ ok: boolean; version?: string; error?: string }> {
        const userEnv = getUserEnv();
        try {
            const { stdout } = await execFileAsync("opencode", ["--version"], {
                timeout: 5000,
                env: userEnv,
            });
            const version = String(stdout ?? "").trim();
            return { ok: true, version };
        } catch (err) {
            const msg = err instanceof Error ? err.message : String(err);
            return { ok: false, error: msg };
        }
    }

    /**
     * 分层检测 OpenCode CLI 状态：
     *  L1 不在 PATH → OpenCodeCliNotInstalled
     *  L2 --version 失败 → OpenCodeCliBroken
     * 若通过返回版本号
     */
    private async _checkOpenCodeReady(): Promise<{ version: string }> {
        const onPath = await this._detectOpenCodeOnPath();
        if (!onPath) {
            throw new OpenCodeStartError(
                "OpenCodeCliNotInstalled",
                "OpenCode CLI 未安装。\n\n请安装后重试：\n  npm i -g opencode-ai\n\n安装后请重新启动 VS Code 或重新加载窗口。",
            );
        }
        const probe = await this._probeOpenCodeVersion();
        if (!probe.ok) {
            throw new OpenCodeStartError(
                "OpenCodeCliBroken",
                `OpenCode CLI 已安装但无法运行 --version：\n${probe.error ?? "未知错误"}\n\n请尝试重装：npm i -g opencode-ai@latest`,
            );
        }
        return { version: probe.version ?? "" };
    }

    /**
     * 获取 OpenCode CLI 的可执行命令
     */
    private async _getOpenCodeCommand(): Promise<{ command: string; args: string[] }> {
        const platform = process.platform;

        const debugArgs = process.env.OPENCODE_DEBUG === "true"
            ? ["--log-level", "DEBUG", "--print-logs"]
            : [];

        if (platform === "win32") {
            return {
                command: "cmd.exe",
                args: ["/c", "opencode", "serve", "--port", "PLACEHOLDER_PORT", ...debugArgs],
            };
        }

        return {
            command: "opencode",
            args: ["serve", "--port", "PLACEHOLDER_PORT", ...debugArgs],
        };
    }

    /**
     * 仅清理自己以前留下的 opencode 进程（同一个 extensionPid 对应的旧 lock）。
     * 不再盲杀端口占用者——别的 VS Code 窗口可能正在使用那个端口。
     *
     * 返回：是否存在冲突（端口被非自己 lock 的进程占用）
     */
    private async _cleanupExistingProcesses(port: number): Promise<{ conflict: boolean }> {
        try {
            const own = await readOwnLock(process.pid);
            if (own && own.port === port && isProcessAlive(own.serverPid)) {
                // 属于自己之前留下的 server，安全 SIGKILL 整个进程组
                // （opencode wrapper + 真正的 .opencode 子进程一起杀）
                killProcessGroup(own.serverPid, "SIGKILL");
                console.log(`[OpenCodeService] 清理自己上一次留下的 server 进程组 (pid=${own.serverPid})`);
                await new Promise((resolve) => setTimeout(resolve, 300));
                await removeLock(process.pid);
                return { conflict: false };
            }
            // 端口是否被占用？若是，但不是自己 lock 的，就视为冲突让外层换端口
            const busy = await isPortInUse(port);
            return { conflict: busy };
        } catch (err) {
            console.warn("[OpenCodeService] _cleanupExistingProcesses 出错:", err);
            return { conflict: false };
        }
    }

    /**
     * 精准清理孤儿 server：
     *  - 扫描所有 lock 文件
     *  - 若 extensionPid 已不存在（对应 VS Code 扩展宿主已退出），则 SIGKILL serverPid 并删 lock
     *  - 不再使用 `pkill -f` 广播清理，避免干扰其他窗口
     */
    private async _killAllOrphanServers(): Promise<void> {
        try {
            const orphans = await scanOrphanLocks();
            if (orphans.length === 0) {
                return;
            }
            for (const orphan of orphans) {
                try {
                    if (isProcessAlive(orphan.serverPid)) {
                        // 杀整个进程组（wrapper + 真正的 .opencode）
                        killProcessGroup(orphan.serverPid, "SIGKILL");
                        console.log(
                            `[OpenCodeService] 已清理孤儿 server 进程组 (extensionPid=${orphan.extensionPid} serverPid=${orphan.serverPid} port=${orphan.port})`,
                        );
                    }
                } finally {
                    await deleteLockFile(orphan.lockPath);
                }
            }
        } catch (err) {
            // 非致命，仅日志
            console.warn("[OpenCodeService] 孤儿清理出错:", err);
        }
    }

    /**
     * 启动 OpenCode 服务器
     *
     * 错误策略（类型化）：
     *  - OpenCodeCliNotInstalled / OpenCodeCliBroken：CLI 检测失败
     *  - OpenCodePortExhausted：所有候选端口都被占用
     *  - OpenCodeSpawnFailed：spawn 成功但启动流程失败
     */
    async startServer(): Promise<string> {
        // 如果服务器已启动并有 URL，直接返回
        if (this._serverProcess && this._serverUrl) {
            console.log("[OpenCodeService] 服务器已在运行:", this._serverUrl);
            return this._serverUrl;
        }

        // 有旧进程一律先杀掉再重建（整个进程组）
        if (this._serverProcess) {
            console.log("[OpenCodeService] 发现旧进程，强制清理后重建...");
            if (this._serverProcess.pid) {
                killProcessGroup(this._serverProcess.pid, "SIGKILL");
            }
            this._serverProcess = null;
            this._isManagedServer = false;
            this._serverUrl = null;
            await new Promise((resolve) => setTimeout(resolve, 300));
        }

        // 首次启动（未分配端口）时清理孤儿 lock 对应的 server，不影响其他活窗口
        if (this._serverPort === 0) {
            await this._killAllOrphanServers();
        }

        // L1/L2 分层检测 CLI
        await this._checkOpenCodeReady();

        // 每次首启或重启都随机选新端口，避免残留冲突
        if (this._serverPort === 0) {
            this._serverPort = pickRandomStartPort();
        }

        const maxPortAttempts = 10;
        let lastError: Error | null = null;

        for (let attempt = 0; attempt < maxPortAttempts; attempt++) {
            try {
                const basePort = this._serverPort + attempt;

                // 只有当端口属于自己上一次留下的 lock 时才清理；被别人占用则跳过到下一个
                const cleanup = await this._cleanupExistingProcesses(basePort);
                if (cleanup.conflict) {
                    console.log(
                        `[OpenCodeService] 端口 ${basePort} 被其他进程占用，跳过`,
                    );
                    continue;
                }

                const availablePort = await findAvailablePort(basePort);
                this._serverPort = availablePort;

                console.log(
                    `[OpenCodeService] 正在启动 OpenCode 服务器，端口: ${availablePort} (尝试 ${attempt + 1}/${maxPortAttempts})`,
                );

                const { command, args } = await this._getOpenCodeCommand();
                const processedArgs = args.map((arg) =>
                    arg === "PLACEHOLDER_PORT" ? availablePort.toString() : arg,
                );

                console.log(`[OpenCodeService] 启动命令: ${command} ${processedArgs.join(" ")}`);

                const userEnv = getUserEnv();
                const spawnOptions = {
                    stdio: ["ignore", "pipe", "pipe"] as ["ignore", "pipe", "pipe"],
                    env: {
                        ...userEnv,
                        OPENCODE_NO_UPDATE: "1",
                    },
                    cwd: this._cwd || undefined,
                    // detached: true 让子进程成为新进程组的组长（setsid）
                    // 这样后续 kill(-pid, SIGKILL) 能同时杀 wrapper + 真正的 .opencode
                    detached: true,
                };
                console.log(`[OpenCodeService] spawn 选项: cwd=${spawnOptions.cwd || "默认"}`);

                this._serverProcess = spawn(command, processedArgs, spawnOptions);

                this._isManagedServer = true;

                if (!this._serverProcess.pid) {
                    throw new OpenCodeStartError(
                        "OpenCodeSpawnFailed",
                        "OpenCode 进程未能启动（spawn 无 pid）",
                    );
                }

                // 写 lockfile —— 让其他窗口能识别这个 server 属于本扩展宿主
                const instanceId = randomUUID();
                try {
                    await writeLock({
                        extensionPid: process.pid,
                        serverPid: this._serverProcess.pid,
                        port: availablePort,
                        startedAt: Date.now(),
                        instanceId,
                    });
                    this._lockInstanceId = instanceId;
                } catch (lockErr) {
                    // lockfile 写失败不致命，但日志警告
                    console.warn("[OpenCodeService] 写 lockfile 失败:", lockErr);
                }

                // 进程退出时移除 lock + 注销 process hook
                {
                    const child = this._serverProcess;
                    const childPid = child.pid;
                    const cleanupHook = () => {
                        if (childPid) {
                            killProcessGroup(childPid, "SIGKILL");
                        }
                    };
                    process.once("exit", cleanupHook);
                    process.once("SIGINT", cleanupHook);
                    process.once("SIGTERM", cleanupHook);
                    child.once("exit", () => {
                        process.off("exit", cleanupHook);
                        process.off("SIGINT", cleanupHook);
                        process.off("SIGTERM", cleanupHook);
                        // 异步删 lock，不阻塞事件循环
                        removeLock(process.pid).catch((err) => {
                            console.warn("[OpenCodeService] removeLock 失败:", err);
                        });
                        this._lockInstanceId = null;
                    });
                }

                this._serverProcess.stdout?.on("data", (data) => {
                    const output = data.toString().trim();
                    if (output && DEBUG) {
                        console.log(`[OpenCode Server] ${output}`);
                    }
                });

                this._serverProcess.stderr?.on("data", (data) => {
                    const output = data.toString().trim();
                    if (output) {
                        log.error(`[OpenCode Server Error] ${output}`);
                    }
                });

                this._serverProcess?.once("exit", (code) => {
                    console.log(`[OpenCodeService] 服务器进程退出，code: ${code}`);
                });

                await this._waitForServerReady(availablePort);

                this._serverUrl = `http://127.0.0.1:${availablePort}`;
                console.log(`[OpenCodeService] 服务器启动成功: ${this._serverUrl}`);

                return this._serverUrl;
            } catch (error) {
                lastError = error instanceof Error ? error : new Error(String(error));
                console.log(
                    `[OpenCodeService] 端口 ${this._serverPort} 启动失败: ${lastError.message}`,
                );

                if (this._serverProcess) {
                    if (this._serverProcess.pid) {
                        killProcessGroup(this._serverProcess.pid, "SIGTERM");
                    }
                    this._serverProcess = null;
                    this._isManagedServer = false;
                    this._serverUrl = null;
                    // 启动失败也清掉 lockfile
                    try { await removeLock(process.pid); } catch { /* ignore */ }
                    this._lockInstanceId = null;
                }
            }
        }

        const range = getPortRange();
        throw new OpenCodeStartError(
            "OpenCodePortExhausted",
            `无法在端口范围 ${range.min}-${range.max} 内找到可用端口（已尝试 ${maxPortAttempts} 次）。\n` +
                `最后错误: ${lastError?.message ?? "未知"}\n\n` +
                `可在设置 claudeCodeGui.opencode.portRange 调整范围。`,
        );
    }

    /**
     * 等待服务器就绪
     * 使用 SDK 端点来检查服务器是否已准备好接受请求
     */
    private async _waitForServerReady(port: number, maxAttempts: number = 40): Promise<void> {
        const baseUrl = `http://127.0.0.1:${port}`;

        // Phase 1: 等待端口可达（HTTP 响应）
        let portReady = false;
        for (let i = 0; i < maxAttempts; i++) {
            try {
                const response = await fetch(`${baseUrl}/session?limit=1`, {
                    method: "GET",
                    signal: AbortSignal.timeout(2000),
                });

                // 只要能收到任何 HTTP 响应，就说明端口已可达
                console.log(
                    `[OpenCodeService] 健康检查响应: ${response.status} (尝试 ${i + 1}/${maxAttempts})`,
                );
                portReady = true;
                break;
            } catch (error) {
                if (i % 5 === 0) {
                    console.log(`[OpenCodeService] 等待服务器启动... (${i + 1}/${maxAttempts})`);
                }
            }

            await new Promise((resolve) => setTimeout(resolve, 500));
        }

        if (!portReady) {
            throw new Error(`服务器启动超时：${baseUrl}`);
        }

        // Phase 2: 等待 API 返回有效数据（配置加载完成）
        // 服务器端口可达后，仍需要时间加载 .opencode/ 配置、扫描 skills/agents 等
        const readinessAttempts = 15;
        for (let i = 0; i < readinessAttempts; i++) {
            try {
                const response = await fetch(`${baseUrl}/session?limit=1`, {
                    method: "GET",
                    signal: AbortSignal.timeout(2000),
                });

                if (response.ok) {
                    const text = await response.text();
                    // 确认返回的是有效 JSON（不是启动中的空响应）
                    if (text && (text.startsWith("[") || text.startsWith("{"))) {
                        console.log(`[OpenCodeService] 服务器就绪确认成功 (尝试 ${i + 1}/${readinessAttempts})`);
                        return;
                    }
                }
                // 非 200 响应也算就绪（说明服务器已启动，只是该端点返回了其他状态码）
                if (response.status === 404 || response.status === 401) {
                    console.log(`[OpenCodeService] 服务器就绪（状态码 ${response.status}）`);
                    return;
                }
            } catch {
                // Phase 2 中偶尔的网络错误，继续重试
            }

            if (i % 3 === 0) {
                console.log(`[OpenCodeService] 等待配置加载完成... (${i + 1}/${readinessAttempts})`);
            }
            await new Promise((resolve) => setTimeout(resolve, 300));
        }

        // 即使 Phase 2 验证未通过，也允许继续（不阻塞启动）
        console.warn("[OpenCodeService] 服务器就绪验证未完全通过，继续连接...");
    }

    /**
     * 停止 OpenCode 服务器
     */
    async stopServer(): Promise<void> {
        // Fix B-1-c: 去掉 _isManagedServer 门控，只要有进程就杀
        if (this._serverProcess) {
            console.log("[OpenCodeService] 正在停止 OpenCode 服务器");
            const pid = this._serverProcess.pid;

            if (pid) {
                killProcessGroup(pid, "SIGTERM");
            }

            await new Promise<void>((resolve) => {
                const timeout = setTimeout(() => {
                    if (this._serverProcess && pid) {
                        killProcessGroup(pid, "SIGKILL");
                    }
                    resolve();
                }, 5000);

                this._serverProcess?.once("exit", () => {
                    clearTimeout(timeout);
                    resolve();
                });
            });

            this._serverProcess = null;
            this._isManagedServer = false;
            console.log("[OpenCodeService] 服务器已停止");
        }
    }

    /**
     * 连接到 OpenCode 服务器（自动启动如果需要）
     */
    async connect(serverUrl?: string): Promise<void> {
        if (this._connectionStatus === OpenCodeConnectionStatus.CONNECTED) {
            return;
        }

        this._connectionStatus = OpenCodeConnectionStatus.CONNECTING;
        this.emit("connectionStatusChanged", OpenCodeConnectionStatus.CONNECTING);

        try {
            let url = serverUrl;

            // 如果没有提供 URL，自动启动服务器
            if (!url) {
                url = await this.startServer();
            }

            // 创建 SDK 客户端
            this._client = createOpencodeClient({
                baseUrl: url,
            });

            // 测试连接
            try {
                await this._client.session.list({ limit: 1 });
            } catch (error) {
                // 忽略认证错误，服务器在运行
                const errorMsg = error instanceof Error ? error.message : String(error);
                if (!errorMsg.includes("401")) {
                    throw error;
                }
            }

            this._connectionStatus = OpenCodeConnectionStatus.CONNECTED;
            this.emit("connectionStatusChanged", OpenCodeConnectionStatus.CONNECTED);
            this.emit("connected", { url });

            console.log(`[OpenCodeService] 已连接到服务器: ${url}`);
        } catch (error) {
            this._connectionStatus = OpenCodeConnectionStatus.ERROR;
            this.emit("connectionStatusChanged", OpenCodeConnectionStatus.ERROR);
            this.emit("error", error);

            const errorMsg = error instanceof Error ? error.message : String(error);
            vscode.window.showErrorMessage(`无法连接到 OpenCode 服务器: ${errorMsg}`);

            throw error;
        }
    }

    /**
     * 断开连接（但不停止服务器）
     * 服务器会一直运行，直到扩展卸载
     */
    async disconnect(): Promise<void> {
        // 停止 SSE 监听
        this._stopSSEListener();

        // 取消所有 session 正在进行的请求
        for (const controller of this._abortControllers.values()) {
            controller.abort();
        }
        this._abortControllers.clear();

        // 注意：不再停止服务器，服务器会一直运行直到扩展卸载
        // 这样可以避免在模式切换时重新启动服务器

        this._connectionStatus = OpenCodeConnectionStatus.DISCONNECTED;
        this.emit("connectionStatusChanged", OpenCodeConnectionStatus.DISCONNECTED);
        this._client = null;
    }

    /**
     * 完全关闭（包括服务器）
     * 只在扩展卸载时调用
     */
    async shutdown(): Promise<void> {
        await this.disconnect();
        if (this._isManagedServer) {
            await this.stopServer();
        }
    }

    /**
     * 重启 OpenCode 服务器
     * 用于强制重新加载配置文件（如 provider 配置）
     * @returns 服务器 URL
     */
    async restartServer(): Promise<string> {
        console.log("[OpenCodeService] 重启服务器以重新加载配置...");

        // 断开连接
        await this.disconnect();

        // 如果是我们管理的服务器，停止它
        if (this._isManagedServer) {
            await this.stopServer();
        }

        // 重新启动并连接
        const url = await this.startServer();
        await this.connect(url);

        console.log("[OpenCodeService] 服务器已重启，新 URL:", url);
        return url;
    }

    /**
     * 创建新会话
     * @param directory 工作目录
     * @param permissionRuleset 可选的权限规则集，用于预设权限决策
     */
    async createSession(
        directory: string,
        permissionRuleset?: Array<{
            permission: string;
            pattern: string;
            action: "allow" | "deny" | "ask";
        }>,
    ): Promise<string> {
        // 确保已连接
        if (this._connectionStatus !== OpenCodeConnectionStatus.CONNECTED) {
            await this.connect();
        }

        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 保存工作目录
        this._cwd = directory;
        console.log("[OpenCodeService] 正在创建会话，目录:", directory);

        // 暂存权限规则集，等会话创建成功后再存储到 Map
        const rulesetToStore = permissionRuleset && permissionRuleset.length > 0 ? permissionRuleset : null;
        if (rulesetToStore) {
            console.log("[OpenCodeService] 将应用权限规则集:", rulesetToStore);
        }

        try {
            // 使用 SDK 创建会话，传递 directory 和 permission 参数
            const result = await this._client.session.create({
                directory: directory,
                title: this._extractProjectName(directory),
                permission: permissionRuleset,
            });

            console.log("[OpenCodeService] SDK 返回:", result);

            // 检查是否有错误
            const error = (result as any).error;
            if (error) {
                const errorMsg = error instanceof Error
                    ? error.message
                    : (typeof error === 'object' ? JSON.stringify(error) : String(error));
                throw new Error(`创建会话失败: ${errorMsg}`);
            }

            // 检查返回数据
            const session = result.data as any;
            if (!session) {
                throw new Error("创建会话失败：服务器未返回有效数据");
            }

            const sessionId = session.id;
            console.log("[OpenCodeService] 会话 ID:", sessionId);

            if (!sessionId) {
                throw new Error("创建会话失败：未返回会话 ID");
            }

            // 保存会话信息
            const sessionInfo: OpenCodeSessionInfo = {
                sessionId,
                status: this._mapSessionStatus(session.status),
                directory,
                projectName: this._extractProjectName(directory),
                createdAt: Date.now(),
                updatedAt: Date.now(),
            };

            this._activeSessions.set(sessionId, sessionInfo);
            this._currentSessionId = sessionId;

            // 存储权限规则集到会话级 Map
            if (rulesetToStore) {
                this._sessionPermissionRulesets.set(sessionId, rulesetToStore);
                console.log("[OpenCodeService] 权限规则集已存储到会话:", sessionId);
            }

            console.log("[OpenCodeService] 会话信息已保存:", sessionInfo);

            // 开始监听 SSE 事件
            await this._startSSEListener();

            this.emit("sessionCreated", sessionInfo);
            return sessionId;
        } catch (error) {
            console.error("[OpenCodeService] 创建会话失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 发送消息
     * @param sessionId 会话 ID
     * @param content 消息内容
     * @param model 可选的模型配置（包含 providerID 和 modelID）
     * @param agent 可选的 Agent 名称
     * @param variant 可选的模型变体
     * @param files 可选的附件列表（图片、PDF 等）
     * @param promptMode 提示词模式（build/plan），根据 agent 模式自动推断
     */
    async sendMessage(
        sessionId: string,
        content: string,
        model?: { providerID: string; modelID: string },
        agent?: string,
        variant?: string,
        files?: Array<{ type: "file"; url: string; mediaType?: string; filename?: string }>,
        promptMode?: OpenCodePromptMode,
    ): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 重置停止标志，允许新的生成（Phase 2: per-session）
        this._setSessionFlag(sessionId, "generationStopped", false);
        // 设置消息发送中标志（Phase 2: per-session）
        this._setSessionFlag(sessionId, "messageSending", true);

        // 获取会话信息，如果不存在则尝试从服务器获取
        let sessionInfo = this._activeSessions.get(sessionId);
        if (!sessionInfo) {
            console.log("[OpenCodeService] 会话不在本地缓存，尝试从服务器获取:", sessionId);
            try {
                // 尝试从服务器获取会话信息
                const result = await this._client.session.get({ sessionID: sessionId });
                if (result.data) {
                    const session = result.data as any;
                    sessionInfo = {
                        sessionId: session.id,
                        status: OpenCodeSessionStatus.IDLE,
                        title: session.title || "Chat",
                        directory: session.directory || this._cwd || "",
                        createdAt: session.time?.created || Date.now(),
                        updatedAt: session.time?.updated || Date.now(),
                    };
                    // 添加到本地缓存
                    this._activeSessions.set(sessionId, sessionInfo);
                    console.log("[OpenCodeService] 会话信息已从服务器获取并缓存:", sessionId);
                } else {
                    throw new Error(`会话不存在: ${sessionId}`);
                }
            } catch (getError) {
                console.error("[OpenCodeService] 获取会话信息失败:", getError);
                throw new Error(`会话不存在: ${sessionId}`);
            }
        }

        try {
            // 构建 parts 数组
            const parts: Array<
                | { type: "text"; text: string }
                | { type: "file"; url: string; mime?: string; filename?: string }
            > = [];

            // 添加文本部分
            if (content.trim()) {
                parts.push({ type: "text", text: content });
            }

            // 添加文件附件
            if (files && files.length > 0) {
                for (const file of files) {
                    const mediaType = file.mediaType ?? "application/octet-stream";
                    const isImage = mediaType.startsWith("image/");
                    const isPdf = mediaType === "application/pdf";

                    if (isImage || isPdf) {
                        // 图片和 PDF 保持为 file 类型
                        parts.push({
                            type: "file",
                            url: file.url,
                            mime: mediaType,
                            filename: file.filename,
                        });
                    } else {
                        // 其他文件（文档、代码等）：解码 base64 并转为文本
                        const base64Match = file.url.match(/^data:[^;]+;base64,(.+)$/);
                        if (base64Match) {
                            try {
                                const fileContent = Buffer.from(base64Match[1], "base64").toString(
                                    "utf-8",
                                );
                                // 获取文件扩展名用于语法高亮
                                const ext = file.filename?.split(".").pop() || "text";
                                parts.push({
                                    type: "text",
                                    text: `\n\n📄 **文件: ${file.filename || "附件"}**\n\`\`\`${ext}\n${fileContent}\n\`\`\`\n`,
                                });
                                console.log("[OpenCodeService] 文档文件转为文本:", file.filename);
                            } catch (decodeError) {
                                console.warn(
                                    "[OpenCodeService] 文件解码失败，尝试作为 file 发送:",
                                    file.filename,
                                    decodeError,
                                );
                                parts.push({
                                    type: "file",
                                    url: file.url,
                                    mime: mediaType,
                                    filename: file.filename,
                                });
                            }
                        } else {
                            // 不是 base64 格式，作为 file 发送
                            parts.push({
                                type: "file",
                                url: file.url,
                                mime: mediaType,
                                filename: file.filename,
                            });
                        }
                    }
                }
                console.log("[OpenCodeService] 添加附件:", files.length, "个文件");
            }

            // 构建 promptAsync 参数
            const promptParams: any = {
                sessionID: sessionId,
                parts,
                directory: this._cwd || sessionInfo?.directory || "",
            };

            // 如果指定了模型，添加到请求中
            if (model) {
                promptParams.model = {
                    providerID: model.providerID,
                    modelID: model.modelID,
                };
                console.log("[OpenCodeService] 使用指定模型:", model);
            }

            // 如果指定了 Agent，添加到请求中
            if (agent) {
                promptParams.agent = agent;
                console.log("[OpenCodeService] 使用指定 Agent:", agent);
            }

            // 如果指定了变体，添加到请求中
            if (variant) {
                promptParams.variant = variant;
                console.log("[OpenCodeService] 使用指定变体:", variant);
            }

            console.log("[OpenCodeService] 发送消息参数:", {
                sessionId,
                partsCount: parts.length,
                hasFiles: !!(files && files.length > 0),
                model,
                agent,
                variant,
                promptMode: promptMode || DEFAULT_OPENCODE_PROMPT_MODE,
            });

            // 确保 SSE 监听器正在运行（停止后重新发送消息时需要重新启动）
            if (!this._eventController) {
                console.log("[OpenCodeService] 重新启动 SSE 监听器");
                await this._startSSEListener();
            }

            // 获取系统提示词（根据 agent 模式自动推断）
            const effectivePromptMode = promptMode || DEFAULT_OPENCODE_PROMPT_MODE;
            const systemPrompt = getOpenCodeSystemPrompt(effectivePromptMode);

            // 添加系统提示词到请求中
            promptParams.system = systemPrompt;

            // 输出日志
            console.log("[OpenCodeService] 系统提示词模式:", effectivePromptMode);
            console.log(
                "[OpenCodeService] 用户消息内容:",
                content?.substring(0, 500) + (content && content.length > 500 ? "..." : ""),
            );
            console.log("[OpenCodeService] 用户消息长度:", content?.length || 0, "字符");
            if (parts.length > 1) {
                console.log("[OpenCodeService] 附加 parts 数量:", parts.length - 1);
            }

            // 使用 SDK 发送消息（带超时控制）
            // 注意：流式请求通过 SSE 事件返回，promptAsync 只负责发起请求
            // 超时主要防止网络问题导致的长时间等待
            const timeoutPromise = new Promise<never>((_, reject) => {
                setTimeout(() => {
                    reject(new Error(`请求超时（${this._promptTimeoutMs / 1000}秒）- 请检查网络连接或后端服务状态`));
                }, this._promptTimeoutMs);
            });

            await Promise.race([
                this._client.session.promptAsync(promptParams),
                timeoutPromise
            ]);

            // 消息发送成功，重置首次发送标志（Phase 2: per-session）
            this._setSessionFlag(sessionId, "messageSending", false);

            // 更新会话状态
            if (sessionInfo) {
                sessionInfo.status = OpenCodeSessionStatus.RUNNING;
                sessionInfo.updatedAt = Date.now();
                this.emit("sessionStatusChanged", sessionInfo);
            }
        } catch (error) {
            // 检查是否是中止错误（AbortError、MessageAbortedError 等）
            // 中止错误通常是正常操作（如停止生成、切换会话等），不应显示错误弹窗
            const errorName = (error as any)?.name || "";
            const isAbortError =
                errorName === "AbortError" ||
                errorName === "MessageAbortedError" ||
                errorName?.includes("Abort") ||
                (error as any)?.message?.includes("aborted") ||
                (error as any)?.message?.includes("timeout");

            if (isAbortError) {
                // 检查是否是用户主动中止
                const isUserInitiated = this._getSessionFlag(sessionId, "generationStopped");
                // 检查是否是首次发送时的系统中止（消息正在发送中，还没有收到任何响应）
                const isFirstMessageAbort = this._getSessionFlag(sessionId, "messageSending");
                console.log("[OpenCodeService] sendMessage 中止错误，用户主动:", isUserInitiated, "首次发送中止:", isFirstMessageAbort);

                if (isUserInitiated) {
                    // 用户主动中止，不显示错误
                    console.log("[OpenCodeService] sendMessage 用户主动中止，不显示错误弹窗");
                    if (sessionInfo) {
                        sessionInfo.status = OpenCodeSessionStatus.IDLE;
                        sessionInfo.updatedAt = Date.now();
                        this.emit("sessionStatusChanged", sessionInfo);
                    }
                    return;
                }

                if (isFirstMessageAbort) {
                    // 首次发送消息时的系统中止，静默处理（可能是会话创建后立即发送的竞争条件）
                    console.log("[OpenCodeService] sendMessage 首次发送时系统中止，静默处理（不显示错误弹窗）");
                    this._setSessionFlag(sessionId, "messageSending", false); // 重置标志
                    if (sessionInfo) {
                        sessionInfo.status = OpenCodeSessionStatus.IDLE;
                        sessionInfo.updatedAt = Date.now();
                        this.emit("sessionStatusChanged", sessionInfo);
                    }
                    // 发出 sessionIdle 事件，让前端重置状态
                    this.emit("sessionIdle", {
                        sessionId,
                        reason: "aborted",
                        message: "首次发送时连接中断，请重试",
                    });
                    return;
                }
                // 系统自动中止，继续抛出错误让外层处理
                console.log("[OpenCodeService] sendMessage 系统自动中止，继续处理错误");
            }

            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 停止会话
     * 停止当前 AI 回复和工具调用
     */
    async stopSession(sessionId: string): Promise<void> {
        console.log("[OpenCodeService] stopSession 被调用，sessionId:", sessionId);

        if (!this._client) {
            console.warn("[OpenCodeService] stopSession: 客户端未连接，无法停止会话");
            return;
        }

        // 设置停止标志（Phase 2: per-session），阻止该 session 后续事件处理
        this._setSessionFlag(sessionId, "generationStopped", true);

        const sessionInfo = this._activeSessions.get(sessionId);
        console.log("[OpenCodeService] stopSession: sessionInfo 存在:", !!sessionInfo);

        console.log("[OpenCodeService] 正在停止会话:", sessionId);

        // Phase 2: 不再停止 SSE 监听 —— 全局 SSE 流为所有 session 共享
        // this._stopSSEListener();  ← 已删除

        // 如果有正在进行的请求，使用 AbortController 取消（Phase 2: per-session）
        const controller = this._abortControllers.get(sessionId);
        if (controller) {
            console.log("[OpenCodeService] 正在中止请求...");
            controller.abort();
            this._abortControllers.delete(sessionId);
        }

        // 获取 directory - 不再依赖 sessionInfo 必须存在
        const directory = sessionInfo?.directory || this._cwd || undefined;

        try {
            console.log("[OpenCodeService] 调用 session.abort，参数:", { sessionID: sessionId, directory });
            await this._client.session.abort({ sessionID: sessionId, directory });

            // 更新会话状态（如果存在）
            if (sessionInfo) {
                sessionInfo.status = OpenCodeSessionStatus.IDLE;
                sessionInfo.updatedAt = Date.now();
                this.emit("sessionStatusChanged", sessionInfo);
            }

            console.log("[OpenCodeService] 会话已停止:", sessionId);
        } catch (error) {
            console.error("[OpenCodeService] 停止会话失败:", error);
            // 不再抛出错误，避免影响前端状态
        }

        // Phase 5: if a team is active, close its lifecycle so the UI can
        // clear the progress bar and mode tag.
        this._endActiveTeam("user-stopped");
    }

    /**
     * 删除会话
     */
    async deleteSession(sessionId: string): Promise<void> {
        if (!this._client) {
            return;
        }

        // Phase 2: 不再停止 SSE 监听（全局流为所有 session 共享）
        // 清理该 session 的本地状态
        this._clearSessionState(sessionId);

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        try {
            await this._client.session.delete({ sessionID: sessionId, directory });

            this._activeSessions.delete(sessionId);
            if (this._currentSessionId === sessionId) {
                this._currentSessionId = null;
            }

            // 清理会话的权限缓存
            this.clearSessionPermissionCache(sessionId);

            this.emit("sessionDeleted", sessionId);
        } catch (error) {
            this.emit("error", error);
        }
    }

    /**
     * 静默删除会话（不触发 sessionDeleted 事件）
     * 用于 clearSession 操作，避免前端重复处理
     */
    async deleteSessionSilent(sessionId: string): Promise<void> {
        if (!this._client) {
            return;
        }

        // Phase 2: 不再停止 SSE 监听（全局流为所有 session 共享）
        // 清理该 session 的本地状态
        this._clearSessionState(sessionId);

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        await this._client.session.delete({ sessionID: sessionId, directory });

        // 清理内部状态，但不触发事件
        this._activeSessions.delete(sessionId);
        if (this._currentSessionId === sessionId) {
            this._currentSessionId = null;
        }

        // 清理会话的权限缓存
        this.clearSessionPermissionCache(sessionId);
    }

    /**
     * 获取所有会话的状态（running/idle/retry）
     */
    async getSessionStatuses(): Promise<Record<string, string>> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.session.status({
                directory: this._cwd || undefined,
            });

            // 检查是否有错误
            const error = (result as any).error;
            if (error) {
                const errorMsg = error instanceof Error
                    ? error.message
                    : (typeof error === 'object' ? JSON.stringify(error) : String(error));
                throw new Error(`获取会话状态失败: ${errorMsg}`);
            }

            // 检查返回数据
            if (!result.data) {
                console.warn("[OpenCodeService] getSessionStatuses: result.data is undefined");
                return {};
            }

            // 将 SessionStatus 对象转换为字符串
            const statuses = result.data as Record<string, { type: string }>;
            const resultStatuses: Record<string, string> = {};
            for (const [sessionId, status] of Object.entries(statuses)) {
                resultStatuses[sessionId] = status?.type || "idle";
            }
            return resultStatuses;
        } catch (error) {
            // fetch 失败通常是服务器正在启动/重启，属于正常现象，不 emit error 给用户
            // withRetry 会自动重试，handler catch 负责最终失败的错误展示
            console.error("[OpenCodeService] 获取会话状态失败:", error);
            throw error;
        }
    }

    /**
     * 获取会话的消息列表（用于加载历史消息）
     * @param sessionId 会话 ID
     * @param limit 可选，限制返回的消息数量（用于分页加载）
     */
    async getSessionMessages(sessionId: string, limit?: number): Promise<any[]> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const params: any = {
                sessionID: sessionId,
                directory: this._cwd || undefined,
            };
            if (limit) {
                params.limit = limit;
            }

            const result = await this._client.session.messages(params);

            if (result.error) {
                throw new Error(`获取会话消息失败: ${result.error}`);
            }

            return result.data ?? [];
        } catch (error) {
            console.error("[OpenCodeService] 获取会话消息失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 从服务器获取单个会话的详细信息
     * @param sessionId 会话 ID
     * @returns 会话信息，如果不存在返回 null
     */
    async getSession(sessionId: string): Promise<any | null> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log("[OpenCodeService] 获取会话详情:", sessionId);
            const result = await this._client.session.get({
                sessionID: sessionId,
                directory: this._cwd || undefined,
            });

            if (result.error) {
                console.warn("[OpenCodeService] 获取会话详情失败:", result.error);
                return null;
            }

            return result.data ?? null;
        } catch (error) {
            console.error("[OpenCodeService] 获取会话详情失败:", error);
            return null;
        }
    }

    /**
     * 重命名会话（更新标题）
     * @param sessionId 会话 ID
     * @param title 新标题
     */
    async renameSession(sessionId: string, title: string): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        try {
            console.log("[OpenCodeService] 重命名会话:", sessionId, "新标题:", title);
            await this._client.session.update({
                sessionID: sessionId,
                title,
                directory,
            });

            // 更新本地缓存
            if (sessionInfo) {
                sessionInfo.title = title;
                sessionInfo.updatedAt = Date.now();
                this._activeSessions.set(sessionId, sessionInfo);
            }

            console.log("[OpenCodeService] 会话已重命名:", sessionId);
            this.emit("sessionRenamed", { sessionId, title });
        } catch (error) {
            console.error("[OpenCodeService] 重命名会话失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 删除消息
     * @param sessionId 会话 ID
     * @param messageId 消息 ID
     */
    async deleteMessage(sessionId: string, messageId: string): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        try {
            console.log("[OpenCodeService] 删除消息:", { sessionId, messageId });
            await this._client.session.deleteMessage({
                sessionID: sessionId,
                messageID: messageId,
                directory,
            });

            console.log("[OpenCodeService] 消息已删除:", messageId);
            // 注意：不在这里发出事件，由 SSE 的 message.removed 事件触发
        } catch (error) {
            console.error("[OpenCodeService] 删除消息失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 删除消息中的某个部分
     * @param sessionId 会话 ID
     * @param messageId 消息 ID
     * @param partId 部分 ID
     */
    async deleteMessagePart(sessionId: string, messageId: string, partId: string): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        try {
            console.log("[OpenCodeService] 删除消息部分:", { sessionId, messageId, partId });
            await this._client.part.delete({
                sessionID: sessionId,
                messageID: messageId,
                partID: partId,
                directory,
            });

            console.log("[OpenCodeService] 消息部分已删除:", partId);
            // 注意：不在这里发出事件，由 SSE 的 message.part.removed 事件触发
        } catch (error) {
            console.error("[OpenCodeService] 删除消息部分失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 获取会话的文件差异
     * @param sessionId 会话 ID
     * @returns 文件差异列表
     */
    async getSessionDiff(sessionId: string): Promise<any[]> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        try {
            console.log("[OpenCodeService] 获取会话文件差异:", sessionId);
            const result = await this._client.session.diff({
                sessionID: sessionId,
                directory,
            });

            if (result.error) {
                throw new Error(`获取文件差异失败: ${result.error}`);
            }

            return result.data ?? [];
        } catch (error) {
            console.error("[OpenCodeService] 获取文件差异失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 获取会话信息（从本地缓存）
     */
    getSessionInfo(sessionId: string): OpenCodeSessionInfo | undefined {
        return this._activeSessions.get(sessionId);
    }

    /**
     * 响应权限请求
     * @param sessionId 会话 ID（用于获取 directory）
     * @param permissionId 权限请求 ID（requestID）
     * @param decision 决策类型
     * @param message 可选的消息
     * @param permissionName 权限名称（用于缓存"始终允许"决策）
     * @param pattern 权限模式（用于缓存"始终允许"决策）
     */
    async respondToPermission(
        sessionId: string,
        permissionId: string,
        decision: "once" | "always" | "reject",
        message?: string,
        permissionName?: string,
        pattern?: string,
    ): Promise<void> {
        console.log("[OpenCodeService] respondToPermission:", { sessionId, permissionId, decision, message, permissionName, pattern });

        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 如果是"始终允许"决策，添加到缓存
        if (decision === "always" && permissionName) {
            const cacheKey = this._buildPermissionCacheKey(sessionId, permissionName, pattern || "*");
            this._sessionAlwaysAllowedPermissions.set(cacheKey, true);
            console.log("[OpenCodeService] 已缓存始终允许权限:", cacheKey);
        }

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        try {
            // 使用 SDK 的 permission.reply 方法
            const result = await this._client.permission.reply({
                requestID: permissionId,
                directory: directory,
                reply: decision,
                message: message,
            });

            if (result.error) {
                throw new Error(`响应权限失败: ${result.error}`);
            }

            console.log("[OpenCodeService] 权限响应成功:", result.data);
        } catch (error) {
            console.error("[OpenCodeService] 响应权限失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 构建权限缓存键
     */
    private _buildPermissionCacheKey(sessionId: string, permissionName: string, pattern: string): string {
        return `${sessionId}:${permissionName}:${pattern}`;
    }

    /**
     * 检查权限是否已被"始终允许"
     * @param sessionId 会话 ID
     * @param permissionName 权限名称
     * @param pattern 权限模式
     * @returns 是否已允许
     */
    isPermissionAlwaysAllowed(sessionId: string, permissionName: string, pattern: string = "*"): boolean {
        // 先检查精确匹配
        const exactKey = this._buildPermissionCacheKey(sessionId, permissionName, pattern);
        if (this._sessionAlwaysAllowedPermissions.get(exactKey)) {
            return true;
        }

        // 再检查通配符匹配（pattern 为 "*" 的情况）
        if (pattern !== "*") {
            const wildcardKey = this._buildPermissionCacheKey(sessionId, permissionName, "*");
            if (this._sessionAlwaysAllowedPermissions.get(wildcardKey)) {
                return true;
            }
        }

        return false;
    }

    /**
     * 根据配置的权限规则集评估权限请求
     * 使用 findLast 逻辑：从后向前查找，最后匹配的规则优先级最高
     *
     * @param sessionId 会话 ID（用于获取该会话的权限规则集）
     * @param permissionName 权限名称（如 "Bash", "Edit", "Read"）
     * @param pattern 匹配模式（如具体命令或文件路径）
     * @returns 匹配到的 action ("allow" | "deny" | "ask")，如果没有规则匹配返回 undefined
     */
    private evaluatePermissionRuleset(
        sessionId: string,
        permissionName: string,
        pattern: string = "*",
    ): "allow" | "deny" | "ask" | undefined {
        const ruleset = this._sessionPermissionRulesets.get(sessionId);
        if (!ruleset || ruleset.length === 0) {
            return undefined;
        }

        // 标准化权限名称（统一为小写进行比较）
        const normalizedPermission = permissionName.toLowerCase();

        // 使用 findLast 逻辑：从后向前遍历，最后匹配的规则优先级最高
        for (let i = ruleset.length - 1; i >= 0; i--) {
            const rule = ruleset[i];
            const rulePermission = rule.permission.toLowerCase();

            // 检查权限名称匹配（通配符 "*" 匹配所有权限）
            if (rulePermission === "*" || rulePermission === normalizedPermission) {
                // 检查模式匹配
                if (this.matchPermissionPattern(pattern, rule.pattern)) {
                    console.log(`[OpenCodeService] 权限规则匹配: ${rule.permission}:${rule.pattern} -> ${rule.action} (匹配 ${permissionName}:${pattern})`);
                    return rule.action;
                }
            }
        }

        return undefined;
    }

    /**
     * 匹配权限模式
     * 支持通配符 "*" 匹配
     */
    private matchPermissionPattern(value: string, pattern: string): boolean {
        if (pattern === "*") {
            return true;
        }

        // 将通配符模式转换为正则表达式
        const regexPattern = pattern
            .replace(/[.+?^${}()|[\]\\]/g, "\\$&")
            .replace(/\*/g, ".*");

        const regex = new RegExp(`^${regexPattern}$`, "i");
        return regex.test(value);
    }

    /**
     * 清除会话的权限缓存
     */
    clearSessionPermissionCache(sessionId: string): void {
        // 清除运行时权限缓存
        for (const key of this._sessionAlwaysAllowedPermissions.keys()) {
            if (key.startsWith(`${sessionId}:`)) {
                this._sessionAlwaysAllowedPermissions.delete(key);
            }
        }
        // 清除权限规则集
        this._sessionPermissionRulesets.delete(sessionId);
        console.log("[OpenCodeService] 已清除会话权限缓存和规则集:", sessionId);
    }

    /**
     * 响应问题询问
     * @param sessionId 会话 ID（未使用，保留用于兼容性）
     * @param questionId 问题请求 ID
     * @param answers 答案数组，每个元素是一个问题的答案列表
     */
    async respondToQuestion(
        sessionId: string,
        questionId: string,
        answers: Array<Array<string>>,
    ): Promise<void> {
        console.log("[OpenCodeService] respondToQuestion:", { sessionId, questionId, answers });

        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        console.log("[OpenCodeService] respondToQuestion directory:", directory);

        try {
            // 使用 SDK 的 question.reply 方法
            // 必须传递 directory 参数，否则 OpenCode 服务器无法正确路由请求
            const result = await this._client.question.reply({
                requestID: questionId,
                directory: directory,
                answers: answers,
            });

            if (result.error) {
                throw new Error(`响应问题失败: ${result.error}`);
            }

            console.log("[OpenCodeService] 问题回答成功:", result.data);
        } catch (error) {
            console.error("[OpenCodeService] 响应问题失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 获取可用的模型 providers 列表
     * 包含 source 字段表示认证来源
     */
    async getProviders(): Promise<{
        providers: Array<{
            id: string;
            name: string;
            models: Record<string, { name: string; capabilities?: { reasoning?: boolean } }>;
            source?: "env" | "api" | "oauth" | "custom" | "config";
        }>;
        defaults: Record<string, string>;
    }> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.config.providers({ directory: this._cwd || undefined });
            const data = result.data as any;
            if (!data) {
                console.warn("[OpenCodeService] getProviders: result.data is undefined");
                return { providers: [], defaults: {} };
            }
            const providers = data.providers ?? [];
            // 工作目录的 opencode.json 可能没有 providers 配置（只有 permission/compaction 等）
            // 此时退回全局配置（directory: undefined），否则模型选择器为空，无法发消息
            if (providers.length === 0 && this._cwd) {
                console.log("[OpenCodeService] getProviders: 工作目录无 providers，退回全局配置");
                const globalResult = await this._client.config.providers({ directory: undefined });
                const globalData = globalResult.data as any;
                return {
                    providers: globalData?.providers ?? [],
                    defaults: globalData?.default ?? {},
                };
            }
            return {
                providers,
                defaults: data.default ?? {},
            };
        } catch (error) {
            // fetch 失败通常是服务器正在启动/重启，属于正常现象，不 emit error 给用户
            console.error("[OpenCodeService] getProviders error:", error);
            // withRetry 会自动重试，handler catch 负责最终失败的错误展示
            throw error;
        }
    }

    /**
     * 获取所有 provider 的认证方法
     */
    async getProviderAuthMethods(): Promise<Record<string, Array<{ type: "oauth" | "api"; label: string }>>> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.provider.auth({ directory: this._cwd || undefined });
            return result.data as Record<string, Array<{ type: "oauth" | "api"; label: string }>>;
        } catch (error) {
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 更新 provider 的配置（用于多字段配置）
     * 包括 API key 认证和配置选项（如 baseURL, region 等）
     * @param providerId Provider ID
     * @param config 配置对象，包含 auth（可选）和 options（可选）
     */
    async updateProviderConfig(
        providerId: string,
        config: {
            /** API key 或认证信息 */
            auth?: { type: "api"; key: string };
            /** 配置选项，如 baseURL, region, profile 等 */
            options?: Record<string, string>;
        }
    ): Promise<boolean> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log("[OpenCodeService] 更新 provider 配置:", providerId, config);

            // 1. 设置认证信息（如果有）
            if (config.auth) {
                await this._client.auth.set({
                    path: { id: providerId },
                    body: { type: config.auth.type, key: config.auth.key },
                    query: { directory: this._cwd || undefined },
                } as any);
                console.log("[OpenCodeService] 已设置 provider 认证:", providerId);
            }

            // 2. 设置配置选项（如果有）
            if (config.options && Object.keys(config.options).length > 0) {
                await this._client.global.config.update({
                    config: {
                        provider: {
                            [providerId]: { options: config.options },
                        },
                    },
                });
                console.log("[OpenCodeService] 已设置 provider 配置选项:", providerId, config.options);
            }

            // 3. 强制服务器重新加载配置
            await this._client.global.dispose();
            console.log("[OpenCodeService] 已刷新服务器配置");

            return true;
        } catch (error) {
            console.error("[OpenCodeService] 更新 provider 配置失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 设置 provider 的 API key 认证
     */
    async setProviderApiKey(providerId: string, apiKey: string): Promise<boolean> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.auth.set({
                path: { id: providerId },
                body: { type: "api", key: apiKey },
                query: { directory: this._cwd || undefined },
            } as any);
            return result.data as boolean;
        } catch (error) {
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 启动 provider 的 OAuth 授权流程
     * 返回授权 URL 供前端打开浏览器
     */
    async startProviderOAuth(providerId: string, methodIndex: number = 0): Promise<{
        authorizationUrl: string;
        instructions: string;
    }> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.provider.oauth.authorize({
                path: { id: providerId },
                body: { method: methodIndex },
                query: { directory: this._cwd || undefined },
            } as any);
            const data = result.data as { url: string; method: string; instructions: string };
            return {
                authorizationUrl: data.url || "",
                instructions: data.instructions || "",
            };
        } catch (error) {
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 完成 OAuth 授权流程（使用授权码回调）
     */
    async completeProviderOAuth(providerId: string, methodIndex: number = 0, code?: string): Promise<boolean> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            // 使用 callback 方法完成 OAuth 流程
            const result = await this._client.provider.oauth.callback({
                path: { id: providerId },
                body: { method: methodIndex, code },
                query: { directory: this._cwd || undefined },
            } as any);
            return result.data as boolean;
        } catch (error) {
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 获取配置数据
     */
    async getConfig(): Promise<{
        model?: string;
        smallModel?: string;
        defaultAgent?: string;
        compaction?: { auto?: boolean; reserved?: number };
    }> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.config.get({ directory: this._cwd || undefined });

            // 检查是否有错误
            const error = (result as any).error;
            if (error) {
                const errorMsg = error instanceof Error
                    ? error.message
                    : (typeof error === 'object' ? JSON.stringify(error) : String(error));
                throw new Error(`获取配置失败: ${errorMsg}`);
            }

            // 检查返回数据
            if (!result.data) {
                console.warn("[OpenCodeService] getConfig: result.data is undefined");
                return {};
            }

            const data = result.data as any;
            return {
                model: data.model,
                smallModel: data.small_model,
                defaultAgent: data.default_agent,
                compaction: data.compaction
                    ? { auto: data.compaction.auto, reserved: data.compaction.reserved }
                    : undefined,
            };
        } catch (error) {
            // fetch 失败通常是服务器正在启动/重启，属于正常现象，不 emit error 给用户
            console.error("[OpenCodeService] 获取配置失败:", error);
            // withRetry 会自动重试，handler catch 负责最终失败的错误展示
            throw error;
        }
    }

    /**
     * 获取 VCS 信息（Git 分支等）
     */
    async getVcsInfo(): Promise<{ branch: string }> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.vcs.get({ directory: this._cwd || undefined });

            // 检查是否有错误
            const error = (result as any).error;
            if (error) {
                const errorMsg = error instanceof Error
                    ? error.message
                    : (typeof error === 'object' ? JSON.stringify(error) : String(error));
                throw new Error(`获取 VCS 信息失败: ${errorMsg}`);
            }

            // 检查返回数据
            if (!result.data) {
                console.warn("[OpenCodeService] getVcsInfo: result.data is undefined");
                return { branch: "" };
            }

            const data = result.data as any;
            return { branch: data.branch ?? "" };
        } catch (error) {
            // fetch 失败通常是服务器正在启动/重启，属于正常现象，不 emit error 给用户
            console.error("[OpenCodeService] 获取 VCS 信息失败:", error);
            // withRetry 会自动重试，handler catch 负责最终失败的错误展示
            throw error;
        }
    }

    /**
     * 获取可用的 Agent 列表
     */
    async getAgents(): Promise<
        Array<{
            name: string;
            title?: string;
            description?: string;
            mode?: string;
            hidden?: boolean;
            builtIn?: boolean;
            color?: string;
            model?: { providerID: string; modelID: string };
            variant?: string;
        }>
    > {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.app.agents();
            const data = (result.data ?? []) as any[];
            console.log("[OpenCodeService] getAgents 原始数据:", JSON.stringify(data, null, 2));

            // Team 模式白名单过滤（manifest-driven）
            // - 非 team 模式（manifest=null）：taskPatterns=["*"]，退化为现状
            // - team 模式：非 builtIn agent 必须在 manifest.installed_agents ∪ userAllow.agents 内
            // - builtIn === true：豁免白名单（否则 general-purpose 等内置 agent 在 team 下失效）
            const manifest = await readCannbotManifest(this._cwd || process.cwd());
            const userAllow = await readUserAllowlist();
            const { taskPatterns } = computeAllowList(manifest, userAllow);

            // 过滤：非隐藏 + (primary/all 模式 或 内置 agent) + (builtIn 豁免 或 命中白名单)
            return data
                .filter((a) => !a.hidden && ((a.mode === "primary" || a.mode === "all") || a.builtIn))
                .filter((a) => a.builtIn === true || matchAny(a.name, taskPatterns))
                .map((a) => ({
                    name: a.name,
                    title: a.title,
                    description: a.description,
                    mode: a.mode,
                    hidden: a.hidden,
                    builtIn: a.builtIn,
                    color: a.color,
                    model: a.model,
                    variant: a.variant,
                }));
        } catch (error) {
            // fetch 失败通常是服务器正在启动/重启，属于正常现象，不 emit error 给用户
            console.error("[OpenCodeService] 获取 Agent 列表失败:", error);
            // withRetry 会自动重试，handler catch 负责最终失败的错误展示
            throw error;
        }
    }

    /**
     * 获取所有项目列表
     */
    async listProjects(): Promise<Array<{
        id: string;
        name?: string;
        directory: string;
        createdAt?: string;
        updatedAt?: string;
    }>> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log("[OpenCodeService] 正在获取项目列表");
            const result = await this._client.project.list();
            const data = (result.data ?? []) as any[];
            console.log("[OpenCodeService] 项目列表结果:", data.length, "个项目");
            return data.map((p: any) => ({
                id: p.id,
                name: p.name,
                directory: p.directory,
                createdAt: p.createdAt,
                updatedAt: p.updatedAt,
            }));
        } catch (error) {
            console.error("[OpenCodeService] 获取项目列表失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 获取会话列表
     * @param options 可选的过滤参数
     */
    async listSessions(options?: {
        limit?: number;
        roots?: boolean;
        search?: string;
    }): Promise<Array<{
        id: string;
        title: string;
        directory: string;
        time: {
            created: number;
            updated: number;
        };
        status?: string;
    }>> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            // 构建 API 参数
            // 注意：不传递 directory 参数，这样会返回所有项目的会话
            const params: any = {
                limit: options?.limit,
                roots: options?.roots,
                search: options?.search,
                // 不传递 directory，获取所有项目的会话
            };

            console.log("[OpenCodeService] 正在获取会话列表:", params);
            const result = await this._client.session.list(params);
            const data = (result.data ?? []) as any[];
            console.log("[OpenCodeService] 会话列表结果:", data.length, "个会话", data.map((s: any) => ({ id: s.id, title: s.title })));
            return data.map((s: any) => ({
                id: s.id,
                title: s.title || "Chat",
                directory: s.directory || "",
                time: {
                    created: s.time?.created || Date.now(),
                    updated: s.time?.updated || Date.now(),
                },
                status: s.status,
            }));
        } catch (error) {
            console.error("[OpenCodeService] 获取会话列表失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 获取可用的命令列表
     */
    async getCommands(): Promise<
        Array<{
            name: string;
            description?: string;
            source: "command" | "mcp" | "skill";
        }>
    > {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log("[OpenCodeService] 正在获取命令列表，工作目录:", this._cwd);
            const result = await this._client.command.list({
                directory: this._cwd || undefined,
            });
            const data = (result.data ?? []) as any[];
            console.log("[OpenCodeService] 命令列表结果:", data);
            return data.map((cmd: any) => ({
                name: cmd.name,
                description: cmd.description,
                source: cmd.source || "command",
            }));
        } catch (error) {
            console.error("[OpenCodeService] 获取命令列表失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 搜索项目中的文件
     * 使用 OpenCode 的 /find/file 端点
     */
    async findFiles(query: string): Promise<string[]> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log("[OpenCodeService] 搜索文件:", query, "工作目录:", this._cwd);
            const result = await this._client.find.files({
                query,
                directory: this._cwd || undefined,
            });
            const data = (result.data ?? []) as string[];
            console.log("[OpenCodeService] 文件搜索结果:", data.length, "个文件");
            return data;
        } catch (error) {
            console.error("[OpenCodeService] 搜索文件失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 执行命令
     * 服务器端命令如 /init、/review 或用户定义的 skill 命令
     *
     * @param sessionId 会话 ID
     * @param command 命令名称（不含 / 前缀）
     * @param args 命令参数
     * @param isSkill 是否为 skill 命令（用于验证 skill 是否存在并注入 skill 内容）
     * @param promptMode 提示词模式（仅当 isSkill 为 true 时有效）
     */
    async executeCommand(
        sessionId: string,
        command: string,
        args: string = "",
        isSkill: boolean = false,
        promptMode?: OpenCodePromptMode,
    ): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 如果是 skill 命令，检查是否来自有效的 skills 目录
        let skillLocation: string | undefined;
        if (isSkill) {
            const validSkills = await this.getSkills();
            const skill = validSkills.find(s => s.name === command);
            if (!skill) {
                throw new Error(`Skill "${command}" 不存在或不属于 opencode 模式。请使用 opencode 模式的 skills。`);
            }
            skillLocation = skill.location;
        }

        // 重置停止标志，允许新的生成（Phase 2: per-session）
        this._setSessionFlag(sessionId, "generationStopped", false);
        // 设置消息发送中标志（Phase 2: per-session）
        this._setSessionFlag(sessionId, "messageSending", true);

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        // 确保 SSE 监听器正在运行（与 sendMessage 保持一致）
        if (!this._eventController) {
            console.log("[OpenCodeService] 执行命令前重新启动 SSE 监听器");
            await this._startSSEListener();
        }

        try {
            if (isSkill) {
                // Skill 命令：使用 promptAsync 发送消息（支持系统提示词 + skill 内容）
                const effectivePromptMode = promptMode || DEFAULT_OPENCODE_PROMPT_MODE;
                const baseSystemPrompt = getOpenCodeSystemPrompt(effectivePromptMode);

                // 读取 skill 的 SKILL.md 内容
                let skillContent = "";
                if (skillLocation) {
                    skillContent = await this._readSkillContent(skillLocation, command);
                }

                // 构建完整的系统提示词：基础提示词 + skill 内容
                const fullSystemPrompt = skillContent
                    ? `${baseSystemPrompt}\n\n${skillContent}`
                    : baseSystemPrompt;

                // 构建消息内容：/command args
                const messageContent = args ? `/${command} ${args}` : `/${command}`;

                console.log(`[OpenCodeService] 执行 skill 命令: /${command}`, args, "directory:", directory);
                console.log("[OpenCodeService] 系统提示词模式:", effectivePromptMode, "skill 内容长度:", skillContent.length);

                const promptParams: any = {
                    sessionID: sessionId,
                    directory,
                    parts: [{ type: "text", text: messageContent }],
                    system: fullSystemPrompt,
                };

                // 使用 SDK 发送消息（带超时控制）
                const timeoutPromise = new Promise<never>((_, reject) => {
                    setTimeout(() => {
                        reject(new Error(`请求超时（${this._promptTimeoutMs / 1000}秒）- 请检查网络连接或后端服务状态`));
                    }, this._promptTimeoutMs);
                });

                await Promise.race([
                    this._client.session.promptAsync(promptParams),
                    timeoutPromise
                ]);

                // 命令发送成功，重置首次发送标志（Phase 2: per-session）
                this._setSessionFlag(sessionId, "messageSending", false);
            } else {
                // 非 skill 命令：使用 command API
                console.log(`[OpenCodeService] 执行命令: /${command}`, args, "directory:", directory);
                await this._client.session.command({
                    sessionID: sessionId,
                    command,
                    arguments: args,
                    directory,
                });

                // 命令发送成功（command API），重置首次发送标志（Phase 2: per-session）
                this._setSessionFlag(sessionId, "messageSending", false);
            }
        } catch (error) {
            // 检查是否是中止错误
            const errorName = (error as any)?.name || "";
            const isAbortError =
                errorName === "AbortError" ||
                errorName === "MessageAbortedError" ||
                errorName?.includes("Abort") ||
                (error as any)?.message?.includes("aborted") ||
                (error as any)?.message?.includes("timeout");

            if (isAbortError) {
                const isUserInitiated = this._getSessionFlag(sessionId, "generationStopped");
                const isFirstMessageAbort = this._getSessionFlag(sessionId, "messageSending");
                console.log("[OpenCodeService] executeCommand 中止错误，用户主动:", isUserInitiated, "首次发送中止:", isFirstMessageAbort);

                if (isUserInitiated || isFirstMessageAbort) {
                    // 用户主动中止或首次发送时的系统中止，静默处理
                    console.log("[OpenCodeService] executeCommand 中止，静默处理");
                    this._setSessionFlag(sessionId, "messageSending", false);
                    return;
                }
            }

            console.error("[OpenCodeService] 执行命令失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 读取 skill 的 SKILL.md 内容
     * @param skillLocation skill 所在目录
     * @param skillName skill 名称
     * @returns SKILL.md 的内容（不含 frontmatter）
     */
    private async _readSkillContent(skillLocation: string, skillName: string): Promise<string> {
        const fs = await import("fs/promises");
        const path = await import("path");

        const skillMdPath = path.join(skillLocation, "SKILL.md");

        try {
            const content = await fs.readFile(skillMdPath, "utf-8");

            // 移除 YAML frontmatter（如果存在）
            let skillContent = content;
            if (skillContent.startsWith("---")) {
                const secondDashIndex = skillContent.indexOf("---", 3);
                if (secondDashIndex !== -1) {
                    skillContent = skillContent.slice(secondDashIndex + 3).trim();
                }
            }

            // 包装为 skill 上下文
            return `═══════════════════════════════════════════════════════════════
📋 SKILL: ${skillName}
═══════════════════════════════════════════════════════════════

${skillContent}`;
        } catch (error) {
            console.warn(`[OpenCodeService] 读取 skill 内容失败: ${skillMdPath}`, error);
            return "";
        }
    }

    /**
     * 获取可用的skills列表
     * 按优先级扫描多个目录（后扫描的覆盖先扫描的）：
     * 1. ~/.agents/skills/ - 共享 skills（最低优先级，所有工具共享）
     * 2. ~/.config/opencode/skills/ - 全局 OpenCode skills
     * 3. .opencode/skills/ - 项目级 OpenCode skills（最高优先级）
     * 同时合并 OpenCode 服务器返回的 skills
     */
    async getSkills(): Promise<
        Array<{
            name: string;
            description: string;
            location?: string;
            isSymlink?: boolean;
            symlinkTarget?: string;
        }>
    > {
        const fs = await import("fs/promises");
        const path = await import("path");
        const os = await import("os");

        const allSkills: Map<string, {
            name: string;
            description: string;
            location?: string;
            isSymlink?: boolean;
            symlinkTarget?: string;
        }> = new Map();

        // 1. 从 OpenCode 服务器获取 skills
        // 注意：过滤掉 .claude/skills 目录中的 skills，这些是 claude code 模式的 skills
        if (this._client) {
            try {
                const result = await this._client.app.skills();
                const data = (result.data ?? []) as any[];
                for (const skill of data) {
                    // 过滤掉 .claude/skills 目录中的 skills
                    const location = skill.location || "";
                    if (location.includes(".claude") || location.includes(".claude\\skills") || location.includes("/.claude/skills")) {
                        console.log(`[OpenCodeService] 跳过 .claude/skills 中的 skill: ${skill.name} (${location})`);
                        continue;
                    }
                    allSkills.set(skill.name, {
                        name: skill.name,
                        description: skill.description || "",
                        location: skill.location,
                    });
                }
                console.log("[OpenCodeService] 从服务器获取 skills:", allSkills.size);
            } catch (error) {
                console.error("[OpenCodeService] 从服务器获取skills列表失败:", error);
                // 继续尝试从本地获取
            }
        }

        const cwd = this._cwd || process.cwd();
        const homedir = os.homedir();

        // 定义扫描目录（按优先级从低到高排列）
        // 优先级说明：后扫描的覆盖先扫描的
        // 1. 共享 skills - 最低优先级，所有工具共享
        // 2. 全局 OpenCode skills - OpenCode 全局配置
        // 3. 项目级 OpenCode skills - 最高优先级，项目特定配置
        const skillDirectories = [
            {
                path: path.join(homedir, ".agents", "skills"),
                label: "共享 ~/.agents/skills/",
                priority: 1,
            },
            {
                path: path.join(homedir, ".config", "opencode", "skills"),
                label: "全局 ~/.config/opencode/skills/",
                priority: 2,
            },
            {
                path: path.join(cwd, ".opencode", "skills"),
                label: "项目 .opencode/skills/",
                priority: 3,
            },
        ];

        // 2. 按优先级扫描本地目录（后扫描的覆盖先扫描的）
        for (const dirInfo of skillDirectories) {
            try {
                const entries = await fs.readdir(dirInfo.path, { withFileTypes: true });
                let foundCount = 0;

                for (const entry of entries) {
                    if (!entry.isDirectory()) continue;

                    const skillName = entry.name;
                    const skillDir = path.join(dirInfo.path, skillName);
                    const skillMdPath = path.join(skillDir, "SKILL.md");

                    try {
                        await fs.access(skillMdPath);
                        // 解析 SKILL.md 获取元数据
                        const metadata = await this._parseSkillMarkdown(skillMdPath, skillName);

                        // 检测符号链接
                        const symlinkInfo = await this._getSymlinkInfo(skillDir);

                        // 后扫描的覆盖先扫描的（优先级更高）
                        const existing = allSkills.get(skillName);
                        if (existing) {
                            console.log(`[OpenCodeService] Skill "${skillName}" 被覆盖: ${existing.location} -> ${skillDir}`);
                        }

                        allSkills.set(skillName, {
                            name: metadata.name,
                            description: metadata.description || "",
                            location: skillDir,
                            isSymlink: symlinkInfo.isSymlink,
                            symlinkTarget: symlinkInfo.target,
                        });
                        foundCount++;
                    } catch {
                        // SKILL.md 不存在，跳过
                    }
                }

                if (foundCount > 0) {
                    console.log(`[OpenCodeService] 从 ${dirInfo.label} 发现 ${foundCount} 个 skills`);
                }
            } catch (error) {
                // 目录不存在或无法读取，忽略
                console.log(`[OpenCodeService] ${dirInfo.label} 不存在或无法读取`);
            }
        }

        console.log(`[OpenCodeService] 总共发现 ${allSkills.size} 个 skills`);

        // Team 模式白名单过滤（manifest-driven）
        // - 非 team 模式（manifest=null）：skillPatterns=["*"]，退化为现状
        // - team 模式：skill 必须在 manifest.installed_skills ∪ userAllow.skills 内
        // 注意：本过滤仅管 UI 展示；OpenCode server 端的 skill tool 触发由
        // enterTeamMode 写入的 .opencode/opencode.json.permission.skill 兜底（改动 2）。
        // 两层共存，不可二选一（见 R4-前置bug诊断.md L3）。
        const manifest = await readCannbotManifest(cwd);
        const userAllow = await readUserAllowlist();
        const { skillPatterns } = computeAllowList(manifest, userAllow);

        if (!manifest) {
            return Array.from(allSkills.values()); // 非 team：退化为现状
        }

        const filtered = Array.from(allSkills.values()).filter((s) =>
            matchAny(s.name, skillPatterns),
        );
        console.log(
            `[OpenCodeService] team 白名单过滤后 ${filtered.length} 个 skills` +
                `（patterns: ${JSON.stringify(skillPatterns)}）`,
        );
        return filtered;
    }

    /**
     * 解析 SKILL.md 文件，提取 frontmatter 元数据
     */
    private async _parseSkillMarkdown(
        filePath: string,
        defaultName: string
    ): Promise<{ name: string; description?: string }> {
        const fs = await import("fs/promises");
        const yaml = await import("js-yaml");

        try {
            const content = await fs.readFile(filePath, "utf-8");
            const frontmatterMatch = content.match(/^---\r?\n([\s\S]*?)\r?\n---/);

            let metadata: { name: string; description?: string } = {
                name: defaultName,
            };

            if (frontmatterMatch) {
                try {
                    const yamlContent = yaml.load(frontmatterMatch[1]) as Record<string, unknown>;
                    metadata = {
                        name: typeof yamlContent.name === "string" ? yamlContent.name : defaultName,
                        description: typeof yamlContent.description === "string"
                            ? yamlContent.description
                            : undefined,
                    };
                } catch (error) {
                    console.warn("[OpenCodeService] 解析 SKILL.md frontmatter 失败:", error);
                }
            }

            // 如果没有描述，尝试从内容中提取第一段
            if (!metadata.description) {
                const contentWithoutFrontmatter = content.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n?/, "");
                const firstParagraph = contentWithoutFrontmatter.split(/\r?\n\r?\n/)[0];
                if (firstParagraph && firstParagraph.trim()) {
                    // 移除 markdown 标题标记
                    const cleanText = firstParagraph.trim().replace(/^#+\s*/, "");
                    metadata.description = cleanText.slice(0, 200) + (cleanText.length > 200 ? "..." : "");
                }
            }

            return metadata;
        } catch (error) {
            console.warn("[OpenCodeService] 读取 SKILL.md 失败:", error);
            return { name: defaultName };
        }
    }

    /**
     * 获取目录的符号链接信息
     */
    private async _getSymlinkInfo(
        dirPath: string
    ): Promise<{ isSymlink: boolean; target?: string }> {
        const fs = await import("fs/promises");

        try {
            const stats = await fs.lstat(dirPath);
            if (stats.isSymbolicLink()) {
                const target = await fs.readlink(dirPath);
                return { isSymlink: true, target };
            }
        } catch {
            // 忽略错误
        }

        return { isSymlink: false };
    }

    /**
     * 从指定路径加载 skill
     * 支持目录和 zip 包两种格式
     * 将 skill 复制到项目的 .opencode/skills/ 目录
     */
    async loadSkillFromPath(skillPath: string): Promise<{
        success: boolean;
        skillName?: string;
        error?: string;
    }> {
        const fs = await import("fs/promises");
        const path = await import("path");
        const os = await import("os");

        try {
            // 1. 解析路径（支持 ~ 扩展）
            const expandedPath = skillPath.startsWith("~")
                ? path.join(os.homedir(), skillPath.slice(1))
                : skillPath;

            console.log("[OpenCodeService] 加载 skill:", expandedPath);

            // 2. 验证路径存在
            let stat;
            try {
                stat = await fs.stat(expandedPath);
            } catch {
                return { success: false, error: "路径不存在" };
            }

            // 3. 检查是 zip 文件还是目录
            const isZip = expandedPath.toLowerCase().endsWith(".zip");

            if (isZip) {
                // 处理 zip 文件
                if (!stat.isFile()) {
                    return { success: false, error: "zip 路径不是文件" };
                }
                return await this._loadSkillFromZip(expandedPath);
            } else {
                // 处理目录
                if (!stat.isDirectory()) {
                    return { success: false, error: "路径不是目录或 zip 文件" };
                }
                return await this._loadSkillFromDirectory(expandedPath);
            }
        } catch (error) {
            const errorMsg = error instanceof Error ? error.message : String(error);
            console.error("[OpenCodeService] 加载 skill 失败:", errorMsg);
            return {
                success: false,
                error: errorMsg,
            };
        }
    }

    /**
     * 从目录加载 skill
     */
    private async _loadSkillFromDirectory(expandedPath: string): Promise<{
        success: boolean;
        skillName?: string;
        error?: string;
    }> {
        const fs = await import("fs/promises");
        const path = await import("path");

        // 1. 验证 SKILL.md 存在
        const skillMdPath = path.join(expandedPath, "SKILL.md");
        try {
            await fs.access(skillMdPath);
        } catch {
            return { success: false, error: "目录中未找到 SKILL.md 文件" };
        }

        // 2. 获取 skill 名称
        const skillName = path.basename(expandedPath);

        // 3. 确保目标目录存在 - OpenCode 模式使用 .opencode/skills/
        const cwd = this._cwd || process.cwd();
        const targetDir = path.join(cwd, ".opencode", "skills", skillName);
        await fs.mkdir(path.dirname(targetDir), { recursive: true });

        // 4. 检查目标是否已存在
        try {
            await fs.access(targetDir);
            // 如果存在，先删除
            await fs.rm(targetDir, { recursive: true, force: true });
        } catch {
            // 不存在，继续
        }

        // 5. 复制 skill 目录
        await fs.cp(expandedPath, targetDir, { recursive: true });

        console.log("[OpenCodeService] Skill 已复制到:", targetDir);

        return { success: true, skillName };
    }

    /**
     * 从 zip 包加载 skill
     * zip 包必须包含 SKILL.md 文件
     * zip 包可以是以下结构之一:
     * 1. 根目录直接包含 SKILL.md
     * 2. 包含一个子目录，子目录中有 SKILL.md
     */
    private async _loadSkillFromZip(zipPath: string): Promise<{
        success: boolean;
        skillName?: string;
        error?: string;
    }> {
        const fs = await import("fs/promises");
        const path = await import("path");
        const os = await import("os");
        const AdmZip = (await import("adm-zip")).default;

        try {
            // 1. 解压 zip 到临时目录
            const tempDir = path.join(os.tmpdir(), `skill-${Date.now()}`);
            await fs.mkdir(tempDir, { recursive: true });

            console.log("[OpenCodeService] 解压 zip 到临时目录:", tempDir);

            const zip = new AdmZip(zipPath);
            zip.extractAllTo(tempDir, true);

            // 2. 查找 SKILL.md 文件
            const findSkillMd = async (dir: string): Promise<string | null> => {
                const entries = await fs.readdir(dir, { withFileTypes: true });

                // 先检查当前目录是否有 SKILL.md
                for (const entry of entries) {
                    if (entry.isFile() && entry.name.toLowerCase() === "skill.md") {
                        return dir;
                    }
                }

                // 如果当前目录没有，检查子目录（只检查一级）
                for (const entry of entries) {
                    if (entry.isDirectory()) {
                        const subDir = path.join(dir, entry.name);
                        const subEntries = await fs.readdir(subDir, { withFileTypes: true });
                        for (const subEntry of subEntries) {
                            if (subEntry.isFile() && subEntry.name.toLowerCase() === "skill.md") {
                                return subDir;
                            }
                        }
                    }
                }

                return null;
            };

            const skillDir = await findSkillMd(tempDir);
            if (!skillDir) {
                // 清理临时目录
                await fs.rm(tempDir, { recursive: true, force: true });
                return { success: false, error: "zip 包中未找到 SKILL.md 文件" };
            }

            // 3. 获取 skill 名称
            const skillName = path.basename(skillDir);
            if (!skillName || skillName === skillDir) {
                // 如果是根目录，使用 zip 文件名（去掉扩展名）
                const zipBasename = path.basename(zipPath, ".zip");
                const skillNameFromZip = zipBasename.replace(/[^a-zA-Z0-9-_]/g, "-");
                return { success: false, error: `无法确定 skill 名称，请确保 zip 包内的目录结构正确。建议使用: ${skillNameFromZip}/SKILL.md` };
            }

            // 4. 确保目标目录存在
            const cwd = this._cwd || process.cwd();
            const targetDir = path.join(cwd, ".opencode", "skills", skillName);
            await fs.mkdir(path.dirname(targetDir), { recursive: true });

            // 5. 检查目标是否已存在
            try {
                await fs.access(targetDir);
                // 如果存在，先删除
                await fs.rm(targetDir, { recursive: true, force: true });
            } catch {
                // 不存在，继续
            }

            // 6. 复制 skill 目录
            await fs.cp(skillDir, targetDir, { recursive: true });

            console.log("[OpenCodeService] Skill 已从 zip 解压到:", targetDir);

            // 7. 清理临时目录
            await fs.rm(tempDir, { recursive: true, force: true });

            return { success: true, skillName };
        } catch (error) {
            const errorMsg = error instanceof Error ? error.message : String(error);
            console.error("[OpenCodeService] 从 zip 加载 skill 失败:", errorMsg);
            return {
                success: false,
                error: `zip 解压失败: ${errorMsg}`,
            };
        }
    }

    /**
     * 删除指定的 skill
     * 同时删除本地文件系统（.opencode/skills）和 OpenCode 服务器上的 skill
     */
    async deleteSkill(skillName: string): Promise<{
        success: boolean;
        error?: string;
    }> {
        const fs = await import("fs/promises");
        const path = await import("path");
        const os = await import("os");

        try {
            const cwd = this._cwd || process.cwd();
            const homedir = os.homedir();

            // 定义所有可能的 skill 路径
            const skillPaths = [
                // .opencode/skills 目录（项目级别）
                path.join(cwd, ".opencode", "skills", skillName),
                path.join(cwd, ".opencode", "skills-disabled", skillName),
                // 全局共享 skills 目录
                path.join(homedir, ".agents", "skills", skillName),
                path.join(homedir, ".config", "opencode", "skills", skillName),
            ];

            let localDeleted = false;
            let serverDeleted = false;
            const errors: string[] = [];
            const deletedPaths: string[] = [];

            // 1. 删除本地文件系统中的 skill（遍历所有可能路径）
            for (const skillPath of skillPaths) {
                try {
                    const stat = await fs.lstat(skillPath);
                    const isSymlink = stat.isSymbolicLink();

                    if (isSymlink) {
                        // 符号链接：只删除链接本身，不删除源文件
                        await fs.unlink(skillPath);
                        console.log("[OpenCodeService] 已删除符号链接:", skillPath);
                    } else {
                        await fs.rm(skillPath, { recursive: true, force: true });
                        console.log("[OpenCodeService] 已删除 skill:", skillPath);
                    }
                    localDeleted = true;
                    deletedPaths.push(skillPath);
                } catch {
                    // 路径不存在，继续检查下一个
                }
            }

            // 2. 从 OpenCode 服务器删除 skill
            if (this._client) {
                try {
                    // 尝试调用服务器 API 删除 skill
                    // 注意：SDK 可能没有直接的 deleteSkill 方法，这里尝试使用通用方法
                    const result = await this._client.app.skills();
                    const serverSkills = (result.data ?? []) as any[];
                    const serverSkill = serverSkills.find((s: any) => s.name === skillName);

                    if (serverSkill) {
                        // 如果服务器上有这个 skill，尝试删除
                        // 由于 SDK 可能没有删除方法，这里先记录日志
                        // TODO: 当 SDK 支持删除方法时，调用删除 API
                        console.log("[OpenCodeService] 服务器上存在 skill:", skillName, "尝试删除");

                        // 尝试使用可能的删除方法
                        if (typeof (this._client.app as any).deleteSkill === "function") {
                            await (this._client.app as any).deleteSkill({ name: skillName });
                            serverDeleted = true;
                            console.log("[OpenCodeService] 已从服务器删除 skill:", skillName);
                        } else if (typeof (this._client.app as any).removeSkill === "function") {
                            await (this._client.app as any).removeSkill({ name: skillName });
                            serverDeleted = true;
                            console.log("[OpenCodeService] 已从服务器删除 skill:", skillName);
                        } else {
                            // SDK 没有删除方法，标记为跳过
                            console.log("[OpenCodeService] SDK 不支持删除 skill，跳过服务器删除");
                        }
                    } else {
                        console.log("[OpenCodeService] 服务器上不存在 skill:", skillName);
                    }
                } catch (serverError) {
                    const errorMsg = serverError instanceof Error ? serverError.message : String(serverError);
                    console.error("[OpenCodeService] 从服务器删除 skill 失败:", errorMsg);
                    errors.push(`服务器删除失败: ${errorMsg}`);
                }
            }

            // 3. 判断结果
            if (!localDeleted && !serverDeleted) {
                return { success: false, error: `Skill "${skillName}" 不存在` };
            }

            if (errors.length > 0) {
                return { success: true, error: `部分删除成功，但有警告: ${errors.join("; ")}` };
            }

            return { success: true };
        } catch (error) {
            const errorMsg = error instanceof Error ? error.message : String(error);
            console.error("[OpenCodeService] 删除 skill 失败:", errorMsg);
            return {
                success: false,
                error: errorMsg,
            };
        }
    }

    /**
     * 扫描父目录并批量加载 skills
     * 扫描指定目录下的所有子目录，查找包含 SKILL.md 的目录并加载
     */
    async scanAndLoadSkills(parentPath: string): Promise<{
        success: boolean;
        loadedSkills: string[];
        errors: string[];
    }> {
        const fs = await import("fs/promises");
        const path = await import("path");
        const os = await import("os");

        const loadedSkills: string[] = [];
        const errors: string[] = [];

        try {
            // 1. 解析路径（支持 ~ 扩展）
            const expandedPath = parentPath.startsWith("~")
                ? path.join(os.homedir(), parentPath.slice(1))
                : parentPath;

            console.log("[OpenCodeService] 扫描目录加载 skills:", expandedPath);

            // 2. 验证路径存在且是目录
            let stat;
            try {
                stat = await fs.stat(expandedPath);
            } catch {
                return { success: false, loadedSkills: [], errors: ["路径不存在"] };
            }

            if (!stat.isDirectory()) {
                return { success: false, loadedSkills: [], errors: ["路径不是目录"] };
            }

            // 3. 读取目录内容
            const entries = await fs.readdir(expandedPath, { withFileTypes: true });

            // 4. 遍历子目录，查找 SKILL.md
            for (const entry of entries) {
                if (!entry.isDirectory()) continue;

                const subDirPath = path.join(expandedPath, entry.name);
                const skillMdPath = path.join(subDirPath, "SKILL.md");

                try {
                    // 检查 SKILL.md 是否存在
                    await fs.access(skillMdPath);

                    // 尝试加载这个 skill
                    const result = await this.loadSkillFromPath(subDirPath);
                    if (result.success && result.skillName) {
                        loadedSkills.push(result.skillName);
                        console.log(`[OpenCodeService] 成功加载 skill: ${result.skillName}`);
                    } else {
                        errors.push(`${entry.name}: ${result.error || "加载失败"}`);
                    }
                } catch {
                    // SKILL.md 不存在，跳过
                    console.log(`[OpenCodeService] 跳过目录 ${entry.name}，没有 SKILL.md`);
                }
            }

            console.log(`[OpenCodeService] 批量加载完成: ${loadedSkills.length} 成功, ${errors.length} 失败`);

            return {
                success: true,
                loadedSkills,
                errors,
            };
        } catch (error) {
            const errorMsg = error instanceof Error ? error.message : String(error);
            console.error("[OpenCodeService] 扫描目录失败:", errorMsg);
            return {
                success: false,
                loadedSkills,
                errors: [errorMsg],
            };
        }
    }

    /**
     * 获取 MCP 服务器状态
     */
    async getMcpStatus(): Promise<
        Record<
            string,
            {
                status:
                    | "connected"
                    | "disabled"
                    | "failed"
                    | "needs_auth"
                    | "needs_client_registration";
                error?: string;
            }
        >
    > {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.mcp.status();
            return (result.data ?? {}) as Record<string, any>;
        } catch (error) {
            console.error("[OpenCodeService] 获取 MCP 状态失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 获取所有可用的 MCP 工具 ID
     * 使用 SDK tool.ids() API，不需要 providerID/modelID 参数
     */
    async getMcpToolIds(): Promise<string[]> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.tool.ids();
            return (result.data ?? []) as string[];
        } catch (error) {
            console.error("[OpenCodeService] 获取工具 ID 失败:", error);
            throw error;
        }
    }

    /**
     * 将工具 ID 按服务器分组
     * 工具 ID 格式: serverName__toolName (双下划线分隔)
     */
    private _groupToolsByServer(toolIds: string[]): Record<string, string[]> {
        const grouped: Record<string, string[]> = {};
        for (const toolId of toolIds) {
            const sep = toolId.indexOf("__");
            if (sep > 0) {
                const serverName = toolId.substring(0, sep);
                if (!grouped[serverName]) {
                    grouped[serverName] = [];
                }
                grouped[serverName].push(toolId);
            }
        }
        return grouped;
    }

    /**
     * 添加 MCP 服务器
     */
    async addMcpServer(
        name: string,
        config: {
            type: "local" | "remote";
            command?: string[];
            environment?: Record<string, string>;
            url?: string;
            headers?: Record<string, string>;
            enabled?: boolean;
        },
    ): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log(`[OpenCodeService] 添加 MCP 服务器: ${name}`, config);
            const mcpConfig =
                config.type === "local"
                    ? {
                          type: "local" as const,
                          command: config.command || [],
                          environment: config.environment,
                          enabled: config.enabled,
                      }
                    : {
                          type: "remote" as const,
                          url: config.url || "",
                          headers: config.headers,
                          enabled: config.enabled,
                      };
            await this._client.mcp.add({ name, config: mcpConfig });
        } catch (error) {
            console.error("[OpenCodeService] 添加 MCP 服务器失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 连接 MCP 服务器
     */
    async connectMcpServer(name: string): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log(`[OpenCodeService] 连接 MCP 服务器: ${name}`);
            await this._client.mcp.connect({ name });
        } catch (error) {
            console.error("[OpenCodeService] 连接 MCP 服务器失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 断开 MCP 服务器
     */
    async disconnectMcpServer(name: string): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log(`[OpenCodeService] 断开 MCP 服务器: ${name}`);
            await this._client.mcp.disconnect({ name });
        } catch (error) {
            console.error("[OpenCodeService] 断开 MCP 服务器失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 压缩会话（生成摘要）
     * 参照 palot: 需要 providerID 和 modelID 参数
     */
    async summarizeSession(
        sessionId: string,
        model?: { providerID: string; modelID: string },
    ): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        try {
            console.log(`[OpenCodeService] 压缩会话: ${sessionId}, directory: ${directory}, model:`, model);
            await this._client.session.summarize({
                sessionID: sessionId,
                directory,
                providerID: model?.providerID,
                modelID: model?.modelID,
            });
        } catch (error) {
            console.error("[OpenCodeService] 压缩会话失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 撤销会话到指定消息
     */
    async revertSession(sessionId: string, messageId: string): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        try {
            console.log(`[OpenCodeService] 撤销会话: ${sessionId} 到消息 ${messageId}, directory: ${directory}`);
            await this._client.session.revert({ sessionID: sessionId, messageID: messageId, directory });
        } catch (error) {
            console.error("[OpenCodeService] 撤销会话失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 重做撤销的操作
     */
    async unrevertSession(sessionId: string): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 获取会话信息以获取 directory
        const sessionInfo = this._activeSessions.get(sessionId);
        const directory = sessionInfo?.directory || this._cwd || undefined;

        try {
            console.log(`[OpenCodeService] 重做会话: ${sessionId}, directory: ${directory}`);
            await this._client.session.unrevert({ sessionID: sessionId, directory });
        } catch (error) {
            console.error("[OpenCodeService] 重做会话失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * Fork 会话（从当前会话创建副本）
     * 返回完整的新会话信息
     * @param sessionId 要 fork 的会话 ID
     * @param messageId 可选的消息 ID，如果指定则只 fork 到该消息为止
     * @param directory 工作目录，这是必需的参数！
     */
    async forkSession(
        sessionId: string,
        messageId?: string,
        directory?: string,
    ): Promise<{ id: string; [key: string]: any }> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        // 使用传入的 directory 或当前工作目录
        const workDirectory = directory || this._cwd;

        try {
            console.log(
                `[OpenCodeService] Fork 会话: ${sessionId}`,
                messageId ? `从消息 ${messageId}` : "",
                workDirectory ? `工作目录: ${workDirectory}` : "",
            );

            const result = await this._client.session.fork({
                sessionID: sessionId,
                messageID: messageId,
                directory: workDirectory || undefined,
            });

            // 打印完整的返回结果以便调试
            console.log(`[OpenCodeService] Fork 返回结果:`, JSON.stringify(result, null, 2));

            const session = result.data as any;
            if (!session || !session.id) {
                throw new Error("Fork 返回的数据格式无效");
            }

            const newSessionId = session.id;
            const sessionDirectory = session.directory || workDirectory || "";

            console.log(`[OpenCodeService] Fork 成功，新会话 ID: ${newSessionId}`);

            // 将新会话注册到 _activeSessions 中
            const sessionInfo: OpenCodeSessionInfo = {
                sessionId: newSessionId,
                status: this._mapSessionStatus(session.status || "idle"),
                directory: sessionDirectory,
                projectName: this._extractProjectName(sessionDirectory),
                createdAt: session.createdAt || Date.now(),
                updatedAt: session.updatedAt || Date.now(),
            };

            this._activeSessions.set(newSessionId, sessionInfo);
            this._currentSessionId = newSessionId;

            console.log("[OpenCodeService] Fork 会话已注册:", sessionInfo);

            // 发出会话创建事件（带 isFork 标记，用于前端识别 fork 会话）
            this.emit("sessionCreated", { ...sessionInfo, isFork: true });

            return session;
        } catch (error) {
            console.error("[OpenCodeService] Fork 会话失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * SSE 监听器是否已准备好的 Promise resolver
     * 用于在 SSE 监听器真正准备好后才能继续发送消息
     */
    private _sseReadyResolver: (() => void) | null = null;

    /**
     * 开始 SSE 监听
     * @returns Promise<void> - 当 SSE 监听器准备好时 resolve
     */
    private _startSSEListener(): Promise<void> {
        this._stopSSEListener();

        if (!this._client) {
            return Promise.resolve();
        }

        return new Promise<void>((resolve) => {
            // 保存 resolver，在 SSE 监听器准备好后调用
            this._sseReadyResolver = resolve;

            (async () => {
                try {
                    // 使用 SDK 的全局事件监听
                    const eventController = new AbortController();
                    this._eventController = eventController;

                    const client = this._client;
                    if (!client) {
                        console.warn("[OpenCodeService] 客户端不可用");
                        this._sseReadyResolver = null;
                        resolve();
                        return;
                    }

                    const result = await client.global.event({
                        signal: eventController.signal,
                        // 添加 SSE 错误处理回调
                        onSseError: (error) => {
                            console.log("[OpenCodeService] SSE 连接错误:", error);
                            // 不立即关闭，SDK 会自动重试
                        },
                        // 配置重试参数
                        sseMaxRetryAttempts: 10,
                        sseDefaultRetryDelay: 3000,
                    });
                    if (!result || !result.stream) {
                        console.warn("[OpenCodeService] 无法创建全局事件监听");
                        this._sseReadyResolver = null;
                        resolve();
                        return;
                    }

                    // result.stream 才是 async iterable
                    const eventStream = result.stream as AsyncIterable<any>;

                    console.log("[OpenCodeService] 开始监听 SSE 事件流");

                    // SSE 监听器已准备好，通知调用者可以继续
                    if (this._sseReadyResolver) {
                        this._sseReadyResolver();
                        this._sseReadyResolver = null;
                    }

                    // 监听事件
                    for await (const event of eventStream) {
                        // 使用局部变量检查是否被中止，避免 null 访问错误
                        if (eventController.signal.aborted) {
                            break;
                        }

                        this._handleSSEEvent(event);
                    }
                } catch (error) {
                    if ((error as any).name === "AbortError") {
                        console.log("[OpenCodeService] SSE 监听已停止");
                    } else {
                        console.error("[OpenCodeService] SSE 监听错误:", error);
                        // SSE 错误后，清理 eventController 以便下次重新启动
                        this._eventController = null;
                    }
                    // 发生错误时也需要 resolve，避免调用者一直等待
                    if (this._sseReadyResolver) {
                        this._sseReadyResolver();
                        this._sseReadyResolver = null;
                    }
                }
            })();
        });
    }

    /**
     * 停止 SSE 监听
     */
    private _stopSSEListener(): void {
        // 清理 ready resolver，防止内存泄漏
        this._sseReadyResolver = null;

        if (this._eventController) {
            this._eventController.abort();
            this._eventController = null;
        }

        if (this._eventSource) {
            this._eventSource.close();
            this._eventSource = null;
        }
    }

    /**
     * 处理 SSE 事件
     */
    private _handleSSEEvent(event: any): void {
        // SSE 返回 GlobalEvent 结构：
        // {
        //   directory: string,
        //   payload: Event {
        //     type: string,
        //     properties: {
        //       sessionID: string,  // 对于某些事件
        //       info: Message,      // 对于 message.updated
        //       part: Part,         // 对于 message.part.updated
        //       ...其他字段
        //     }
        //   }
        // }

        let sessionId = null;
        let eventType = null;
        let properties = null;

        // 第一层：解包 GlobalEvent
        if (event.payload) {
            // event 是 GlobalEvent，实际事件在 payload 中
            const actualEvent = event.payload;
            eventType = actualEvent.type;
            properties = actualEvent.properties;

            // 从不同位置提取 sessionId
            if (properties?.sessionID) {
                sessionId = properties.sessionID;
            } else if (properties?.info?.sessionID) {
                // message.updated: sessionId 在 info.sessionID
                sessionId = properties.info.sessionID;
            } else if (properties?.part?.sessionID) {
                // message.part.updated: sessionId 在 part.sessionID
                sessionId = properties.part.sessionID;
            }
        }

        // session.idle 事件始终需要处理（表示会话完成）
        // 其他事件在停止生成后忽略（Phase 2: per-session）
        if (sessionId && this._getSessionFlag(sessionId, "generationStopped") && eventType !== "session.idle") {
            console.log("[OpenCodeService] session 已停止，忽略事件:", eventType || "unknown");
            return;
        }

        // 忽略服务器级别的事件（不需要处理）
        if (eventType?.startsWith("server.")) {
            console.log(`[OpenCodeService] 服务器事件: ${eventType}`);
            return;
        }

        // 处理 session.idle 事件 - 表示所有工作已完成
        if (eventType === "session.idle") {
            console.log("[OpenCodeService] ✅ 收到 session.idle 事件，会话完成");
            console.log("[OpenCodeService] sessionId:", sessionId);
            console.log(
                "[OpenCodeService] activeAssistantMessageId:",
                sessionId ? this._activeAssistantMessageIds.get(sessionId) : null,
            );

            // 重置停止标志（Phase 2: per-session）
            if (sessionId) {
                this._setSessionFlag(sessionId, "generationStopped", false);
            }

            // Phase 2: 只清理该 session 的运行中工具超时计时器
            if (sessionId) {
                const prefix = `${sessionId}:`;
                console.log("[OpenCodeService] 清理本 session 运行中的工具超时计时器，当前总数:", this._runningTools.size);
                for (const [key, toolInfo] of this._runningTools.entries()) {
                    if (key.startsWith(prefix)) {
                        clearTimeout(toolInfo.timeoutId);
                        console.log(`[OpenCodeService] 清理工具计时器: ${toolInfo.toolName} (${key})`);
                        this._runningTools.delete(key);
                    }
                }
            }

            if (sessionId) {
                // 更新会话状态为 IDLE
                const sessionInfo = this._activeSessions.get(sessionId);
                if (sessionInfo) {
                    sessionInfo.status = OpenCodeSessionStatus.IDLE;
                    sessionInfo.updatedAt = Date.now();
                    this.emit("sessionStatusChanged", sessionInfo);
                }
                // 提取 reason 和 message 字段（如果有）
                const reason = properties?.reason;
                const message = properties?.message;
                // 发出 sessionIdle 事件，通知前端所有工作已完成
                console.log("[OpenCodeService] 发出 sessionIdle 事件, reason:", reason, "message:", message);
                this.emit("sessionIdle", { sessionId, reason, message });
            }
            return;
        }

        // 处理 session.compacted 事件 - 表示会话压缩完成
        if (eventType === "session.compacted") {
            console.log("[OpenCodeService] ✅ 收到 session.compacted 事件，会话压缩完成");
            console.log("[OpenCodeService] sessionId:", sessionId);

            if (sessionId) {
                // 发出压缩完成事件
                this.emit("compactionCompleted", { sessionId });
            }
            return;
        }

        // 记录事件详情（用于调试）
        if (properties) {
            console.log(`[OpenCodeService] 处理事件: ${eventType}`, {
                sessionId,
                hasProperties: !!properties,
                keys: Object.keys(properties || {}),
            });
            // 对于关键事件，记录更详细的信息
            if (eventType === "message.updated" || eventType === "message.part.updated") {
                console.log(
                    `[OpenCodeService] ${eventType} properties:`,
                    JSON.stringify(properties, null, 2).substring(0, 500),
                );
            }
        }

        switch (eventType) {
            case "message.updated":
                // OpenCode 消息更新事件
                // 记录消息角色，用于过滤 part 事件
                if (sessionId && properties?.info) {
                    const messageInfo = properties.info as any;
                    const messageId = messageInfo.id;
                    const role = messageInfo.role;

                    // 收到第一个消息事件，重置首次发送标志（Phase 2: per-session）
                    if (sessionId && this._getSessionFlag(sessionId, "messageSending")) {
                        console.log("[OpenCodeService] 收到第一个消息事件，重置首次发送标志");
                        this._setSessionFlag(sessionId, "messageSending", false);
                    }

                    // 详细日志：记录完整的消息结构
                    console.log("[OpenCodeService] message.updated 完整结构:", {
                        messageId,
                        role,
                        hasParts: !!messageInfo.parts,
                        partsCount: messageInfo.parts?.length,
                        keys: Object.keys(messageInfo),
                        time: messageInfo.time,
                    });

                    // 记录消息角色（Phase 2: key 改为 sessionId:messageId）
                    if (messageId && role && sessionId) {
                        this._messageRoles.set(`${sessionId}:${messageId}`, role);
                        console.log("[OpenCodeService] 记录消息角色:", { messageId, role });
                    }

                    // 对于用户消息，发送完整消息事件（不通过 part 构建）
                    if (role === "user") {
                        console.log("[OpenCodeService] 发送用户消息更新事件");
                        this.emit("messageDelta", {
                            sessionId,
                            data: { type: "message", message: messageInfo },
                        });
                        return;
                    }

                    // 对于助手消息，检查是否有 parts 字段
                    // OpenCode 可能在 message.updated 中直接发送 parts，而不是通过 message.part.updated
                    if (role === "assistant") {
                        // 始终设置活动助手消息 ID（Phase 2: per-session）
                        if (sessionId) {
                            this._activeAssistantMessageIds.set(sessionId, messageId);
                        }
                        console.log("[OpenCodeService] 设置活动助手消息 ID:", messageId, "hasParts:", !!messageInfo.parts);

                        if (messageInfo.parts && Array.isArray(messageInfo.parts)) {
                            console.log("[OpenCodeService] 助手消息包含 parts:", {
                                messageId,
                                partsCount: messageInfo.parts.length,
                                partsTypes: messageInfo.parts.map((p: any) => p.type),
                            });

                            // 发送每个 part
                            for (const part of messageInfo.parts) {
                                if (part && part.type) {
                                    console.log("[OpenCodeService] 发送 part:", {
                                        partId: part.id,
                                        partType: part.type,
                                        messageID: messageId,
                                    });
                                    this.emit("messageDelta", {
                                        sessionId,
                                        data: { ...part, messageID: messageId },
                                    });
                                }
                            }
                        }

                        // 发送完成事件
                        if (messageInfo.time?.completed) {
                            // 消息完成，清除活动的消息 ID（Phase 2: per-session）
                            if (sessionId && this._activeAssistantMessageIds.get(sessionId) === messageId) {
                                this._activeAssistantMessageIds.delete(sessionId);
                                console.log("[OpenCodeService] 清除活动助手消息 ID");
                            }
                            console.log("[OpenCodeService] messageComplete 事件数据:", {
                                sessionId,
                                messageId,
                                hasTokens: !!messageInfo.tokens,
                                tokens: messageInfo.tokens,
                                providerID: messageInfo.providerID,
                                modelID: messageInfo.modelID,
                                cost: messageInfo.cost,
                                time: messageInfo.time,
                            });
                            this.emit("messageComplete", { sessionId, data: messageInfo });
                        }
                    }
                }
                break;

            case "message.part.updated":
                // OpenCode 消息部分更新事件（流式）
                // 过滤用户消息的 part
                if (sessionId && properties?.part) {
                    const part = properties.part as any;
                    const messageId = part.messageID;

                    // 检查是否是用户消息的 part（Phase 2: key 为 sessionId:messageId）
                    const messageRole = messageId && sessionId ? this._messageRoles.get(`${sessionId}:${messageId}`) : undefined;
                    if (messageRole === "user") {
                        // 减少日志：用户消息的 part 只在 debug 模式下记录
                        // console.log("[OpenCodeService] 跳过用户消息的 part:", messageId);
                        return;
                    }

                    // 跟踪当前活动的助手消息 ID（Phase 2: per-session）
                    // 注意：如果 messageRole 未知（undefined），也设置 ID，因为用户消息已被过滤
                    if (messageId && (messageRole === "assistant" || messageRole === undefined)) {
                        if (sessionId) {
                            this._activeAssistantMessageIds.set(sessionId, messageId);
                        }
                        // 减少日志：只在消息 ID 变化时记录
                        // console.log("[OpenCodeService] 设置活动助手消息 ID:", messageId, "messageRole:", messageRole);
                    }

                    // 只发送助手消息的 part
                    // 对于 tool 类型的 part，记录更详细的状态信息并添加超时检测
                    if (part.type === "tool") {
                        const toolState = part.state as any;
                        const toolKey = `${sessionId}:${part.callID}`;

                        // 减少日志：只在状态变化时记录
                        // console.log("[OpenCodeService] 🔧 TOOL 状态更新:", {
                        //     sessionId, partId: part.id, callID: part.callID, tool: part.tool, status: toolState?.status
                        // });

                        // 工具超时检测
                        if (toolState?.status === "running") {
                            // 清除之前的计时器（如果有）
                            const existing = this._runningTools.get(toolKey);
                            if (existing) {
                                clearTimeout(existing.timeoutId);
                            }

                            // 启动新的超时计时器
                            const timeoutId = setTimeout(() => {
                                const toolInfo = this._runningTools.get(toolKey);
                                if (toolInfo) {
                                    const elapsed = Date.now() - toolInfo.startTime;
                                    console.error(`[OpenCodeService] ⚠️ TOOL 执行超时警告:`, {
                                        toolName: toolInfo.toolName,
                                        callID: part.callID,
                                        elapsed: `${Math.round(elapsed / 1000)}秒`,
                                        message: `工具 ${toolInfo.toolName} 已执行 ${Math.round(elapsed / 1000)} 秒，可能已卡住`,
                                    });

                                    // 发出超时警告事件
                                    this.emit("toolTimeout", {
                                        sessionId,
                                        toolName: toolInfo.toolName,
                                        callID: part.callID,
                                        elapsed,
                                    });
                                }
                            }, this._toolTimeoutMs);

                            this._runningTools.set(toolKey, {
                                toolName: part.tool || "unknown",
                                startTime: Date.now(),
                                timeoutId,
                            });

                            console.log(`[OpenCodeService] 🔧 开始跟踪工具执行: ${part.tool} (${part.callID})`);
                        } else if (toolState?.status === "completed" || toolState?.status === "error") {
                            // 清除超时计时器
                            const existing = this._runningTools.get(toolKey);
                            if (existing) {
                                const elapsed = Date.now() - existing.startTime;
                                clearTimeout(existing.timeoutId);
                                this._runningTools.delete(toolKey);
                                console.log(`[OpenCodeService] 🔧 工具执行完成: ${existing.toolName} (${part.callID}), 耗时: ${Math.round(elapsed / 1000)}秒`);
                            }
                        }
                        // tool 类型不节流，直接发送
                        this.emit("messageDelta", { sessionId, data: part });
                    } else if (part.type === "compaction") {
                        // 处理会话压缩事件
                        const isAuto = part.auto === true;
                        const isOverflow = part.overflow === true;
                        console.log("[OpenCodeService] 收到 compaction part:", {
                            sessionId,
                            partId: part.id,
                            auto: isAuto,
                            overflow: isOverflow,
                        });

                        // 发出压缩状态事件
                        this.emit("compactionStarted", {
                            sessionId,
                            auto: isAuto,
                            overflow: isOverflow,
                        });
                    } else {
                        // 对于 reasoning/text 等流式更新类型，直接发送
                        // 减少日志：流式更新不打印详细日志
                        // console.log("[OpenCodeService] message.part.updated:", { sessionId, partId: part.id, partType: part.type });
                        this.emit("messageDelta", { sessionId, data: part });
                    }
                }
                break;

            case "message.part.delta":
                // OpenCode 消息部分增量更新
                // properties 包含: messageID, partID, field, delta, sessionID
                if (sessionId && properties) {
                    // 减少日志：增量事件不打印详细日志
                    // console.log("[OpenCodeService] message.part.delta:", { sessionId, partID: properties.partID, field: properties.field });
                    this.emit("messageDelta", {
                        sessionId,
                        data: {
                            id: properties.partID,
                            type: "delta",
                            ...properties,
                        },
                    });
                }
                break;

            case "session.updated":
                // OpenCode 会话更新事件
                if (sessionId && properties) {
                    if (properties.message) {
                        this.emit("messageComplete", { sessionId, data: properties.message });
                    }
                    // 更新会话信息
                    this.emit("sessionStatusChanged", { sessionId, data: properties });
                }
                break;

            case "session.status":
            case "session.status_changed":
                // 会话状态变化
                if (sessionId && properties) {
                    this._handleSessionStatusChanged(sessionId, properties);
                }
                break;

            case "session.created":
                // OpenCode 会话创建事件
                // 参考 palot: event.properties.info 包含会话信息
                if (properties) {
                    const info = properties.info as any;
                    console.log("[OpenCodeService] session.created 事件:", {
                        sessionId: info?.id,
                        properties,
                    });

                    if (info && info.id) {
                        // 创建会话信息
                        const sessionInfo: OpenCodeSessionInfo = {
                            sessionId: info.id,
                            status: this._mapSessionStatus(info.status || "idle"),
                            directory: info.directory || "",
                            projectName: info.directory ? this._extractProjectName(info.directory) : "",
                            title: info.title || "OpenCode Chat",
                            createdAt: info.time?.created || Date.now(),
                            updatedAt: info.time?.updated || Date.now(),
                        };

                        // 保存到活动会话
                        this._activeSessions.set(info.id, sessionInfo);

                        // 发出事件通知前端
                        this.emit("sessionCreated", sessionInfo);
                        console.log("[OpenCodeService] sessionCreated 事件已发送:", sessionInfo);
                    }
                }
                break;

            case "session.diff":
                // 代码差异事件 - 作为 session 级别状态发送（参考 palot 项目）
                if (sessionId && properties) {
                    const diff = properties.diff as any[];
                    if (diff && Array.isArray(diff)) {
                        this.emit("sessionDiff", {
                            sessionId,
                            diffs: diff,
                        });
                        console.log(
                            "[OpenCodeService] session.diff 发送 sessionDiff 事件:",
                            sessionId,
                            "diff 数量:",
                            diff.length,
                        );
                    }
                }
                break;

            case "permission.asked":
                if (sessionId && properties) {
                    const permissionName = properties.permission as string | undefined;
                    const pattern = (properties.pattern || properties.metadata?.path || "*") as string;
                    const requestID = properties.requestID as string;

                    // 优先级 1：检查会话级运行时缓存（用户在当前会话中点击"始终允许"）
                    if (permissionName && this.isPermissionAlwaysAllowed(sessionId, permissionName, pattern)) {
                        // 已缓存"始终允许"，自动响应
                        console.log(`[OpenCodeService] 权限 ${permissionName}:${pattern} 已缓存为始终允许，自动响应`);
                        this.respondToPermission(
                            sessionId,
                            requestID,
                            "always",
                            undefined,
                            permissionName,
                            pattern,
                        ).catch((err) => {
                            console.error("[OpenCodeService] 自动响应权限失败:", err);
                        });
                    }
                    // 优先级 2：检查配置文件中的权限规则集（opencode.json 中的 permission 配置）
                    else if (permissionName) {
                        const rulesetAction = this.evaluatePermissionRuleset(sessionId, permissionName, pattern);
                        if (rulesetAction === "allow") {
                            // 配置中已设为 allow，自动响应并缓存到会话（后续同类请求直接命中缓存）
                            console.log(`[OpenCodeService] 权限 ${permissionName}:${pattern} 在配置规则中为 allow，自动响应`);
                            const cacheKey = this._buildPermissionCacheKey(sessionId, permissionName, pattern);
                            this._sessionAlwaysAllowedPermissions.set(cacheKey, true);
                            this.respondToPermission(
                                sessionId,
                                requestID,
                                "always",
                                undefined,
                                permissionName,
                                pattern,
                            ).catch((err) => {
                                console.error("[OpenCodeService] 自动响应权限失败:", err);
                            });
                        } else if (rulesetAction === "deny") {
                            // 配置中已设为 deny，自动拒绝
                            console.log(`[OpenCodeService] 权限 ${permissionName}:${pattern} 在配置规则中为 deny，自动拒绝`);
                            this.respondToPermission(
                                sessionId,
                                requestID,
                                "reject",
                                undefined,
                                permissionName,
                                pattern,
                            ).catch((err) => {
                                console.error("[OpenCodeService] 自动拒绝权限失败:", err);
                            });
                        } else {
                            // action 为 "ask" 或无匹配规则，发出事件让前端弹窗处理
                            this.emit("permissionRequested", { sessionId, data: properties });
                        }
                    } else {
                        // 无 permissionName，发出事件让前端处理
                        this.emit("permissionRequested", { sessionId, data: properties });
                    }
                }
                break;

            case "permission.replied":
                // 权限已响应 - 发出事件让前端移除待处理的权限请求
                if (sessionId && properties) {
                    console.log("[OpenCodeService] permission.replied 事件:", { sessionId, properties });
                    this.emit("permissionReplied", { sessionId, data: properties });
                }
                break;

            case "question.asked":
                if (sessionId && properties) {
                    this.emit("questionAsked", { sessionId, data: properties });
                }
                break;

            case "question.replied":
                // 问题已回答 - 发出事件让前端移除待处理的问题
                if (sessionId && properties) {
                    console.log("[OpenCodeService] question.replied 事件:", { sessionId, properties });
                    this.emit("questionReplied", { sessionId, data: properties });
                }
                break;

            case "question.rejected":
                // 问题已拒绝 - 发出事件让前端移除待处理的问题
                if (sessionId && properties) {
                    console.log("[OpenCodeService] question.rejected 事件:", { sessionId, properties });
                    this.emit("questionRejected", { sessionId, data: properties });
                }
                break;

            case "server.connected":
                // 服务器连接成功事件
                console.log("[OpenCodeService] server.connected 事件:", properties);
                this.emit("serverConnected", properties);
                break;

            case "session.deleted":
                // 会话删除事件
                if (sessionId && properties) {
                    console.log("[OpenCodeService] session.deleted 事件:", { sessionId, properties });
                    // 从活动会话中移除
                    this._activeSessions.delete(sessionId);
                    this.emit("sessionDeleted", { sessionId, data: properties });
                }
                break;

            case "message.removed":
                // 消息移除事件
                if (sessionId && properties) {
                    console.log("[OpenCodeService] message.removed 事件:", { sessionId, properties });
                    this.emit("messageRemoved", { sessionId, data: properties });
                }
                break;

            case "message.part.removed":
                // 消息部分移除事件
                if (sessionId && properties) {
                    console.log("[OpenCodeService] message.part.removed 事件:", { sessionId, properties });
                    this.emit("messagePartRemoved", { sessionId, data: properties });
                }
                break;

            case "todo.updated":
                // 待办事项更新事件
                if (sessionId && properties) {
                    console.log("[OpenCodeService] todo.updated 事件:", { sessionId, properties });
                    this.emit("todoUpdated", { sessionId, data: properties });

                    // Phase 5: best-effort team progress derivation from todos.
                    // OpenCode Team SDK has no precise step protocol yet, so we
                    // approximate: step = (completed todos) + 1, clamped to
                    // [1, totalSteps]. Authors with a real step source should
                    // call reportTeamProgress directly.
                    // TODO(phase-5): replace with explicit STEP_DONE markers
                    // once the Team orchestrator emits them.
                    if (this._activeTeamContext) {
                        const todos = this._extractTodos(properties);
                        if (todos) {
                            const completed = todos.filter(t => t.status === "completed").length;
                            const inProgress = todos.find(t => t.status === "in_progress");
                            const derivedStep = Math.max(1, completed + (inProgress ? 1 : 0));
                            const ctx = this._activeTeamContext;
                            const clamped =
                                ctx.totalSteps && ctx.totalSteps > 0
                                    ? Math.min(derivedStep, ctx.totalSteps)
                                    : derivedStep;
                            if (clamped !== ctx.step || (inProgress && inProgress.content !== ctx.stepLabel)) {
                                ctx.step = clamped;
                                if (inProgress && typeof inProgress.content === "string") {
                                    ctx.stepLabel = inProgress.content;
                                }
                                this.emit("teamProgress", {
                                    teamName: ctx.teamName,
                                    step: ctx.step,
                                    totalSteps: ctx.totalSteps,
                                    stepLabel: ctx.stepLabel,
                                    source: "todo",
                                });
                            }
                        }
                    }
                }
                break;

            case "session.error":
                // 会话错误事件
                if (sessionId) {
                    console.log("[OpenCodeService] session.error 事件:", { sessionId, properties });
                    // 提取错误消息，确保是字符串
                    let errorMessage: string;
                    const errorValue = properties?.error || properties?.message;
                    if (typeof errorValue === "string") {
                        errorMessage = errorValue;
                    } else if (errorValue && typeof errorValue === "object") {
                        // 如果错误对象有 message 属性，使用它；否则尝试 JSON 序列化
                        errorMessage = (errorValue as any).message || JSON.stringify(errorValue);
                    } else {
                        errorMessage = "会话发生错误";
                    }
                    console.log("[OpenCodeService] 会话错误:", errorMessage);

                    // 检查是否是中止错误（AbortError、MessageAbortedError 等）
                    // 这类错误通常是正常操作（如停止生成、资源限制等），不应显示给用户
                    const errorName = (errorValue as any)?.name || "";
                    const isAbortError =
                        errorName === "AbortError" ||
                        errorName === "MessageAbortedError" ||
                        errorName?.includes("Abort") ||
                        errorMessage?.toLowerCase().includes("aborted") ||
                        errorMessage?.toLowerCase().includes("timeout");

                    if (isAbortError) {
                        // 检查是否是用户主动中止（Phase 2: per-session）
                        const isUserInitiated = sessionId ? this._getSessionFlag(sessionId, "generationStopped") : false;
                        console.log("[OpenCodeService] 中止错误，用户主动:", isUserInitiated, "标志状态:", sessionId ? this._getSessionFlag(sessionId, "generationStopped") : "N/A");

                        if (isUserInitiated) {
                            // 用户主动中止，不显示错误弹窗
                            console.log("[OpenCodeService] 用户主动中止，不显示错误弹窗");
                            this.emit("sessionIdle", {
                                sessionId,
                                reason: "aborted",
                                message: "操作已中止",
                            });
                            // stopSession 已经处理了 _endActiveTeam，这里不重复
                        } else {
                            // 系统自动中止（可能是后端错误、API 问题等），需要显示错误
                            console.log("[OpenCodeService] 系统自动中止，显示错误:", errorMessage);
                            this.emit("error", { message: errorMessage, type: "session.error", sessionId });
                            this.emit("sessionIdle", {
                                sessionId,
                                reason: "error",
                                message: errorMessage,
                            });
                            this._endActiveTeam("error", errorMessage);
                        }
                    } else {
                        // 非中止错误，正常处理
                        // 发出错误事件
                        this.emit("error", { message: errorMessage, type: "session.error", sessionId });

                        // 发出 sessionIdle 事件以结束前端的"思考中"状态
                        console.log("[OpenCodeService] 发出 sessionIdle 事件（session.error）");
                        this.emit("sessionIdle", {
                            sessionId,
                            reason: "error",
                            message: errorMessage, // errorMessage 现在已经是字符串
                        });
                        this._endActiveTeam("error", errorMessage);
                    }
                }
                break;

            case "error":
                this.emit("error", properties);
                break;

            case "mcp.tools.changed":
                // MCP 工具列表变化事件
                console.log("[OpenCodeService] mcp.tools.changed 事件:", properties);
                // 获取 MCP 状态并同步到前端
                this._handleMcpToolsChanged(properties);
                break;

            case "mcp.browser.open.failed":
                // MCP OAuth 浏览器打开失败事件
                console.log("[OpenCodeService] mcp.browser.open.failed 事件:", properties);
                // 发出事件通知前端显示错误
                if (properties?.mcpName) {
                    this.emit("mcpBrowserOpenFailed", {
                        mcpName: properties.mcpName,
                        url: properties.url,
                        message: `无法打开 MCP 服务器 "${properties.mcpName}" 的 OAuth 认证页面`,
                    });
                }
                break;

            case "project.updated":
                // 项目配置更新事件
                console.log("[OpenCodeService] project.updated 事件:", properties);
                // 项目更新时可能影响 MCP 配置，刷新 MCP 状态
                this._handleProjectUpdated(properties);
                break;

            case "global.disposed":
                // 全局销毁事件
                console.log("[OpenCodeService] global.disposed 事件:", properties);
                // 清理所有状态
                this._handleGlobalDisposed();
                break;

            case "server.instance.disposed":
                // 服务器实例销毁事件
                console.log("[OpenCodeService] server.instance.disposed 事件:", properties);
                // 服务器实例销毁时清理相关状态
                if (properties?.directory) {
                    this.emit("serverInstanceDisposed", { directory: properties.directory });
                }
                break;

            default:
                console.log(`[OpenCodeService] 未处理的事件类型: ${eventType}`);
        }
    }

    /**
     * 处理 MCP 工具列表变化事件
     * 当 MCP 服务器的工具列表发生变化时调用
     */
    private async _handleMcpToolsChanged(properties: any): Promise<void> {
        console.log("[OpenCodeService] _handleMcpToolsChanged:", properties);

        // 从 properties 中获取服务器名称
        const serverName = properties?.server;
        if (serverName) {
            console.log(`[OpenCodeService] MCP 服务器 ${serverName} 的工具列表已更新`);
        }

        // 获取最新的 MCP 状态（包括工具列表）
        try {
            const status = await this.getMcpStatus();
            console.log("[OpenCodeService] 获取最新 MCP 状态:", status);

            // 同时获取工具 ID 并按服务器分组
            let toolsByServer: Record<string, string[]> = {};
            try {
                const toolIds = await this.getMcpToolIds();
                toolsByServer = this._groupToolsByServer(toolIds);
                console.log("[OpenCodeService] 工具按服务器分组:", toolsByServer);
            } catch (toolError) {
                console.warn("[OpenCodeService] 获取工具 ID 失败:", toolError);
            }

            // 发送 MCP 状态更新事件到前端（包含工具信息）
            this.emit("mcpStatus", { status, tools: toolsByServer });
        } catch (error) {
            console.error("[OpenCodeService] 获取 MCP 状态失败:", error);
        }
    }

    /**
     * 处理项目更新事件
     * 当项目配置发生变化时调用
     */
    private async _handleProjectUpdated(properties: any): Promise<void> {
        console.log("[OpenCodeService] _handleProjectUpdated:", properties);

        // 项目配置更新可能影响 MCP 配置，需要刷新 MCP 状态
        try {
            const status = await this.getMcpStatus();
            console.log("[OpenCodeService] 项目更新后获取 MCP 状态:", status);

            // 同时获取工具 ID 并按服务器分组
            let toolsByServer: Record<string, string[]> = {};
            try {
                const toolIds = await this.getMcpToolIds();
                toolsByServer = this._groupToolsByServer(toolIds);
                console.log("[OpenCodeService] 项目更新后工具分组:", toolsByServer);
            } catch (toolError) {
                console.warn("[OpenCodeService] 获取工具 ID 失败:", toolError);
            }

            // 发送 MCP 状态更新事件到前端（包含工具信息）
            this.emit("mcpStatus", { status, tools: toolsByServer });

            // 同时发出项目更新事件
            this.emit("projectUpdated", properties);
        } catch (error) {
            console.error("[OpenCodeService] 项目更新后获取 MCP 状态失败:", error);
        }
    }

    /**
     * 处理全局销毁事件
     * 当服务器全局销毁时调用，清理所有状态
     */
    private _handleGlobalDisposed(): void {
        console.log("[OpenCodeService] _handleGlobalDisposed: 清理所有状态");

        // 清理活动会话
        this._activeSessions.clear();

        // 发出全局销毁事件
        this.emit("globalDisposed");

        // 同时发出 MCP 状态更新（空状态）
        this.emit("mcpStatus", { servers: [] });
    }

    /**
     * 处理会话状态变化
     */
    private _handleSessionStatusChanged(sessionId: string | null, data: unknown): void {
        console.log("[OpenCodeService] _handleSessionStatusChanged:", { sessionId, data });
        if (!sessionId) {
            return;
        }

        const sessionInfo = this._activeSessions.get(sessionId);
        if (sessionInfo && data && typeof data === "object") {
            // data 可能直接包含 status 字段，或者在 data.session 中
            // status 可能是字符串，也可能是对象 { type: 'retry', message: '...' }
            const statusData = (data as any).status || (data as any).session?.status;
            console.log("[OpenCodeService] 会话状态:", statusData);

            // 提取状态类型
            const statusType = typeof statusData === "object" ? statusData?.type : statusData;

            if (statusType) {
                const newStatus = this._mapSessionStatus(statusType);
                sessionInfo.status = newStatus;
                sessionInfo.updatedAt = Date.now();
                this.emit("sessionStatusChanged", sessionInfo);

                // 处理错误/重试状态
                if (statusType === "retry" || statusType === "error") {
                    const errorMessage =
                        typeof statusData === "object"
                            ? statusData.message || "会话遇到错误"
                            : "会话遇到错误";

                    console.log("[OpenCodeService] 会话错误/重试:", errorMessage);

                    // 发出错误事件
                    this.emit("error", { message: errorMessage, type: statusType });

                    // 对于 retry 状态，也需要发出 sessionIdle 以结束前端的"思考中"状态
                    console.log("[OpenCodeService] 发出 sessionIdle 事件（错误/重试状态）");
                    this.emit("sessionIdle", {
                        sessionId,
                        reason: statusType,
                        message: errorMessage,
                    });
                }
            }
        }
    }

    /**
     * 映射 OpenCode SDK 的会话状态到我们的状态枚举
     */
    private _mapSessionStatus(status: string): OpenCodeSessionStatus {
        const statusMap: Record<string, OpenCodeSessionStatus> = {
            idle: OpenCodeSessionStatus.IDLE,
            running: OpenCodeSessionStatus.RUNNING,
            waiting: OpenCodeSessionStatus.WAITING,
            completed: OpenCodeSessionStatus.COMPLETED,
            error: OpenCodeSessionStatus.ERROR,
            retry: OpenCodeSessionStatus.ERROR, // retry 视为错误状态
            busy: OpenCodeSessionStatus.RUNNING, // busy 视为运行中
        };
        return statusMap[status] || OpenCodeSessionStatus.IDLE;
    }

    /**
     * 提取项目名称
     */
    private _extractProjectName(directory: string): string {
        const parts = directory.split(/[/\\]/);
        return parts[parts.length - 1] || directory;
    }

    /**
     * 设置错误处理器
     */
    private _setupErrorHandlers(): void {
        this.on("error", (error) => {
            console.error("[OpenCodeService] 错误:", error);
        });
    }

    // ============================================================================
    // 翻译服务
    // ============================================================================

    /** 翻译缓存 */
    private _translationCache = new Map<string, string>();

    /**
     * 提取文本中的文件名并替换为占位符
     * @param text 原始文本
     * @returns { textWithPlaceholders: 替换后的文本, filenames: 文件名数组 }
     */
    private _extractFilenames(text: string): { textWithPlaceholders: string; filenames: string[] } {
        const filenames: string[] = [];
        // 匹配文件名模式：单词.扩展名（如 AGENTS.md, config.json, index.ts）
        const filenamePattern = /\b([A-Za-z0-9_-]+\.[A-Za-z0-9]+)\b/g;

        const textWithPlaceholders = text.replace(filenamePattern, (match) => {
            filenames.push(match);
            return `__FILE_${filenames.length - 1}__`;
        });

        return { textWithPlaceholders, filenames };
    }

    /**
     * 将占位符还原为文件名
     * @param text 包含占位符的文本
     * @param filenames 文件名数组
     * @returns 还原后的文本
     */
    private _restoreFilenames(text: string, filenames: string[]): string {
        let result = text;
        filenames.forEach((filename, index) => {
            // 匹配可能被 API 添加空格的占位符：__FILE_0__ 或 __ FILE_0 __
            const pattern = new RegExp(`__\\s*FILE_${index}\\s*__`, "g");
            result = result.replace(pattern, filename);
        });
        return result;
    }

    /**
     * 翻译文本（使用 MyMemory 翻译 API）
     * @param text 要翻译的英文文本
     * @returns 翻译后的中文文本
     */
    async translate(text: string): Promise<string> {
        // 检查缓存
        const cached = this._translationCache.get(text);
        if (cached) {
            return cached;
        }

        // 如果文本已经是中文为主，直接返回
        const chineseChars = (text.match(/[\u4e00-\u9fa5]/g) || []).length;
        if (chineseChars > text.length * 0.5) {
            return text;
        }

        // 提取文件名，用占位符替换
        const { textWithPlaceholders, filenames } = this._extractFilenames(text);

        try {
            // 使用 MyMemory 翻译 API（免费，无需认证）
            const url = `https://api.mymemory.translated.net/get?q=${encodeURIComponent(textWithPlaceholders)}&langpair=en|zh`;
            const response = await fetch(url);

            if (!response.ok) {
                console.warn("[OpenCodeService] 翻译 API 请求失败:", response.status);
                return text;
            }

            const data = await response.json() as {
                responseStatus?: number;
                responseData?: {
                    translatedText?: string;
                };
            };

            // 检查响应状态
            if (data.responseStatus !== 200) {
                console.warn("[OpenCodeService] 翻译 API 返回错误状态:", data.responseStatus);
                return text;
            }

            // 提取翻译结果
            let translated = data.responseData?.translatedText;
            if (translated) {
                // 还原文件名
                translated = this._restoreFilenames(translated, filenames);

                // 缓存结果
                this._translationCache.set(text, translated);
                return translated;
            }

            return text;
        } catch (error) {
            console.warn("[OpenCodeService] 翻译失败:", error);
            return text;
        }
    }

    /**
     * 释放当前项目实例（强制服务器重新读取配置）
     * 当 MCP 配置、Skills 等发生变化时调用
     */
    async disposeInstance(): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log("[OpenCodeService] 释放项目实例，强制重新加载配置");
            await this._client.instance.dispose();
            console.log("[OpenCodeService] 项目实例已释放");
        } catch (error) {
            console.error("[OpenCodeService] 释放项目实例失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 检查是否有正在运行的会话
     * @returns 是否有正在运行的会话
     */
    hasRunningSession(): boolean {
        for (const session of this._activeSessions.values()) {
            if (session.status === OpenCodeSessionStatus.RUNNING) {
                return true;
            }
        }
        return false;
    }

    /**
     * 释放所有项目实例（全局重新加载）
     * 强制服务器重新初始化所有项目实例
     */
    async disposeAllInstances(): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log("[OpenCodeService] 释放所有项目实例，强制全局重新加载");
            await this._client.global.dispose();
            console.log("[OpenCodeService] 所有项目实例已释放");
        } catch (error) {
            console.error("[OpenCodeService] 释放所有项目实例失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    // ============================================================================
    // Team 模式支持
    // ============================================================================

    /**
     * 检查是否处于 Team 模式
     * 通过检查当前 cwd 下是否存在 .opencode/cannbot-manifest.json 文件来判断
     */
    async isTeamMode(): Promise<boolean> {
        if (!this._cwd) {
            return false;
        }

        const manifestPath = path.join(this._cwd, ".opencode", "cannbot-manifest.json");
        try {
            const fs = await import("fs/promises");
            await fs.access(manifestPath);
            return true;
        } catch {
            return false;
        }
    }

    /**
     * 进入 Team 模式
     * 1. 保存原始 cwd
     * 2. 通过 VS Code 命令调用 SkillsManager 的 cloneSkillsRepo 确保 .cannbot-skills/ 存在
     * 3. 执行 team 的 init.sh
     * 4. 设置 cwd 为 team 目录
     * 5. 重启 OpenCode 服务
     * 6. 触发 teamModeChanged 事件
     *
     * @param teamName Team 名称（目录名）
     * @param workDir 工作目录
     */
    async enterTeamMode(teamName: string, workDir: string): Promise<void> {
        console.log("[OpenCodeService] 进入 Team 模式:", { teamName, workDir });

        try {
            // 1+2. 优先使用 SkillsManager 缓存（getAvailableTeams 时已预执行 clone + init.sh）
            let skillsDir: string | undefined;
            let teamDir: string | undefined;
            let initShPreDone = false;

            try {
                const cachedSkillsDir = await vscode.commands.executeCommand<string | undefined>("cannbot.getSkillsDirCached", workDir);
                const cachedTeamDir = await vscode.commands.executeCommand<string | undefined>("cannbot.getTeamDirCached", workDir, teamName);
                const preDone = await vscode.commands.executeCommand<boolean>("cannbot.isInitShDone", workDir, teamName);
                if (cachedSkillsDir && cachedTeamDir) {
                    skillsDir = cachedSkillsDir;
                    teamDir = cachedTeamDir;
                    initShPreDone = preDone;
                    console.log("[OpenCodeService] 使用缓存: skillsDir =", skillsDir, "teamDir =", teamDir, "initShPreDone =", initShPreDone);
                }
            } catch { /* 缓存命令不存在，走原路径 */ }

            // 缓存未命中，走原有 cloneSkillsRepo + getTeamDir 路径
            if (!skillsDir || !teamDir) {
                console.log("[OpenCodeService] 缓存未命中，执行 cloneSkillsRepo + getTeamDir");
                const skillsRepoResult = await vscode.commands.executeCommand<{
                    success: boolean;
                    skillsDir?: string;
                    error?: string;
                }>("cannbot.cloneSkillsRepo", workDir);

                if (!skillsRepoResult?.success) {
                    throw new Error(skillsRepoResult?.error || "克隆 skills 仓库失败");
                }
                skillsDir = skillsRepoResult.skillsDir;

                const teamDirResult = await vscode.commands.executeCommand<{
                    success: boolean;
                    teamDir?: string;
                    error?: string;
                }>("cannbot.getTeamDir", workDir, teamName);

                if (!teamDirResult?.success || !teamDirResult.teamDir) {
                    throw new Error(teamDirResult?.error || "获取 Team 目录失败");
                }
                teamDir = teamDirResult.teamDir;
            }

            // 3. 如果 init.sh 未预执行，则执行；否则验证 .opencode/ 存在
            const teamOpenCodeDir = path.join(teamDir, ".opencode");
            if (!initShPreDone || !await existsAsync(teamOpenCodeDir)) {
                console.log("[OpenCodeService] init.sh 未预执行，执行中...");
                try {
                    const initShPath = path.join(teamDir, "init.sh");
                    const { stdout, stderr } = await execFileAsync(
                        "bash",
                        [initShPath, "project", "opencode"],
                        {
                            cwd: teamDir,
                            timeout: 60000,
                        }
                    );
                    if (stdout) console.log("[OpenCodeService] init.sh stdout:", stdout);
                    if (stderr) console.log("[OpenCodeService] init.sh stderr:", stderr);
                } catch (initError: any) {
                    const errorMsg = initError?.message || String(initError);
                    console.error("[OpenCodeService] init.sh 执行失败:", errorMsg);
                    throw new Error(`执行 init.sh 失败: ${errorMsg}`);
                }
            } else {
                console.log("[OpenCodeService] init.sh 已预执行，跳过");
            }

            // 4. 将 workspace .opencode/ 指向 team 的内容
            // 优先读 .claude-plugin/plugin.json 的 agents[]/skills[] 做逐个软链（解耦 init.sh 约定）
            // 若 plugin.json 不存在则退化到 teamDir/.opencode/ 布局（init.sh 旧约定）
            console.log("[OpenCodeService] 步骤4: 配置 workspace .opencode/ 指向 team 内容");
            const workspaceOpenCodeDir = path.join(workDir, ".opencode");
            await mkdirAsync(workspaceOpenCodeDir, { recursive: true });

            // --- 解析 plugin.json ---
            // 优先级：1) cloned teamDir/.claude-plugin/plugin.json
            //         2) bundled plan/skills/{teamRelPath}/.claude-plugin/plugin.json（插件自持元数据）
            //         3) 退化到 init.sh 旧布局
            const clonedSkillsRoot = skillsDir!;
            const teamRelPath = path.relative(clonedSkillsRoot, teamDir);
            // __dirname = extensions/vscode/out/  →  plan/skills/ 在上一级
            const bundledPlanSkillsDir = path.join(__dirname, "..", "plan", "skills");

            let resolvedPluginJsonPath: string | null = null;
            let pluginPathBase: string = "";

            const clonedPluginJsonPath = path.join(teamDir, ".claude-plugin", "plugin.json");
            if (await existsAsync(clonedPluginJsonPath)) {
                resolvedPluginJsonPath = clonedPluginJsonPath;
                pluginPathBase = teamDir; // 相对于 teamDir 解析（plugin.json 里 ./agents/ 等路径相对于 team 目录）
                console.log("[OpenCodeService] 使用 cloned plugin.json:", clonedPluginJsonPath);
            } else {
                const bundledPluginJsonPath = path.join(bundledPlanSkillsDir, teamRelPath, ".claude-plugin", "plugin.json");
                if (await existsAsync(bundledPluginJsonPath)) {
                    resolvedPluginJsonPath = bundledPluginJsonPath;
                    pluginPathBase = clonedSkillsRoot; // 相对于 cloned root 解析
                    console.log("[OpenCodeService] 使用 bundled plugin.json:", bundledPluginJsonPath);
                }
            }

            let agentSrcPaths: string[] = [];
            let skillSrcPaths: string[] = [];
            if (resolvedPluginJsonPath) {
                try {
                    const manifest = JSON.parse(await fs.promises.readFile(resolvedPluginJsonPath, "utf-8"));
                    // 字段名容错: agents / agent_files / agentList
                    const agentsRaw: string[] = manifest.agents ?? manifest.agent_files ?? manifest.agentList ?? [];
                    // 字段名容错: skills / skill_paths / skillList
                    const skillsRaw: string[] = manifest.skills ?? manifest.skill_paths ?? manifest.skillList ?? [];
                    agentSrcPaths = agentsRaw.map((p: string) => path.resolve(pluginPathBase, p));
                    skillSrcPaths = skillsRaw.map((p: string) => path.resolve(pluginPathBase, p));
                    console.log(`[OpenCodeService] plugin.json: ${agentSrcPaths.length} agents, ${skillSrcPaths.length} skills`);
                } catch (e) {
                    console.warn("[OpenCodeService] plugin.json 解析失败，退化到 init.sh 布局:", e);
                }
            }

            // 4a. skills
            // 不走 _prepareSymlinkTarget 的 "backup if not symlink" 语义：
            // <workDir>/.opencode/skills/ 在 plugin.json 驱动下是我们新建的实体目录（内部
            // 仅含 symlink 子项），在 init.sh 布局下是整目录 symlink。两种都由我们独占管理，
            // 不属于用户数据，没有备份必要。旧实现会把"plugin.json 实体目录"误当用户数据
            // 备份成 skills.pre-team-backup；下次 exitTeamMode 做 rename(backup → skills)
            // 时 skills 非空即踩 ENOTEMPTY（pre-R4 historical bug）。
            // 直接 rm -rf 目标和残留 backup，简单且幂等。
            const workspaceSkillsPath = path.join(workspaceOpenCodeDir, "skills");
            const skillsBackupPath = workspaceSkillsPath + ".pre-team-backup";
            await fs.promises.rm(workspaceSkillsPath, { recursive: true, force: true });
            await fs.promises.rm(skillsBackupPath, { recursive: true, force: true });
            if (skillSrcPaths.length > 0) {
                // plugin.json 驱动：逐个 skill 目录软链，互相独立
                await mkdirAsync(workspaceSkillsPath, { recursive: true });
                for (const skillSrc of skillSrcPaths) {
                    const dst = path.join(workspaceSkillsPath, path.basename(skillSrc));
                    await symlinkAsync(skillSrc, dst).catch((e: any) => { if (e.code !== "EEXIST") throw e; });
                }
                console.log(`[OpenCodeService] skills: linked ${skillSrcPaths.length} via plugin.json`);
            } else {
                // fallback: init.sh 布局 — 整个 skills 目录软链
                const teamSkillsPath = path.join(teamOpenCodeDir, "skills");
                if (await existsAsync(teamSkillsPath)) {
                    await symlinkAsync(teamSkillsPath, workspaceSkillsPath);
                    console.log("[OpenCodeService] skills symlink (init.sh layout):", workspaceSkillsPath, "→", teamSkillsPath);
                }
            }

            // 4b. agents：先清空所有旧软链，再链接本 team 的 agents
            // TODO(R4-followup): non-symlink entries in agents/ are silently preserved,
            // not a crasher but leaks（与 skills 的 ENOTEMPTY 同类语义问题，但 agents 这里
            // 不做 rename、没有 crasher；若用户手动在 .opencode/agents/ 放非 symlink 文件
            // 会残留。单独跟进，不在本 fix scope 内）。
            const workspaceAgentsPath = path.join(workspaceOpenCodeDir, "agents");
            try {
                const s = await lstatAsync(workspaceAgentsPath);
                if (s.isSymbolicLink()) await unlinkAsync(workspaceAgentsPath);
            } catch { /* 不存在，正常 */ }
            await mkdirAsync(workspaceAgentsPath, { recursive: true });
            try {
                for (const entry of await readdirAsync(workspaceAgentsPath)) {
                    const p = path.join(workspaceAgentsPath, entry);
                    if ((await lstatAsync(p)).isSymbolicLink()) await unlinkAsync(p);
                }
            } catch { /* 忽略 */ }
            if (agentSrcPaths.length > 0) {
                // plugin.json 驱动：逐个 agent 文件软链
                for (const agentSrc of agentSrcPaths) {
                    const dst = path.join(workspaceAgentsPath, path.basename(agentSrc));
                    await symlinkAsync(agentSrc, dst).catch((e: any) => { if (e.code !== "EEXIST") throw e; });
                }
                console.log(`[OpenCodeService] agents: linked ${agentSrcPaths.length} via plugin.json`);
            } else {
                // fallback: init.sh 布局 — 从 teamDir/.opencode/agents/ 读文件列表
                const teamAgentsPath = path.join(teamOpenCodeDir, "agents");
                if (await existsAsync(teamAgentsPath)) {
                    for (const agentFile of await readdirAsync(teamAgentsPath)) {
                        const src = path.join(teamAgentsPath, agentFile);
                        const dst = path.join(workspaceAgentsPath, agentFile);
                        await symlinkAsync(src, dst).catch((e: any) => { if (e.code !== "EEXIST") throw e; });
                    }
                    console.log("[OpenCodeService] agents: linked via init.sh layout");
                }
            }

            // 4c. AGENTS.md：symlink 到 <workDir>/AGENTS.md（OpenCode 原生扫描路径）
            // OpenCode server 启动时仅扫描 <workDir>/AGENTS.md 和 ~/.config/opencode/AGENTS.md，
            // 之前放在 <workDir>/.opencode/AGENTS.md 的 symlink 不会被扫到，导致靠 system prompt
            // 硬指令让 LLM 主动 Read 的 workaround（见 opencode-prompts.ts 旧实现）。
            const workspaceAgentsMdPath = path.join(workDir, "AGENTS.md");
            const agentsMdBackupPath = workspaceAgentsMdPath + ".pre-team-backup";
            await this._prepareSymlinkTarget(workspaceAgentsMdPath, agentsMdBackupPath);
            const agentsMdCandidates = [
                path.join(teamOpenCodeDir, "AGENTS.md"),         // init.sh 约定（当前主路径）
                path.join(teamDir, "AGENTS.md"),                 // 直接在 team 目录
                path.join(teamDir, ".claude-plugin", "AGENTS.md"), // 未来可能的约定
            ];
            for (const candidate of agentsMdCandidates) {
                if (await existsAsync(candidate)) {
                    await symlinkAsync(candidate, workspaceAgentsMdPath);
                    console.log("[OpenCodeService] AGENTS.md symlink:", workspaceAgentsMdPath, "→", candidate);
                    break;
                }
            }

            // 4d. 将 .cannbot-skills/ 加入 ignore，防止 AI 看到其他 team
            await this._addToIgnoreFile(path.join(workDir, ".gitignore"), ".cannbot-skills/");
            await this._addToIgnoreFile(path.join(workspaceOpenCodeDir, "ignore"), ".cannbot-skills/");
            // AGENTS.md 现位于 <workDir>/ 根目录（由 OpenCode 原生扫描注入 system prompt），
            // 加入 OpenCode 内部 ignore 可避免 AI 在会话里把它当普通文件 Read/Edit 污染 symlink。
            // 故意不加到 .gitignore：是否把 AGENTS.md 纳入版本控制由用户项目约定决定。
            await this._addToIgnoreFile(path.join(workspaceOpenCodeDir, "ignore"), "AGENTS.md");

            // 4f. 写 permission.skill/task 白名单 + 把 manifest 复制到 workspace
            // 作用：即使 4a/4b 的 symlink 漏掉什么，OpenCode 对未授权 skill/subagent 的调用也会 deny。
            // 顺手把 <teamDir>/.opencode/cannbot-manifest.json 复制到 <workDir>/.opencode/，
            // 让 isTeamMode() 能读到 manifest 真正生效（原实现 init.sh 只写到 teamDir，
            // 而 isTeamMode() 读 workDir，两路径不对齐导致判断恒为 false）。
            await this._writeTeamPermissions(workDir, teamDir).catch((e: any) =>
                console.warn("[OpenCodeService] 写入 team permission 白名单失败（non-fatal）:", e?.message ?? e)
            );

            // 4e. 异步执行 session-start hook（克隆参考仓库等，不阻塞 team 进入）
            // TODO(R4): hook 脚本内部第 2 段输出的 `additional_context` JSON 仅被 Claude Code
            // 的 hook 系统消费；OpenCode 模式下这段 stdout 无处被读，只有第 1 段（ensure
            // asc-devkit 克隆+清洗）作为纯副作用仍然有用。待 R4 channel 切换评估时决定：
            // 拆分为 "opencode-session-start" / "claude-session-start" 两个脚本，或改为 hook 内
            // 自行判断协议后写入 AGENTS.md 扩展段。
            const runHookScript = path.join(teamDir, ".claude-plugin", "hooks", "run-hook.cmd");
            if (await existsAsync(runHookScript)) {
                this._runSessionStartHook(runHookScript, teamDir).catch((e: any) =>
                    console.warn("[OpenCodeService] session-start hook failed (non-fatal):", e?.message ?? e)
                );
            }

            // 5. 保存 team 信息用于退出时清理
            this._activeTeamDir = teamDir;

            // 5. 先发射 teamModeServerRestarted 事件（通知前端清空 stale 数据、重置请求标志）
            // 必须在 restartServer() 之前发射，因为 restartServer() 会触发 connectionStatusChanged('connected')
            // 如果先重启再清空，前端会在重启后立即发请求（拿到旧数据），然后才清空标志
            console.log("[OpenCodeService] 步骤5: 发射 teamModeServerRestarted 事件");
            this.emit("teamModeServerRestarted", {});

            // 6. 重启 OpenCode 服务（cwd 不变，仍为用户工作区）
            console.log("[OpenCodeService] 步骤6: 重启 OpenCode 服务，cwd =", this._cwd);
            await this.restartServer();
            console.log("[OpenCodeService] 步骤6: 服务器重启完成");

            // 6b+7. 验证服务器 API 就绪 + 一次性获取所有数据（并行）
            // 合并原步骤 6b 和 7，避免重复请求 getConfig/getAgents
            console.log("[OpenCodeService] 步骤6b+7: 验证 API 就绪并获取所有数据...");
            let agentsData: any[] = [];
            let providersData: { providers: any[]; defaults: Record<string, string> } | null = null;
            let configData: any = null;
            let vcsData: any = null;
            let skillsData: any[] = [];
            for (let apiAttempt = 0; apiAttempt < 10; apiAttempt++) {
                try {
                    // 并行获取所有数据
                    [configData, agentsData, providersData, vcsData, skillsData] = await Promise.all([
                        this.getConfig(),
                        this.getAgents(),
                        this.getProviders(),
                        this.getVcsInfo().catch(() => null),
                        this.getSkills().catch(() => []),
                    ]);
                    if (providersData.providers.length > 0) {
                        console.log(`[OpenCodeService] API 就绪确认成功 (尝试 ${apiAttempt + 1}/10), agents: ${agentsData.length}, providers: ${providersData.providers.length}`);
                        break;
                    }
                    console.log(`[OpenCodeService] providers 为空，继续等待... (${apiAttempt + 1}/10)`);
                } catch {
                    console.log(`[OpenCodeService] API 未就绪，等待... (${apiAttempt + 1}/10)`);
                }
                await new Promise(r => setTimeout(r, 500));
            }

            // 如果 providers 验证轮后仍为空，最后再试一次退回全局配置
            if (!providersData || providersData.providers.length === 0) {
                console.log("[OpenCodeService] providers 仍为空，尝试退回全局配置...");
                providersData = await this.getProviders().catch(() => ({ providers: [], defaults: {} }));
            }

            // 7. 发射 teamModeReady 事件（带已确认的就绪数据，含 providers）
            console.log(`[OpenCodeService] 步骤7: 发射 teamModeReady 事件 (providers: ${providersData?.providers?.length ?? 0})`);
            this.emit("teamModeReady", {
                agents: agentsData,
                config: configData,
                vcs: vcsData,
                skills: skillsData,
                providers: providersData,
            });

            // 8. 触发 teamModeChanged 事件
            console.log("[OpenCodeService] 步骤8: 触发 teamModeChanged");
            this.emit("teamModeChanged", {
                isTeamMode: true,
                teamName,
                teamDir,
            });

            console.log("[OpenCodeService] Team 模式进入成功:", teamName);
        } catch (error) {
            console.error("[OpenCodeService] 进入 Team 模式失败:", error);
            // 尝试重启服务器以恢复一致性
            try {
                await this.restartServer();
            } catch (restartError) {
                console.error("[OpenCodeService] 恢复服务器状态失败:", restartError);
            }
            throw error;
        }
    }

    /**
     * 退出 Team 模式
     * 1. 恢复原始 cwd
     * 2. 清除原始 cwd 保存
     * 3. 重启 OpenCode 服务
     * 4. 触发 teamModeChanged 事件
     * 5. 不删除 .cannbot-skills/
     */
    async exitTeamMode(): Promise<void> {
        console.log("[OpenCodeService] 退出 Team 模式");

        if (!this._activeTeamDir) {
            const errorMsg = "没有活跃的 Team 模式，可能已经退出";
            console.warn("[OpenCodeService]", errorMsg);
            throw new Error(errorMsg);
        }

        try {
            const workDir = this._cwd;
            if (!workDir) {
                throw new Error("工作目录未设置");
            }

            const workspaceOpenCodeDir = path.join(workDir, ".opencode");

            // 1. 移除 skills 目录（无论是 symlink 还是实体目录），恢复备份
            // plugin.json 驱动下 <workDir>/.opencode/skills/ 是我们新建的实体目录（内部
            // 是逐个 skill 的 symlink），不是用户数据；init.sh 布局下它是整目录 symlink。
            // 两种形态都需要清掉才能让后面的 rename(backup → skills) 不踩 ENOTEMPTY。
            // 旧实现 `if (isSymbolicLink) unlink` 仅处理了第二种形态，plugin.json 形态下
            // 实体目录被留在原地，rename backup 到非空目录即崩（pre-R4 historical bug）。
            const workspaceSkillsPath = path.join(workspaceOpenCodeDir, "skills");
            await fs.promises.rm(workspaceSkillsPath, { recursive: true, force: true });
            const skillsBackupPath = workspaceSkillsPath + ".pre-team-backup";
            if (await existsAsync(skillsBackupPath)) {
                await renameAsync(skillsBackupPath, workspaceSkillsPath);
            }

            // 2. 清除 agents 目录里所有 symlink（enterTeamMode 放进去的都是 symlink）
            const workspaceAgentsPath = path.join(workspaceOpenCodeDir, "agents");
            try {
                for (const entry of await readdirAsync(workspaceAgentsPath)) {
                    const p = path.join(workspaceAgentsPath, entry);
                    const s = await lstatAsync(p);
                    if (s.isSymbolicLink()) await unlinkAsync(p);
                }
            } catch { /* 不存在，忽略 */ }

            // 3. 移除 AGENTS.md 符号链接，恢复备份
            // 位置：<workDir>/AGENTS.md（OpenCode 原生扫描路径，与 enterTeamMode 4c 对称）
            const workspaceAgentsMdPath = path.join(workDir, "AGENTS.md");
            try {
                const stat = await lstatAsync(workspaceAgentsMdPath);
                if (stat.isSymbolicLink()) await unlinkAsync(workspaceAgentsMdPath);
            } catch { /* 不存在，忽略 */ }
            const agentsMdBackupPath = workspaceAgentsMdPath + ".pre-team-backup";
            if (await existsAsync(agentsMdBackupPath)) {
                await renameAsync(agentsMdBackupPath, workspaceAgentsMdPath);
            }

            // 3b. 清除 permission 白名单 + 删除 workspace 的 manifest 副本
            //    与 enterTeamMode 步骤 4f 对称：保守清理——只清 permission.skill/task 两字段，
            //    其他 permission.* 与顶层字段保持原样，避免误伤用户自定义的 permission.edit/bash。
            await this._clearTeamPermissions(workDir).catch((e: any) =>
                console.warn("[OpenCodeService] 清理 team permission 白名单失败（non-fatal）:", e?.message ?? e)
            );

            // 4. 清除 team 状态
            this._activeTeamDir = null;

            // 4. 先发射 teamModeServerRestarted 事件（通知前端清空 stale 数据）
            // 必须在 restartServer() 之前，防止前端在重启后立即发请求
            console.log("[OpenCodeService] 步骤4: 发射 teamModeServerRestarted 事件");
            this.emit("teamModeServerRestarted", {});

            // 5. 重启 OpenCode 服务
            console.log("[OpenCodeService] 重启 OpenCode 服务...");
            await this.restartServer();

            // 6. 验证服务器 API 就绪，获取最新数据
            console.log("[OpenCodeService] 步骤6: 验证服务器 API 就绪...");
            let agentsData: any[] = [];
            for (let apiAttempt = 0; apiAttempt < 10; apiAttempt++) {
                try {
                    await this.getConfig();
                    agentsData = await this.getAgents();
                    console.log(`[OpenCodeService] 退出 Team 模式 API 就绪确认成功 (尝试 ${apiAttempt + 1}/10), agents: ${agentsData.length}`);
                    break;
                } catch {
                    console.log(`[OpenCodeService] API 未就绪，等待... (${apiAttempt + 1}/10)`);
                    await new Promise(r => setTimeout(r, 500));
                }
            }

            // 7. 发射 teamModeReady 事件（带已确认的就绪数据）
            const configData = await this.getConfig().catch(() => null);
            const vcsData = await this.getVcsInfo().catch(() => null);
            const skillsData = await this.getSkills().catch(() => []);
            console.log("[OpenCodeService] 步骤7: 发射 teamModeReady 事件");
            this.emit("teamModeReady", {
                agents: agentsData,
                config: configData,
                vcs: vcsData,
                skills: skillsData,
            });

            // 8. 触发 teamModeChanged 事件
            this.emit("teamModeChanged", {
                isTeamMode: false,
            });

            // 9. Phase 5: 结束 team 生命周期（清上下文 + 推 teamEnded）
            this._endActiveTeam("exited");

            console.log("[OpenCodeService] Team 模式退出成功");
        } catch (error) {
            console.error("[OpenCodeService] 退出 Team 模式失败:", error);
            throw error;
        }
    }

    // ========================================================================
    // Phase 3: Team 启动 / Skill 调用 / 隐式模式
    // ========================================================================

    /**
     * 获取当前隐式会话模式（供 webview 只读展示）。
     * - 若文件系统层面处于 Team 模式 → "team"
     * - 否则默认 "agent"（"ask" 由 UI 控制 promptMode=plan 时推断，这里给默认值）
     */
    async getActiveMode(): Promise<{
        mode: "ask" | "agent" | "team";
        teamName?: string;
        teamDir?: string;
    }> {
        const inTeam = await this.isTeamMode();
        if (inTeam && this._activeTeamDir) {
            return {
                mode: "team",
                teamName: path.basename(this._activeTeamDir),
                teamDir: this._activeTeamDir,
            };
        }
        return { mode: "agent" };
    }

    /**
     * 启动 Team：
     * 1. 若当前不在对应 Team 模式，则调用 enterTeamMode（执行 init.sh + 符号链接）
     * 2. 确保有可用 session（没有则创建）
     * 3. 组装启动 prompt 并通过 sendMessage 发送
     * 4. 发射 teamStarted 事件（调用方负责持久化 lastSession）
     *
     * @returns sessionId（可能是已有或新建）
     */
    async startTeam(params: {
        teamName: string;
        directory: string;
        description?: string;
    }): Promise<{ sessionId: string; teamDir: string | null }> {
        const { teamName, directory, description } = params;
        if (!teamName || typeof teamName !== "string") {
            throw new Error("teamName 不能为空");
        }
        if (!directory || typeof directory !== "string") {
            throw new Error("directory 不能为空");
        }

        console.log("[OpenCodeService] startTeam:", { teamName, directory });

        // 0. 语义明确："startTeam = 新对话"。清空扩展侧缓存的 session id，
        // 确保步骤 3 一定走 createSession 分支。不这么做的话：同 team 重入 /
        // team A → B 切换都会复用上一次的 session（前端 setCurrentSessionId(null)
        // 只动 webview store，扩展侧的 this._currentSessionId 没动，步骤 3
        // 的 `if (!sessionId)` 判断恒为 false，createSession 永远跑不到）。
        // 用户想继续上次对话的路径由 ContinueLastCard 兜底，不走 startTeam。
        this._currentSessionId = null;

        // 1. 切换 cwd 到用户选择的目录
        if (this._cwd !== directory) {
            this.setCwd(directory);
        }

        // 2. 进入 Team 模式（幂等：enterTeamMode 内部会清理残留符号链接）
        // 只有当前不是同一 team 时才重新进入，避免无谓重启
        const alreadyInTeam = await this.isTeamMode();
        const currentTeamName = this._activeTeamDir ? path.basename(this._activeTeamDir) : null;
        if (!alreadyInTeam || currentTeamName !== teamName) {
            await this.enterTeamMode(teamName, directory);
        } else {
            console.log("[OpenCodeService] 已处于目标 Team 模式，跳过 enterTeamMode:", teamName);
        }

        // 3. 确保有可用 session（步骤 0 已清空 _currentSessionId，此处必然创建新 session）
        // 显式类型：否则 TS 基于步骤 0 的 `= null` 把字段收窄为 literal null，
        // 下游 sessionId 赋 string 和 return 都会类型不兼容。
        let sessionId: string | null = this._currentSessionId;
        if (!sessionId) {
            console.log("[OpenCodeService] 无活跃 session，创建新 session");
            sessionId = await this.createSession(directory);
            this.setSessionId(sessionId);
        }

        // 4. 组装启动 prompt
        // enterTeamMode 已将该 team 的 agents/skills 软链接到 .opencode/ 下，
        // 无需发 /team-start 指令（OpenCode 不识别），直接发用户需求即可
        const lines: string[] = [];
        if (description && description.trim()) {
            lines.push(description.trim());
        } else {
            lines.push(`请开始 ${teamName} 的工作流程`);
        }
        const prompt = lines.join("\n");

        // 5. 发送到 agent（复用 sendMessage）
        try {
            await this.sendMessage(sessionId, prompt);
        } catch (err) {
            console.error("[OpenCodeService] startTeam sendMessage 失败:", err);
            throw err;
        }

        // 6. 发射事件
        this.emit("teamStarted", {
            teamName,
            teamDir: this._activeTeamDir,
            directory,
            sessionId,
            startedAt: Date.now(),
        });

        // 7. 初始化 team 进度上下文（调用方可随后通过 reportTeamProgress 更新 totalSteps / label）
        this._activeTeamContext = {
            teamName,
            step: 1,
        };

        return { sessionId, teamDir: this._activeTeamDir };
    }

    /**
     * Update the active Team's progress counter. Callers with a precise step
     * signal (e.g. a Team orchestrator that emits STEP_DONE markers) should
     * prefer this over the todo-derived fallback. No-op if no active team.
     */
    reportTeamProgress(params: {
        step?: number;
        totalSteps?: number;
        stepLabel?: string;
        source?: string;
    }): void {
        const ctx = this._activeTeamContext;
        if (!ctx) {
            return;
        }
        if (typeof params.step === "number" && params.step > 0) {
            ctx.step = params.step;
        }
        if (typeof params.totalSteps === "number" && params.totalSteps > 0) {
            ctx.totalSteps = params.totalSteps;
        }
        if (typeof params.stepLabel === "string") {
            ctx.stepLabel = params.stepLabel;
        }
        this.emit("teamProgress", {
            teamName: ctx.teamName,
            step: ctx.step,
            totalSteps: ctx.totalSteps,
            stepLabel: ctx.stepLabel,
            source: params.source ?? "explicit",
        });
    }

    /**
     * Defensive parser for todo payloads. The SDK shape has drifted across
     * versions, so we accept either `{todos:[...]}` or the items directly.
     */
    private _extractTodos(
        properties: unknown,
    ): Array<{ content?: string; status?: string }> | null {
        if (!properties || typeof properties !== "object") {
            return null;
        }
        const anyProps = properties as Record<string, unknown>;
        const candidate = Array.isArray(anyProps.todos)
            ? anyProps.todos
            : Array.isArray(anyProps.items)
              ? anyProps.items
              : Array.isArray(properties)
                ? (properties as unknown[])
                : null;
        if (!candidate) {
            return null;
        }
        return candidate
            .filter((t): t is Record<string, unknown> => !!t && typeof t === "object")
            .map((t) => ({
                content: typeof t.content === "string" ? t.content : undefined,
                status: typeof t.status === "string" ? t.status : undefined,
            }));
    }

    /**
     * Emit teamEnded and clear the active team context. Idempotent: callers can
     * safely invoke even when no team is active (no-op in that case).
     */
    private _endActiveTeam(reason: "exited" | "user-stopped" | "error" | "completed", error?: string): void {
        const ctx = this._activeTeamContext;
        if (!ctx) {
            return;
        }
        this._activeTeamContext = null;
        this.emit("teamEnded", {
            teamName: ctx.teamName,
            ok: reason === "exited" || reason === "completed",
            reason,
            error,
        });
    }

    /**
     * 调用 Skill：根据 FORM.json 填写的 args 组装调用消息并发送。
     * 不切换到 Team 模式；保持当前 agent 模式。
     *
     * @returns sessionId
     */
    async invokeSkill(params: {
        skillName: string;
        args: Record<string, unknown>;
        forceNewSession?: boolean;
    }): Promise<{ sessionId: string }> {
        const { skillName, args, forceNewSession } = params;
        if (!skillName || typeof skillName !== "string") {
            throw new Error("skillName 不能为空");
        }

        console.log("[OpenCodeService] invokeSkill:", { skillName, argKeys: Object.keys(args || {}) });

        // Sanity check: front-end should replace ${var} placeholders before sending.
        // Any leftover suggests a schema resolver bug — warn loudly but still send,
        // so the user sees something actionable in the agent output.
        const unresolved = findUnresolvedPlaceholders(args);
        if (unresolved.length > 0) {
            console.warn(
                "[OpenCodeService] invokeSkill: args contain unresolved ${...} placeholders",
                { skillName, unresolved },
            );
        }

        // 1. 确保有可用 session（forceNewSession 时始终创建新会话）
        let sessionId = forceNewSession ? null : this._currentSessionId;
        if (!sessionId) {
            const dir = this._cwd || process.cwd();
            console.log("[OpenCodeService] 无活跃 session，创建新 session（cwd=%s）", dir);
            sessionId = await this.createSession(dir);
            this.setSessionId(sessionId);
        }

        // 2. 组装调用 prompt。使用稳定协议格式，便于 agent 端解析。
        //    /skill-invoke <skillName>
        //    ```json
        //    {...args}
        //    ```
        let argsJson: string;
        try {
            argsJson = JSON.stringify(args ?? {}, null, 2);
        } catch {
            argsJson = "{}";
        }
        const prompt = `/skill-invoke ${skillName}\n\`\`\`json\n${argsJson}\n\`\`\``;

        try {
            await this.sendMessage(sessionId, prompt);
        } catch (err) {
            console.error("[OpenCodeService] invokeSkill sendMessage 失败:", err);
            throw err;
        }

        this.emit("skillInvoked", {
            skillName,
            args: args ?? {},
            sessionId,
            invokedAt: Date.now(),
        });

        return { sessionId };
    }

    /**
     * 清理资源（扩展卸载时调用）
     */
    /**
     * 准备符号链接目标：删除已有的符号链接，或备份已有的目录/文件
     * 同时清理上次残留的备份文件
     */
    private async _prepareSymlinkTarget(targetPath: string, backupPath: string): Promise<void> {
        // 先清理上次残留的备份
        try {
            await fs.promises.rm(backupPath, { recursive: true, force: true });
        } catch {
            // 忽略
        }

        try {
            const stat = await lstatAsync(targetPath);
            if (stat.isSymbolicLink()) {
                await unlinkAsync(targetPath);
            } else {
                await renameAsync(targetPath, backupPath);
                console.log("[OpenCodeService] 已备份:", targetPath, "→", backupPath);
            }
        } catch {
            // 目标不存在，直接创建符号链接
        }
    }

    /**
     * 将条目添加到 ignore 文件（如 .gitignore 或 .opencode/ignore）
     * 如果条目已存在则跳过
     */
    /**
     * Execute the team's session-start hook script asynchronously.
     * Injects CLAUDE_PLUGIN_ROOT so the script can find its own assets.
     */
    private async _runSessionStartHook(scriptPath: string, teamDir: string): Promise<void> {
        console.log("[OpenCodeService] 执行 session-start hook:", scriptPath);
        await execFileAsync("bash", [scriptPath, "session-start"], {
            cwd: teamDir,
            env: { ...process.env, CLAUDE_PLUGIN_ROOT: teamDir },
            timeout: 30000,
        });
        console.log("[OpenCodeService] session-start hook 完成");
    }

    /**
     * 生成 team 专属的 permission 白名单写入 <workDir>/.opencode/opencode.json。
     *
     * 背景：OpenCode 原生只靠文件系统扫描决定哪些 skill/subagent 可用；我们的 init.sh
     * symlink 方案若漏了什么（如全局 ~/.agents/skills/、.claude/skills/ 项目级路径），
     * 未授权的 skill/subagent 就会泄漏到当前 team。permission.skill / permission.task
     * 在 OpenCode 启动时生效、"最后匹配胜出"，用作软白名单兜底。
     *
     * 同时：把 <teamDir>/.opencode/cannbot-manifest.json 复制一份到 <workDir>/.opencode/。
     * init.sh 只在 teamDir 写 manifest，而 isTeamMode() 读 workDir 的 manifest，两路径
     * 不对齐会让 team 模式判断恒为 false。复制是为让后续 isTeamMode / 其他消费者能读到。
     *
     * 合并策略（保守）：
     * - 读取已有的 opencode.json，仅覆盖 permission.skill 和 permission.task 两个字段；
     *   permission.edit / permission.bash / permission.read / 顶层其他字段保持原样。
     * - 若 opencode.json 不存在，新建一个只含 $schema + permission 的最小文件。
     *
     * 白名单来源（统一事实源，与 getSkills / getAgents 的 UI 过滤同源）：
     * - teamAllowlist.computeAllowList(manifest, userAllow) 返回 skillPatterns / taskPatterns
     * - manifest.installed_skills / installed_agents + ~/.config/cannbot/user-allowlist.json 并集
     * - 未命中白名单的全部 deny
     *
     * agent id 规则：taskPatterns 来自 manifest.installed_agents，可能含 .md 后缀（文件名形式）
     *   或已去后缀（id 形式）；本函数写 permission.task 前统一剥离 .md。user-allowlist 里
     *   由用户自行填写，用户应直接写 agent id（不带 .md），保持与 OpenCode permission.task 一致。
     */
    private async _writeTeamPermissions(workDir: string, teamDir: string): Promise<void> {
        const teamManifestPath = path.join(teamDir, ".opencode", "cannbot-manifest.json");
        if (!await existsAsync(teamManifestPath)) {
            console.warn("[OpenCodeService] team manifest 不存在，跳过 permission 白名单:", teamManifestPath);
            return;
        }

        // 1. 读 manifest（解析失败 → 跳过，与原逻辑一致）
        let manifest: import("./teamAllowlist").CannbotManifest;
        try {
            manifest = JSON.parse(await fs.promises.readFile(teamManifestPath, "utf-8"));
            if (typeof manifest !== "object" || manifest === null) {
                console.warn("[OpenCodeService] team manifest 不是对象，跳过 permission 白名单:", teamManifestPath);
                return;
            }
        } catch (e: any) {
            console.warn("[OpenCodeService] 解析 team manifest 失败，跳过 permission 白名单:", e?.message ?? e);
            return;
        }

        // 2. 复制 manifest 到 workspace（isTeamMode() 读取位置）
        const workspaceOpenCodeDir = path.join(workDir, ".opencode");
        await mkdirAsync(workspaceOpenCodeDir, { recursive: true });
        const workspaceManifestPath = path.join(workspaceOpenCodeDir, "cannbot-manifest.json");
        try {
            await fs.promises.copyFile(teamManifestPath, workspaceManifestPath);
            console.log("[OpenCodeService] manifest 已复制到 workspace:", workspaceManifestPath);
        } catch (e: any) {
            console.warn("[OpenCodeService] 复制 manifest 到 workspace 失败（non-fatal）:", e?.message ?? e);
        }

        // 3. 调用统一事实源：合并 manifest + user-allowlist
        //    与 getSkills / getAgents 消费的是同一个函数，杜绝 UI / server 行为 drift。
        const userAllow = await readUserAllowlist();
        const { skillPatterns, taskPatterns } = computeAllowList(manifest, userAllow);

        // 4. 组装 permission.skill 白名单
        //    skill pattern 原样映射（OpenCode 支持 `*` glob + 精确匹配）
        const skillPermission: Record<string, "allow" | "deny"> = { "*": "deny" };
        for (const p of skillPatterns) {
            if (typeof p !== "string" || p.length === 0) continue;
            if (p === "*") continue; // 不覆盖兜底的 "*": "deny"
            skillPermission[p] = "allow";
        }

        // 5. 组装 permission.task 白名单
        //    taskPatterns 来自 computeAllowList，其 installed_agents 已经在 readCannbotManifest
        //    入口剥过 .md 后缀（ERR-20260422-001 治根），此处直接映射即可，无需再剥。
        const taskPermission: Record<string, "allow" | "deny"> = { "*": "deny" };
        for (const p of taskPatterns) {
            if (typeof p !== "string" || p.length === 0) continue;
            if (p === "*") continue;
            taskPermission[p] = "allow";
        }

        // 6. 读/合并 opencode.json，仅覆盖 permission.skill / permission.task 两字段
        const workspaceConfigPath = path.join(workspaceOpenCodeDir, "opencode.json");
        let config: Record<string, any> = {};
        if (await existsAsync(workspaceConfigPath)) {
            try {
                config = JSON.parse(await fs.promises.readFile(workspaceConfigPath, "utf-8"));
            } catch (e: any) {
                console.warn("[OpenCodeService] 解析现有 opencode.json 失败，覆盖为新配置:", e?.message ?? e);
                config = {};
            }
        } else {
            // 新建时带上 $schema 便于用户编辑时有 IDE 提示
            config.$schema = "https://opencode.ai/config.json";
        }
        if (!config.permission || typeof config.permission !== "object") {
            config.permission = {};
        }
        config.permission.skill = skillPermission;
        config.permission.task = taskPermission;

        await fs.promises.writeFile(
            workspaceConfigPath,
            JSON.stringify(config, null, 2) + "\n",
            "utf-8",
        );
        console.log(
            "[OpenCodeService] permission 白名单已写入:",
            workspaceConfigPath,
            `(skills=${skillPatterns.length}, tasks=${taskPatterns.length}, userAllow=${userAllow ? "yes" : "no"})`,
        );
    }

    /**
     * 反向清理 team 专属的 permission 白名单（与 _writeTeamPermissions 对称）。
     *
     * 只清 permission.skill 和 permission.task 两个字段，其他 permission.* 与顶层
     * 字段一律保留——用户可能在同一个 opencode.json 里放了自己的 permission.edit/bash。
     * 清完后若 permission 为空对象则删 permission，若整个 config 变空则删文件。
     * 顺带删除 workspace 的 manifest 副本（enterTeamMode 4f 复制过去的）。
     */
    private async _clearTeamPermissions(workDir: string): Promise<void> {
        const workspaceOpenCodeDir = path.join(workDir, ".opencode");

        // 1. 清 opencode.json 的 permission.skill / permission.task
        const workspaceConfigPath = path.join(workspaceOpenCodeDir, "opencode.json");
        if (await existsAsync(workspaceConfigPath)) {
            try {
                const config = JSON.parse(await fs.promises.readFile(workspaceConfigPath, "utf-8")) as Record<string, any>;
                if (config.permission && typeof config.permission === "object") {
                    delete config.permission.skill;
                    delete config.permission.task;
                    if (Object.keys(config.permission).length === 0) {
                        delete config.permission;
                    }
                }
                // 若除 $schema 外无其他字段，整文件删
                const remainingKeys = Object.keys(config).filter((k) => k !== "$schema");
                if (remainingKeys.length === 0) {
                    await fs.promises.unlink(workspaceConfigPath);
                    console.log("[OpenCodeService] opencode.json 已清理并删除（仅剩 $schema）:", workspaceConfigPath);
                } else {
                    await fs.promises.writeFile(
                        workspaceConfigPath,
                        JSON.stringify(config, null, 2) + "\n",
                        "utf-8",
                    );
                    console.log("[OpenCodeService] 已清除 permission.skill/task:", workspaceConfigPath);
                }
            } catch (e: any) {
                console.warn("[OpenCodeService] 清理 opencode.json 失败（non-fatal）:", e?.message ?? e);
            }
        }

        // 2. 删 workspace manifest 副本
        const workspaceManifestPath = path.join(workspaceOpenCodeDir, "cannbot-manifest.json");
        try {
            await fs.promises.unlink(workspaceManifestPath);
            console.log("[OpenCodeService] 已删除 workspace manifest 副本:", workspaceManifestPath);
        } catch (e: any) {
            if (e?.code !== "ENOENT") {
                console.warn("[OpenCodeService] 删除 workspace manifest 副本失败（non-fatal）:", e?.message ?? e);
            }
        }
    }

    private async _addToIgnoreFile(ignoreFilePath: string, entry: string): Promise<void> {
        try {
            let content = "";
            if (await existsAsync(ignoreFilePath)) {
                content = await fs.promises.readFile(ignoreFilePath, "utf-8");
            }
            // 检查是否已存在
            const lines = content.split("\n");
            if (lines.some(line => line.trim() === entry)) {
                return; // 已存在，跳过
            }
            // 追加
            const newContent = content.endsWith("\n") || content === ""
                ? content + entry + "\n"
                : content + "\n" + entry + "\n";
            // 确保目录存在
            await mkdirAsync(path.dirname(ignoreFilePath), { recursive: true });
            await fs.promises.writeFile(ignoreFilePath, newContent, "utf-8");
            console.log("[OpenCodeService] 已添加", entry, "到", ignoreFilePath);
        } catch (error) {
            console.warn("[OpenCodeService] 添加 ignore 条目失败:", error);
        }
    }

    async dispose(): Promise<void> {
        await this.shutdown();
        this.removeAllListeners();
    }

    /**
     * 同步发 SIGTERM 给 server 子进程
     *
     * 专供 VS Code extension.ts 的 deactivate() 使用 —— deactivate 不 await 异步函数，
     * 正常 dispose() 链路（5s SIGTERM→SIGKILL）往往赶不上进程退出。这里直接一次
     * SIGTERM 让 server 快速开始退出，异步 disposable 里完成 SIGKILL 兜底。
     */
    killServerSync(): void {
        try {
            const pid = this._serverProcess?.pid;
            if (pid) {
                killProcessGroup(pid, "SIGTERM");
            }
        } catch {
            // ignore
        }
    }
}

/**
 * Recursively scan a value tree for unresolved `${name}` placeholders. The
 * front-end schema resolver is expected to replace these before sending, so
 * anything left over is a bug worth surfacing in logs.
 */
function findUnresolvedPlaceholders(value: unknown, path: string = ""): string[] {
    const out: string[] = [];
    const re = /\$\{[^}]+\}/g;
    const walk = (v: unknown, p: string): void => {
        if (typeof v === "string") {
            const matches = v.match(re);
            if (matches) {
                for (const m of matches) {
                    out.push(p ? `${p}=${m}` : m);
                }
            }
        } else if (Array.isArray(v)) {
            v.forEach((item, i) => walk(item, `${p}[${i}]`));
        } else if (v && typeof v === "object") {
            for (const [k, nested] of Object.entries(v as Record<string, unknown>)) {
                walk(nested, p ? `${p}.${k}` : k);
            }
        }
    };
    walk(value, path);
    return out;
}