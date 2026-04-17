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
    private _abortController: AbortController | null = null;
    private _currentSessionId: string | null = null;
    private _eventSource: EventSource | null = null;
    private _eventController: AbortController | null = null;
    private _cwd: string | null = null; // 当前工作目录
    private _originalCwd: string | null = null; // 进入 team 前保存原始 cwd（已废弃，保留兼容）
    private _activeTeamDir: string | null = null; // 当前活跃的 team 目录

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
    private _serverPort: number = 3100; // 默认端口
    private _isManagedServer: boolean = false; // 是否为自动启动的服务器
    private _serverUrl: string | null = null;

    // 消息角色跟踪：messageID -> role ("user" | "assistant")
    private _messageRoles: Map<string, "user" | "assistant"> = new Map();

    // 当前活动的助手消息 ID（用于关联 diff 事件）
    private _activeAssistantMessageId: string | null = null;

    // 标志：是否已停止生成（用于阻止后续事件处理）
    private _isGenerationStopped: boolean = false;

    // 标志：是否正在发送消息（用于区分第一次发送时的系统中止和用户中止）
    // 当消息正在发送但还没有收到任何响应事件时，如果发生 abort，应该静默处理
    private _isMessageSending: boolean = false;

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

    /**
     * 获取 SDK 客户端
     */
    get client(): OpencodeClient | null {
        return this._client;
    }

    /**
     * 检测 OpenCode CLI 是否已安装
     */
    private async _checkOpenCodeInstalled(): Promise<boolean> {
        const platform = process.platform;

        try {
            if (platform === "win32") {
                // Windows: 使用 where 命令
                const { execSync } = await import("child_process");
                execSync("where opencode", { stdio: "ignore" });
                return true;
            } else {
                // Unix-like: 使用 which 命令
                const { execSync } = await import("child_process");
                execSync("which opencode", { stdio: "ignore" });
                return true;
            }
        } catch {
            return false;
        }
    }

    /**
     * 获取 OpenCode CLI 的可执行命令
     */
    private async _getOpenCodeCommand(): Promise<{ command: string; args: string[] }> {
        const platform = process.platform;

        // 调试模式：启用 DEBUG 日志并输出到 stderr
        const debugArgs = process.env.OPENCODE_DEBUG === "true"
            ? ["--log-level", "DEBUG", "--print-logs"]
            : [];

        if (platform === "win32") {
            // Windows: 使用 cmd.exe 并通过 /c 调用 opencode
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
     * 清理残留的 OpenCode 进程（在同一端口上）
     */
    private async _cleanupExistingProcesses(port: number): Promise<void> {
        const platform = process.platform;

        try {
            if (platform === "win32") {
                // Windows: 查找占用该端口的进程并终止
                const { execSync } = await import("child_process");
                try {
                    // 查找占用端口的进程 PID
                    const result = execSync(
                        `netstat -ano | findstr ":${port}" | findstr "LISTENING"`,
                        { encoding: "utf-8" },
                    ) as string;

                    // 解析 PID
                    const lines = result.trim().split("\n");
                    for (const line of lines) {
                        const parts = line.trim().split(/\s+/);
                        const pid = parts[parts.length - 1];
                        if (pid && pid !== "0") {
                            // 检查是否是 opencode 进程
                            try {
                                const processName = execSync(`tasklist /FI "PID eq ${pid}" /NH`, {
                                    encoding: "utf-8",
                                }) as string;
                                if (processName.toLowerCase().includes("opencode")) {
                                    console.log(
                                        `[OpenCodeService] 发现残留 opencode 进程 (PID: ${pid})，正在终止...`,
                                    );
                                    execSync(`taskkill /F /PID ${pid}`, { stdio: "ignore" });
                                    await new Promise((resolve) => setTimeout(resolve, 500));
                                }
                            } catch {
                                // 进程可能已不存在，继续
                            }
                        }
                    }
                } catch {
                    // 没有找到进程或其他错误，忽略
                }
            } else {
                // Unix-like: 使用 lsof
                const { execSync } = await import("child_process");
                try {
                    execSync(`lsof -ti:${port} | xargs kill -9 2>/dev/null`, { stdio: "ignore" });
                } catch {
                    // 端口没有被占用，忽略
                }
            }
        } catch (error) {
            console.warn("[OpenCodeService] 清理进程时出错:", error);
        }
    }

    /**
     * 启动 OpenCode 服务器
     */
    async startServer(): Promise<string> {
        // 如果服务器已启动并有 URL，直接返回
        if (this._serverProcess && this._serverUrl) {
            console.log("[OpenCodeService] 服务器已在运行:", this._serverUrl);
            return this._serverUrl;
        }

        // 如果服务器进程存在但还没有 URL，等待 URL 设置完成
        if (this._serverProcess && !this._serverUrl) {
            console.log("[OpenCodeService] 服务器正在启动，等待 URL...");
            // 等待最多 10 秒让 URL 设置完成
            for (let i = 0; i < 20; i++) {
                await new Promise((resolve) => setTimeout(resolve, 500));
                if (this._serverUrl) {
                    console.log("[OpenCodeService] 服务器 URL 已设置:", this._serverUrl);
                    return this._serverUrl;
                }
            }
            // 超时，清理进程
            console.log("[OpenCodeService] 等待服务器 URL 超时，清理进程");
            this._serverProcess.kill();
            this._serverProcess = null;
            this._isManagedServer = false;
        }

        // 首先检查 OpenCode 是否已安装
        const isInstalled = await this._checkOpenCodeInstalled();
        if (!isInstalled) {
            throw new Error(
                "OpenCode CLI 未安装。\n\n" +
                    "请安装后重试：\n" +
                    "  npm i -g opencode-ai\n\n" +
                    "安装后请重新启动 VS Code 或重新加载窗口。",
            );
        }

        // 尝试多个端口，直到找到可用的
        const maxPortAttempts = 5;
        let lastError: Error | null = null;

        for (let attempt = 0; attempt < maxPortAttempts; attempt++) {
            try {
                // 计算尝试的端口
                const port = this._serverPort + attempt;

                // 启动前先清理可能残留的 opencode 进程
                await this._cleanupExistingProcesses(port);

                // 查找可用端口
                const availablePort = await findAvailablePort(port);
                this._serverPort = availablePort;

                console.log(
                    `[OpenCodeService] 正在启动 OpenCode 服务器，端口: ${availablePort} (尝试 ${attempt + 1}/${maxPortAttempts})`,
                );

                // 获取 OpenCode 命令和参数模板
                const { command, args } = await this._getOpenCodeCommand();

                // 替换端口号占位符
                const processedArgs = args.map((arg) =>
                    arg === "PLACEHOLDER_PORT" ? availablePort.toString() : arg,
                );

                console.log(`[OpenCodeService] 启动命令: ${command} ${processedArgs.join(" ")}`);

                // 启动 OpenCode 服务器进程
                // 设置 cwd 为工作目录，确保服务器能正确发现 .opencode/skills/ 等目录
                const userEnv = getUserEnv();
                const spawnOptions = {
                    stdio: ["ignore", "pipe", "pipe"] as ["ignore", "pipe", "pipe"],
                    env: {
                        ...userEnv,
                        OPENCODE_NO_UPDATE: "1",
                    },
                    cwd: this._cwd || undefined,
                };
                console.log(`[OpenCodeService] spawn 选项: cwd=${spawnOptions.cwd || "默认"}`);

                this._serverProcess = spawn(command, processedArgs, spawnOptions);

                this._isManagedServer = true;

                // 检查进程是否成功启动
                if (!this._serverProcess.pid) {
                    throw new Error("OpenCode 进程未能启动");
                }

                // 监听服务器输出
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

                // 监听进程退出 - 仅用于日志记录
                // 注意：在 Windows 上使用 cmd.exe /c 时，cmd.exe 可能立即退出
                // 但 opencode 子进程会继续运行，所以不能依赖进程退出检测
                this._serverProcess?.once("exit", (code) => {
                    console.log(`[OpenCodeService] 服务器进程退出，code: ${code}`);
                });

                // 等待服务器启动 - 只要健康检查成功就认为启动成功
                await this._waitForServerReady(availablePort);

                this._serverUrl = `http://127.0.0.1:${availablePort}`;
                console.log(`[OpenCodeService] 服务器启动成功: ${this._serverUrl}`);

                return this._serverUrl;
            } catch (error) {
                lastError = error instanceof Error ? error : new Error(String(error));
                console.log(
                    `[OpenCodeService] 端口 ${this._serverPort} 启动失败: ${lastError.message}`,
                );

                // 清理失败的进程
                if (this._serverProcess) {
                    this._serverProcess.kill();
                    this._serverProcess = null;
                    this._isManagedServer = false;
                    this._serverUrl = null;
                }

                // 如果是最后一次尝试，抛出错误
                if (attempt === maxPortAttempts - 1) {
                    throw new Error(
                        `无法启动 OpenCode 服务器（已尝试 ${maxPortAttempts} 次）\n\n` +
                            `最后错误: ${lastError.message}\n\n` +
                            `请确保:\n` +
                            `1. OpenCode CLI 已安装 (npm i -g opencode-ai)\n` +
                            `2. 端口 ${this._serverPort}-${this._serverPort + maxPortAttempts - 1} 没有被占用\n` +
                            `3. 防火墙没有阻止连接`,
                    );
                }

                // 继续尝试下一个端口
                console.log(`[OpenCodeService] 尝试下一个端口...`);
            }
        }

        // 不应该到达这里
        throw lastError || new Error("启动 OpenCode 服务器失败");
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
        if (this._serverProcess && this._isManagedServer) {
            console.log("[OpenCodeService] 正在停止 OpenCode 服务器");

            this._serverProcess.kill("SIGTERM");

            await new Promise<void>((resolve) => {
                const timeout = setTimeout(() => {
                    if (this._serverProcess) {
                        this._serverProcess.kill("SIGKILL");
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

        // 取消正在进行的请求
        if (this._abortController) {
            this._abortController.abort();
            this._abortController = null;
        }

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

        // 重置停止标志，允许新的生成
        this._isGenerationStopped = false;
        // 设置消息发送中标志（用于区分首次发送时的系统中止）
        this._isMessageSending = true;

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

            // 消息发送成功，重置首次发送标志
            this._isMessageSending = false;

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
                const isUserInitiated = this._isGenerationStopped;
                // 检查是否是首次发送时的系统中止（消息正在发送中，还没有收到任何响应）
                const isFirstMessageAbort = this._isMessageSending;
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
                    this._isMessageSending = false; // 重置标志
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

        // 设置停止标志，阻止后续事件处理
        this._isGenerationStopped = true;

        const sessionInfo = this._activeSessions.get(sessionId);
        console.log("[OpenCodeService] stopSession: sessionInfo 存在:", !!sessionInfo);

        console.log("[OpenCodeService] 正在停止会话:", sessionId);

        // 停止 SSE 监听
        this._stopSSEListener();

        // 如果有正在进行的请求，使用 AbortController 取消
        if (this._abortController) {
            console.log("[OpenCodeService] 正在中止请求...");
            this._abortController.abort();
            this._abortController = null;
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
    }

    /**
     * 删除会话
     */
    async deleteSession(sessionId: string): Promise<void> {
        if (!this._client) {
            return;
        }

        // 停止 SSE 监听
        this._stopSSEListener();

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

        // 停止 SSE 监听
        this._stopSSEListener();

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
            return {
                providers: data.providers ?? [],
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
            // 过滤：非隐藏 + (primary/all 模式 或 内置 agent)
            return data
                .filter((a) => !a.hidden && ((a.mode === "primary" || a.mode === "all") || a.builtIn))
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

        // 重置停止标志，允许新的生成
        this._isGenerationStopped = false;
        // 设置消息发送中标志（用于区分首次发送时的系统中止）
        this._isMessageSending = true;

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

                // 命令发送成功，重置首次发送标志
                this._isMessageSending = false;
            } else {
                // 非 skill 命令：使用 command API
                console.log(`[OpenCodeService] 执行命令: /${command}`, args, "directory:", directory);
                await this._client.session.command({
                    sessionID: sessionId,
                    command,
                    arguments: args,
                    directory,
                });

                // 命令发送成功（command API），重置首次发送标志
                this._isMessageSending = false;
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
                const isUserInitiated = this._isGenerationStopped;
                const isFirstMessageAbort = this._isMessageSending;
                console.log("[OpenCodeService] executeCommand 中止错误，用户主动:", isUserInitiated, "首次发送中止:", isFirstMessageAbort);

                if (isUserInitiated || isFirstMessageAbort) {
                    // 用户主动中止或首次发送时的系统中止，静默处理
                    console.log("[OpenCodeService] executeCommand 中止，静默处理");
                    this._isMessageSending = false;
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
        return Array.from(allSkills.values());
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
        // 其他事件在停止生成后忽略
        if (this._isGenerationStopped && eventType !== "session.idle") {
            console.log("[OpenCodeService] 已停止生成，忽略事件:", eventType || "unknown");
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
            console.log("[OpenCodeService] properties:", properties);
            console.log(
                "[OpenCodeService] _activeAssistantMessageId:",
                this._activeAssistantMessageId,
            );

            // 重置停止标志
            this._isGenerationStopped = false;

            // 清理所有运行中的工具超时计时器
            console.log("[OpenCodeService] 清理所有运行中的工具超时计时器，当前数量:", this._runningTools.size);
            for (const [key, toolInfo] of this._runningTools.entries()) {
                clearTimeout(toolInfo.timeoutId);
                console.log(`[OpenCodeService] 清理工具计时器: ${toolInfo.toolName} (${key})`);
            }
            this._runningTools.clear();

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

                    // 收到第一个消息事件，重置首次发送标志
                    // 这表示消息已成功发送并开始接收响应
                    if (this._isMessageSending) {
                        console.log("[OpenCodeService] 收到第一个消息事件，重置首次发送标志");
                        this._isMessageSending = false;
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

                    // 记录消息角色
                    if (messageId && role) {
                        this._messageRoles.set(messageId, role);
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
                        // 始终设置活动助手消息 ID（即使没有 parts）
                        // 这样后续的 session.diff 事件就能关联到正确的消息
                        this._activeAssistantMessageId = messageId;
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
                            // 消息完成，清除活动的消息 ID
                            if (this._activeAssistantMessageId === messageId) {
                                this._activeAssistantMessageId = null;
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

                    // 检查是否是用户消息的 part
                    const messageRole = messageId ? this._messageRoles.get(messageId) : undefined;
                    if (messageRole === "user") {
                        // 减少日志：用户消息的 part 只在 debug 模式下记录
                        // console.log("[OpenCodeService] 跳过用户消息的 part:", messageId);
                        return;
                    }

                    // 跟踪当前活动的助手消息 ID（用于关联 diff 事件）
                    // 注意：如果 messageRole 未知（undefined），也设置 ID，因为用户消息已被过滤
                    if (messageId && (messageRole === "assistant" || messageRole === undefined)) {
                        this._activeAssistantMessageId = messageId;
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
                        // 检查是否是用户主动中止（通过 stopSession 设置标志）
                        const isUserInitiated = this._isGenerationStopped;
                        console.log("[OpenCodeService] 中止错误，用户主动:", isUserInitiated, "标志状态:", this._isGenerationStopped);

                        if (isUserInitiated) {
                            // 用户主动中止，不显示错误弹窗
                            console.log("[OpenCodeService] 用户主动中止，不显示错误弹窗");
                            this.emit("sessionIdle", {
                                sessionId,
                                reason: "aborted",
                                message: "操作已中止",
                            });
                        } else {
                            // 系统自动中止（可能是后端错误、API 问题等），需要显示错误
                            console.log("[OpenCodeService] 系统自动中止，显示错误:", errorMessage);
                            this.emit("error", { message: errorMessage, type: "session.error", sessionId });
                            this.emit("sessionIdle", {
                                sessionId,
                                reason: "error",
                                message: errorMessage,
                            });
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
            // 1. 调用 VS Code 命令来克隆 skills 仓库
            const skillsRepoResult = await vscode.commands.executeCommand<{
                success: boolean;
                skillsDir?: string;
                error?: string;
            }>("cannbot.cloneSkillsRepo", workDir);

            if (!skillsRepoResult?.success) {
                throw new Error(skillsRepoResult?.error || "克隆 skills 仓库失败");
            }

            console.log("[OpenCodeService] Skills 仓库已克隆到:", skillsRepoResult.skillsDir);

            // 2. 获取 team 目录
            const teamDirResult = await vscode.commands.executeCommand<{
                success: boolean;
                teamDir?: string;
                error?: string;
            }>("cannbot.getTeamDir", workDir, teamName);

            if (!teamDirResult?.success || !teamDirResult.teamDir) {
                throw new Error(teamDirResult?.error || "获取 Team 目录失败");
            }

            const teamDir = teamDirResult.teamDir;
            console.log("[OpenCodeService] Team 目录:", teamDir);

            // 3. 执行 init.sh：bash {teamDir}/init.sh project opencode
            // init.sh 在 team 目录创建 .opencode/ (skills/agents 符号链接)
            console.log("[OpenCodeService] 执行 init.sh...");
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

            // 4. 在工作区的 .opencode/ 下创建符号链接指向 team 的 skills 和 agents
            // 不改 cwd，保持用户工作区为工作目录
            console.log("[OpenCodeService] 步骤4: 创建符号链接...");
            const workspaceOpenCodeDir = path.join(workDir, ".opencode");
            const teamOpenCodeDir = path.join(teamDir, ".opencode");

            // 确保 .opencode 目录存在
            await mkdirAsync(workspaceOpenCodeDir, { recursive: true });

            // 创建 skills 符号链接
            const workspaceSkillsPath = path.join(workspaceOpenCodeDir, "skills");
            const teamSkillsPath = path.join(teamOpenCodeDir, "skills");

            // 清理已有路径：符号链接直接删，目录则备份
            const skillsBackupPath = workspaceSkillsPath + ".pre-team-backup";
            await this._prepareSymlinkTarget(workspaceSkillsPath, skillsBackupPath);

            if (await existsAsync(teamSkillsPath)) {
                await symlinkAsync(teamSkillsPath, workspaceSkillsPath);
                console.log("[OpenCodeService] 已创建 skills 符号链接:", workspaceSkillsPath, "→", teamSkillsPath);
            }

            // 创建 agents：合并策略，不替换整个目录
            // 将 team 的 agent 文件逐个链接到用户的 agents 目录中，保留原有 agents
            const workspaceAgentsPath = path.join(workspaceOpenCodeDir, "agents");
            const teamAgentsPath = path.join(teamOpenCodeDir, "agents");
            const agentsBackupPath = workspaceAgentsPath + ".pre-team-backup";

            if (await existsAsync(teamAgentsPath)) {
                // 恢复步骤：检测并清理上次运行残留的符号链接
                // 如果 .opencode/agents 是符号链接（旧版本遗留），mkdirAsync 会跟随它
                // 导致写入 team 目录而非创建真实目录
                try {
                    const agentsStat = await lstatAsync(workspaceAgentsPath);
                    if (agentsStat.isSymbolicLink()) {
                        console.log("[OpenCodeService] 检测到 .opencode/agents 是残留的符号链接，正在清理...");
                        // 检查是否有备份可恢复
                        if (await existsAsync(agentsBackupPath)) {
                            await unlinkAsync(workspaceAgentsPath);
                            await renameAsync(agentsBackupPath, workspaceAgentsPath);
                            console.log("[OpenCodeService] 已从备份恢复原始 agents 目录");
                        } else {
                            await unlinkAsync(workspaceAgentsPath);
                            console.log("[OpenCodeService] 已移除残留 agents 符号链接（无备份）");
                        }
                    }
                } catch {
                    // workspaceAgentsPath 不存在，正常
                }

                // 清理上次残留的备份目录（旧版本的目录替换策略遗留）
                try {
                    const backupStat = await lstatAsync(agentsBackupPath);
                    if (backupStat.isDirectory()) {
                        await fs.promises.rm(agentsBackupPath, { recursive: true, force: true });
                        console.log("[OpenCodeService] 已清理残留的 agents 备份目录");
                    }
                } catch {
                    // 无备份，忽略
                }

                // 确保 .opencode/agents 是真实目录
                await mkdirAsync(workspaceAgentsPath, { recursive: true });

                // 逐个符号链接 team 的 agent 文件（已存在则跳过）
                const teamAgentFiles = await readdirAsync(teamAgentsPath);
                for (const agentFile of teamAgentFiles) {
                    const srcPath = path.join(teamAgentsPath, agentFile);
                    const dstPath = path.join(workspaceAgentsPath, agentFile);

                    const srcStat = await lstatAsync(srcPath);
                    if (!srcStat.isFile() && !srcStat.isDirectory() && !srcStat.isSymbolicLink()) {
                        continue;
                    }

                    // 已存在则跳过（保留用户原有 agent）
                    try {
                        await lstatAsync(dstPath);
                        console.log("[OpenCodeService] agent 已存在，跳过:", agentFile);
                        continue;
                    } catch {
                        // 目标不存在
                    }

                    const relativePath = path.relative(workspaceAgentsPath, srcPath);
                    await symlinkAsync(relativePath, dstPath);
                    console.log("[OpenCodeService] 已链接 agent:", agentFile, "→", srcPath);
                }
            }

            // 创建 AGENTS.md 符号链接（team 的系统提示词）
            const teamAgentsMdPath = path.join(teamDir, "AGENTS.md");
            const workspaceAgentsMdPath = path.join(workspaceOpenCodeDir, "AGENTS.md");

            const agentsMdBackupPath = workspaceAgentsMdPath + ".pre-team-backup";
            await this._prepareSymlinkTarget(workspaceAgentsMdPath, agentsMdBackupPath);

            if (await existsAsync(teamAgentsMdPath)) {
                await symlinkAsync(teamAgentsMdPath, workspaceAgentsMdPath);
                console.log("[OpenCodeService] 已创建 AGENTS.md 符号链接:", workspaceAgentsMdPath, "→", teamAgentsMdPath);
            }

            // 将 .cannbot-skills/ 添加到 .gitignore 和 .opencode/ignore，防止 AI 看到其他 team
            await this._addToIgnoreFile(path.join(workDir, ".gitignore"), ".cannbot-skills/");
            await this._addToIgnoreFile(path.join(workspaceOpenCodeDir, "ignore"), ".cannbot-skills/");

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

            // 6b. 验证服务器 API 真正就绪
            // restartServer 的健康检查只验证 HTTP 端口可达，不保证所有 API endpoint 已就绪
            // 前端收到 teamEntered 后会立即发 getConfig/getAgents/getVcsInfo 等请求
            // 如果服务器还没完全初始化，这些请求会 fetch failed
            console.log("[OpenCodeService] 步骤6b: 验证服务器 API 就绪...");
            let agentsData: any[] = [];
            for (let apiAttempt = 0; apiAttempt < 10; apiAttempt++) {
                try {
                    await this.getConfig();
                    // 同时验证 agents 端点，确保服务器已完成 agent 文件加载
                    agentsData = await this.getAgents();
                    console.log(`[OpenCodeService] 服务器 API 就绪确认成功 (尝试 ${apiAttempt + 1}/10), agents: ${agentsData.length}`);
                    break;
                } catch {
                    console.log(`[OpenCodeService] API 未就绪，等待... (${apiAttempt + 1}/10)`);
                    await new Promise(r => setTimeout(r, 500));
                }
            }

            // 7. 发射 teamModeReady 事件（带已确认的就绪数据）
            // 这确保前端收到的数据是有效的，而不是在 server 重启过程中请求到的空数据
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

            // 1. 移除 skills 符号链接
            const workspaceSkillsPath = path.join(workspaceOpenCodeDir, "skills");
            try {
                const stat = await lstatAsync(workspaceSkillsPath);
                if (stat.isSymbolicLink()) {
                    await unlinkAsync(workspaceSkillsPath);
                    console.log("[OpenCodeService] 已移除 skills 符号链接");
                }
            } catch {
                // 不存在，忽略
            }

            // 恢复备份
            const skillsBackupPath = workspaceSkillsPath + ".pre-team-backup";
            if (await existsAsync(skillsBackupPath)) {
                await renameAsync(skillsBackupPath, workspaceSkillsPath);
                console.log("[OpenCodeService] 已恢复原有 skills");
            }

            // 2. 移除 team 的 agent 符号链接（逐个删除，不删除整个目录）
            const workspaceAgentsPath = path.join(workspaceOpenCodeDir, "agents");
            const teamAgentsPath = path.join(this._activeTeamDir, ".opencode", "agents");
            try {
                const teamAgentFiles = await readdirAsync(teamAgentsPath);
                const agentEntries = await readdirAsync(workspaceAgentsPath);
                for (const entry of agentEntries) {
                    const entryPath = path.join(workspaceAgentsPath, entry);
                    const entryStat = await lstatAsync(entryPath);
                    if (entryStat.isSymbolicLink()) {
                        // 检查是否指向 team 的 agents 目录
                        const linkTarget = await fs.promises.readlink(entryPath);
                        const resolvedTarget = path.resolve(workspaceAgentsPath, linkTarget);
                        if (resolvedTarget.startsWith(teamAgentsPath) || teamAgentFiles.includes(entry)) {
                            await unlinkAsync(entryPath);
                            console.log("[OpenCodeService] 已移除 team agent 符号链接:", entry);
                        }
                    }
                }
            } catch {
                // 目录不存在或为空，忽略
            }

            // 清理残留备份（旧版本可能创建的）
            const agentsBackupPath = workspaceAgentsPath + ".pre-team-backup";
            try {
                await fs.promises.rm(agentsBackupPath, { recursive: true, force: true });
            } catch {
                // 忽略
            }

            // 3. 移除 AGENTS.md 符号链接
            const workspaceAgentsMdPath = path.join(workspaceOpenCodeDir, "AGENTS.md");
            try {
                const stat = await lstatAsync(workspaceAgentsMdPath);
                if (stat.isSymbolicLink()) {
                    await unlinkAsync(workspaceAgentsMdPath);
                    console.log("[OpenCodeService] 已移除 AGENTS.md 符号链接");
                }
            } catch {
                // 不存在，忽略
            }

            // 恢复备份
            const agentsMdBackupPath = workspaceAgentsMdPath + ".pre-team-backup";
            if (await existsAsync(agentsMdBackupPath)) {
                await renameAsync(agentsMdBackupPath, workspaceAgentsMdPath);
                console.log("[OpenCodeService] 已恢复原有 AGENTS.md");
            }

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

            console.log("[OpenCodeService] Team 模式退出成功");
        } catch (error) {
            console.error("[OpenCodeService] 退出 Team 模式失败:", error);
            throw error;
        }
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
}