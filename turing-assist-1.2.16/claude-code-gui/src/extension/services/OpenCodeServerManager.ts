/**
 * OpenCodeServerManager — Phase 1: opencode serve 进程生命周期管理
 *
 * 从 OpenCodeService 中拆出的 server 进程管理逻辑。
 * 职责单一：spawn/kill/restart opencode serve 进程，管理端口和 lockfile。
 *
 * 架构评审 P0 #2: "OpenCodeService 3215 行耦合 server 管理 + client 通信"
 * 拆分后：OpenCodeServerManager 管进程，OpenCodeService 管 SDK 调用。
 *
 * 使用方式:
 *   const mgr = new OpenCodeServerManager();
 *   const url = await mgr.startServer();
 *   const client = createOpencodeClient({ baseUrl: url });
 */

import { ChildProcess, spawn, exec, execFile } from "child_process";
import * as fs from "fs";
import * as net from "net";
import * as vscode from "vscode";
import { promisify } from "util";
import { randomUUID } from "crypto";
import { getUserEnv } from "../utils/userEnv";
import {
    writeLock,
    removeLock,
    scanOrphanLocks,
    isProcessAlive,
    readOwnLock,
    deleteLockFile,
} from "../utils/opencodeLockfile";
import { OpenCodeStartError } from "./OpenCodeService";

const execFileAsync = promisify(execFile);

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
 * 检查端口是否被占用
 */
function isPortInUse(port: number): Promise<boolean> {
    return new Promise((resolve) => {
        const server = net.createServer();
        server.once("error", () => resolve(true));
        server.once("listening", () => {
            server.once("close", () => resolve(false));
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
 * 杀掉进程组（整个 session）
 */
function killProcessGroup(pid: number, signal: NodeJS.Signals | number = "SIGTERM"): void {
    if (!pid || pid <= 1) return;
    try {
        process.kill(-pid, signal);
    } catch (err: unknown) {
        const code = (err as NodeJS.ErrnoException)?.code;
        if (code === "ESRCH") return;
        try { process.kill(pid, signal); } catch { /* ignore */ }
    }
}

// ============================================================
// Debug Logging
// ============================================================

const DEBUG = process.env.NODE_ENV === "development" || process.env.OPENCODE_DEBUG === "true";
const log = {
    info: DEBUG ? (...args: unknown[]) => console.log("[OpenCodeServerManager]", ...args) : () => {},
    warn: (...args: unknown[]) => console.warn("[OpenCodeServerManager]", ...args),
    error: (...args: unknown[]) => console.error("[OpenCodeServerManager]", ...args),
};

// ============================================================
// OpenCodeServerManager
// ============================================================

/**
 * Server 启动结果
 */
export interface ServerLaunchResult {
    /** opencode serve URL */
    url: string;
    /** 端口号 */
    port: number;
    /** 子进程对象 */
    process: ChildProcess;
}

/**
 * 检测 CLI 就绪结果
 */
export interface CliReadyResult {
    ok: boolean;
    version?: string;
    error?: string;
}

export class OpenCodeServerManager {
    private _serverProcess: ChildProcess | null = null;
    private _serverPort: number = 0;
    private _serverUrl: string | null = null;
    private _isManagedServer: boolean = false;
    private _lockInstanceId: string | null = null;

    // ============================================================
    // CLI 检测
    // ============================================================

    /**
     * L1：是否能找到 opencode 可执行文件
     */
    async detectOpenCodeOnPath(): Promise<boolean> {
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
     * L2：CLI 能否正常返回版本号
     */
    async probeOpenCodeVersion(): Promise<CliReadyResult> {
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
     * 分层检测 OpenCode CLI 状态
     */
    async checkOpenCodeReady(): Promise<{ version: string }> {
        const onPath = await this.detectOpenCodeOnPath();
        if (!onPath) {
            throw new OpenCodeStartError(
                "OpenCodeCliNotInstalled",
                "OpenCode CLI 未安装。\n\n请安装后重试：\n  npm i -g opencode-ai\n\n安装后请重新启动 VS Code 或重新加载窗口。",
            );
        }
        const probe = await this.probeOpenCodeVersion();
        if (!probe.ok) {
            throw new OpenCodeStartError(
                "OpenCodeCliBroken",
                `OpenCode CLI 已安装但无法运行 --version：\n${probe.error ?? "未知错误"}\n\n请尝试重装：npm i -g opencode-ai@latest`,
            );
        }
        return { version: probe.version ?? "" };
    }

    // ============================================================
    // Server 生命周期
    // ============================================================

    /**
     * 启动 OpenCode 服务器。
     *
     * @returns 服务器 URL
     */
    async startServer(): Promise<string> {
        // 如果服务器已启动并有 URL，直接返回
        if (this._serverProcess && this._serverUrl) {
            log.info("服务器已在运行:", this._serverUrl);
            return this._serverUrl;
        }

        // 有旧进程一律先杀掉再重建
        if (this._serverProcess) {
            log.info("发现旧进程，强制清理后重建...");
            if (this._serverProcess.pid) {
                killProcessGroup(this._serverProcess.pid, "SIGKILL");
            }
            this._serverProcess = null;
            this._isManagedServer = false;
            this._serverUrl = null;
            await new Promise((resolve) => setTimeout(resolve, 300));
        }

        // 首次启动时清理孤儿
        if (this._serverPort === 0) {
            await this._killAllOrphanServers();
        }

        // CLI 检测
        await this.checkOpenCodeReady();

        // 随机选端口
        if (this._serverPort === 0) {
            this._serverPort = pickRandomStartPort();
        }

        const maxPortAttempts = 10;
        let lastError: Error | null = null;

        for (let attempt = 0; attempt < maxPortAttempts; attempt++) {
            try {
                const basePort = this._serverPort + attempt;

                // 清理自己之前的 lock
                const cleanup = await this._cleanupExistingProcesses(basePort);
                if (cleanup.conflict) {
                    log.info(`端口 ${basePort} 被其他进程占用，跳过`);
                    continue;
                }

                const availablePort = await findAvailablePort(basePort);
                this._serverPort = availablePort;

                log.info(`正在启动 OpenCode 服务器，端口: ${availablePort} (尝试 ${attempt + 1}/${maxPortAttempts})`);

                const { command, args } = await this._getOpenCodeCommand();
                const processedArgs = args.map((arg) =>
                    arg === "PLACEHOLDER_PORT" ? availablePort.toString() : arg,
                );

                log.info(`启动命令: ${command} ${processedArgs.join(" ")}`);

                const userEnv = getUserEnv();
                const spawnOptions = {
                    stdio: ["ignore", "pipe", "pipe"] as ["ignore", "pipe", "pipe"],
                    env: { ...userEnv, OPENCODE_NO_UPDATE: "1" },
                    cwd: undefined,
                    detached: true,
                };

                this._serverProcess = spawn(command, processedArgs, spawnOptions);
                this._isManagedServer = true;

                if (!this._serverProcess.pid) {
                    throw new OpenCodeStartError(
                        "OpenCodeSpawnFailed",
                        "OpenCode 进程未能启动（spawn 无 pid）",
                    );
                }

                // 写 lockfile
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
                    log.warn("写 lockfile 失败:", lockErr);
                }

                // 进程退出清理 hook
                this._registerExitHooks();

                // 日志转发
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
                    log.info(`服务器进程退出，code: ${code}`);
                });

                await this._waitForServerReady(availablePort);

                this._serverUrl = `http://127.0.0.1:${availablePort}`;
                log.info("服务器启动成功:", this._serverUrl);

                return this._serverUrl;
            } catch (error) {
                lastError = error instanceof Error ? error : new Error(String(error));
                log.info(`端口 ${this._serverPort} 启动失败: ${lastError.message}`);

                if (this._serverProcess) {
                    if (this._serverProcess.pid) {
                        killProcessGroup(this._serverProcess.pid, "SIGTERM");
                    }
                    this._serverProcess = null;
                    this._isManagedServer = false;
                    this._serverUrl = null;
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
     * 停止服务器
     */
    async stopServer(): Promise<void> {
        if (this._serverProcess) {
            log.info("正在停止 OpenCode 服务器");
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
            log.info("服务器已停止");
        }
    }

    /**
     * 重启服务器
     */
    async restartServer(): Promise<string> {
        log.info("重启服务器以重新加载配置...");

        await this.stopServer();

        const url = await this.startServer();
        log.info("服务器重启完成:", url);
        return url;
    }

    // ============================================================
    // 状态访问
    // ============================================================

    /** 服务器是否正在运行 */
    get isRunning(): boolean {
        return this._serverProcess !== null && this._serverUrl !== null;
    }

    /** 当前 server URL */
    get serverUrl(): string | null {
        return this._serverUrl;
    }

    /** 当前 server 端口 */
    get serverPort(): number | null {
        return this._serverPort > 0 ? this._serverPort : null;
    }

    /** 进程对象 */
    get serverProcess(): ChildProcess | null {
        return this._serverProcess;
    }

    /** 是否为自动管理的服务器 */
    get isManagedServer(): boolean {
        return this._isManagedServer;
    }

    /**
     * 获取完整的 server 信息（用于传递给 WorkspaceManager）
     */
    getServerInfo(): ServerLaunchResult | null {
        if (!this._serverProcess || !this._serverPort) {
            return null;
        }
        return {
            url: this._serverUrl!,
            port: this._serverPort,
            process: this._serverProcess,
        };
    }

    // ============================================================
    // 内部方法
    // ============================================================

    /**
     * 获取 opencode CLI 命令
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
     * 清理自己之前的 lock 和进程
     */
    private async _cleanupExistingProcesses(port: number): Promise<{ conflict: boolean }> {
        try {
            const own = await readOwnLock(process.pid);
            if (own && own.port === port && isProcessAlive(own.serverPid)) {
                killProcessGroup(own.serverPid, "SIGKILL");
                log.info(`清理自己上一次留下的 server 进程组 (pid=${own.serverPid})`);
                await new Promise((resolve) => setTimeout(resolve, 300));
                await removeLock(process.pid);
                return { conflict: false };
            }
            const busy = await isPortInUse(port);
            return { conflict: busy };
        } catch (err) {
            log.warn("_cleanupExistingProcesses 出错:", err);
            return { conflict: false };
        }
    }

    /**
     * 清理孤儿 server
     */
    private async _killAllOrphanServers(): Promise<void> {
        try {
            const orphans = await scanOrphanLocks();
            if (orphans.length === 0) return;
            for (const orphan of orphans) {
                try {
                    if (isProcessAlive(orphan.serverPid)) {
                        killProcessGroup(orphan.serverPid, "SIGKILL");
                        log.info(
                            `已清理孤儿 server 进程组 (extensionPid=${orphan.extensionPid} serverPid=${orphan.serverPid} port=${orphan.port})`,
                        );
                    }
                } finally {
                    await deleteLockFile(orphan.lockPath);
                }
            }
        } catch (err) {
            log.warn("孤儿清理出错:", err);
        }
    }

    /**
     * 注册进程退出 hook
     */
    private _registerExitHooks(): void {
        if (!this._serverProcess || !this._serverProcess.pid) return;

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
            removeLock(process.pid).catch((err) => {
                log.warn("removeLock 失败:", err);
            });
            this._lockInstanceId = null;
        });
    }

    /**
     * 等待服务器就绪
     */
    private async _waitForServerReady(port: number, maxAttempts: number = 40): Promise<void> {
        const baseUrl = `http://127.0.0.1:${port}`;

        // Phase 1: 等待端口可达
        let portReady = false;
        for (let i = 0; i < maxAttempts; i++) {
            try {
                const response = await fetch(`${baseUrl}/session?limit=1`, {
                    method: "GET",
                    signal: AbortSignal.timeout(2000),
                });
                log.info(`健康检查响应: ${response.status} (尝试 ${i + 1}/${maxAttempts})`);
                portReady = true;
                break;
            } catch {
                if (i % 5 === 0) {
                    log.info(`等待服务器启动... (${i + 1}/${maxAttempts})`);
                }
            }
            await new Promise((resolve) => setTimeout(resolve, 500));
        }

        if (!portReady) {
            throw new Error(`服务器启动超时：${baseUrl}`);
        }

        // Phase 2: 等待 API 返回有效数据
        const readinessAttempts = 15;
        for (let i = 0; i < readinessAttempts; i++) {
            try {
                const response = await fetch(`${baseUrl}/session?limit=1`, {
                    method: "GET",
                    signal: AbortSignal.timeout(2000),
                });

                if (response.ok) {
                    const text = await response.text();
                    if (text && (text.startsWith("[") || text.startsWith("{"))) {
                        log.info(`服务器就绪确认成功 (尝试 ${i + 1}/${readinessAttempts})`);
                        return;
                    }
                }
                if (response.status === 404 || response.status === 401) {
                    log.info(`服务器就绪（状态码 ${response.status}）`);
                    return;
                }
            } catch {
                // 偶尔网络错误，继续
            }

            if (i % 3 === 0) {
                log.info(`等待配置加载完成... (${i + 1}/${readinessAttempts})`);
            }
            await new Promise((resolve) => setTimeout(resolve, 300));
        }

        log.warn("服务器就绪验证未完全通过，继续连接...");
    }
}
