/**
 * OpenCode 服务适配器
 * 使用 OpenCode SDK 与服务器通信，包括自动启动服务器
 */

import * as vscode from "vscode";
import { spawn, ChildProcess } from "child_process";
import { EventEmitter } from "events";
import { createOpencodeClient } from "@opencode-ai/sdk/v2/client";
import type { OpencodeClient, Session, Event } from "@opencode-ai/sdk/v2/client";
import * as net from "net";
import {
    OpenCodeSessionInfo,
    OpenCodeSessionStatus,
    OpenCodeMessage,
    OpenCodeConnectionStatus,
} from "../../shared/types/session";
import {
    getOpenCodeSystemPrompt,
    DEFAULT_OPENCODE_PROMPT_MODE,
    type OpenCodePromptMode,
} from "../../shared/constants/opencode-prompts";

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

    // 服务器进程管理
    private _serverProcess: ChildProcess | null = null;
    private _serverPort: number = 3100; // 默认端口
    private _isManagedServer: boolean = false; // 是否为自动启动的服务器
    private _serverUrl: string | null = null;

    // 消息角色跟踪：messageID -> role ("user" | "assistant")
    private _messageRoles: Map<string, "user" | "assistant"> = new Map();

    // 当前活动的助手消息 ID（用于关联 diff 事件）
    private _activeAssistantMessageId: string | null = null;

    /**
     * 构造函数
     */
    constructor() {
        super();
        this._setupErrorHandlers();
    }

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

        if (platform === "win32") {
            // Windows: 使用 cmd.exe 并通过 /c 调用 opencode
            return {
                command: "cmd.exe",
                args: ["/c", "opencode", "serve", "--port", "PLACEHOLDER_PORT"],
            };
        }

        return {
            command: "opencode",
            args: ["serve", "--port", "PLACEHOLDER_PORT"],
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
                this._serverProcess = spawn(command, processedArgs, {
                    stdio: ["ignore", "pipe", "pipe"],
                    env: {
                        ...process.env,
                        OPENCODE_NO_UPDATE: "1",
                    },
                });

                this._isManagedServer = true;

                // 检查进程是否成功启动
                if (!this._serverProcess.pid) {
                    throw new Error("OpenCode 进程未能启动");
                }

                // 监听服务器输出
                this._serverProcess.stdout?.on("data", (data) => {
                    const output = data.toString().trim();
                    if (output) {
                        console.log(`[OpenCode Server] ${output}`);
                    }
                });

                this._serverProcess.stderr?.on("data", (data) => {
                    const output = data.toString().trim();
                    if (output) {
                        console.error(`[OpenCode Server Error] ${output}`);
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

        for (let i = 0; i < maxAttempts; i++) {
            try {
                // 尝试连接到服务器的 API 端点
                // OpenCode 使用 /session 而不是 /api/session
                const response = await fetch(`${baseUrl}/session?limit=1`, {
                    method: "GET",
                    signal: AbortSignal.timeout(2000),
                });

                // 只要能收到任何 HTTP 响应，就说明服务器已经启动了
                // 包括 404、401 等
                console.log(
                    `[OpenCodeService] 健康检查响应: ${response.status} (尝试 ${i + 1}/${maxAttempts})`,
                );
                return;
            } catch (error) {
                // 继续等待
                if (i % 5 === 0) {
                    console.log(`[OpenCodeService] 等待服务器启动... (${i + 1}/${maxAttempts})`);
                }
            }

            await new Promise((resolve) => setTimeout(resolve, 500));
        }

        throw new Error(`服务器启动超时：${baseUrl}`);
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
     * 创建新会话
     */
    async createSession(directory: string): Promise<string> {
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

        try {
            // 使用 SDK 创建会话，传递 directory 参数
            const result = await this._client.session.create({
                directory: directory,
                title: this._extractProjectName(directory),
            });

            console.log("[OpenCodeService] SDK 返回:", result);

            const session = result.data as any;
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
     * @param promptMode 可选的提示词模式（build/plan）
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

        const sessionInfo = this._activeSessions.get(sessionId);
        if (!sessionInfo) {
            throw new Error(`会话不存在: ${sessionId}`);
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
                directory: this._cwd || sessionInfo.directory,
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

            // 获取系统提示词
            const effectivePromptMode = promptMode || DEFAULT_OPENCODE_PROMPT_MODE;
            const systemPrompt = getOpenCodeSystemPrompt(effectivePromptMode);

            // 添加系统提示词到请求中
            promptParams.system = systemPrompt;

            // ========== 输出完整拼接后的 Prompt 日志 ==========
            console.log("=".repeat(80));
            console.log("[OpenCodeService] 系统提示词模式:", effectivePromptMode);
            console.log("[OpenCodeService] 系统提示词长度:", systemPrompt.length, "字符");
            console.log("-".repeat(40));
            console.log("[OpenCodeService] 系统提示词内容:");
            console.log(systemPrompt);
            console.log("-".repeat(40));
            console.log(
                "[OpenCodeService] 用户消息内容:",
                content?.substring(0, 500) + (content && content.length > 500 ? "..." : ""),
            );
            console.log("[OpenCodeService] 用户消息长度:", content?.length || 0, "字符");
            if (parts.length > 1) {
                console.log("[OpenCodeService] 附加 parts 数量:", parts.length - 1);
            }
            console.log("=".repeat(80));

            // 使用 SDK 发送消息
            await this._client.session.promptAsync(promptParams);

            // 更新会话状态
            sessionInfo.status = OpenCodeSessionStatus.RUNNING;
            sessionInfo.updatedAt = Date.now();
            this.emit("sessionStatusChanged", sessionInfo);
        } catch (error) {
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 停止会话
     */
    async stopSession(sessionId: string): Promise<void> {
        if (!this._client) {
            return;
        }

        const sessionInfo = this._activeSessions.get(sessionId);
        if (!sessionInfo) {
            return;
        }

        try {
            await this._client.session.abort({ sessionID: sessionId });

            sessionInfo.status = OpenCodeSessionStatus.IDLE;
            sessionInfo.updatedAt = Date.now();
            this.emit("sessionStatusChanged", sessionInfo);
        } catch (error) {
            this.emit("error", error);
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

        try {
            await this._client.session.delete({ sessionID: sessionId });

            this._activeSessions.delete(sessionId);
            if (this._currentSessionId === sessionId) {
                this._currentSessionId = null;
            }

            this.emit("sessionDeleted", sessionId);
        } catch (error) {
            this.emit("error", error);
        }
    }

    /**
     * 获取会话信息
     */
    getSessionInfo(sessionId: string): OpenCodeSessionInfo | undefined {
        return this._activeSessions.get(sessionId);
    }

    /**
     * 响应权限请求
     */
    async respondToPermission(
        sessionId: string,
        permissionId: string,
        decision: "approve" | "reject",
    ): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            // 使用 SDK 响应权限
            // 注意：SDK 的 API 可能需要调整，这里暂时使用 fetch
            const response = await fetch(`${this._serverUrl}/api/permissions/${permissionId}`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({ decision }),
            });

            if (!response.ok) {
                throw new Error(`响应权限失败: ${response.statusText}`);
            }
        } catch (error) {
            this.emit("error", error);
            throw error;
        }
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
     */
    async getProviders(): Promise<{
        providers: Array<{
            id: string;
            name: string;
            models: Record<string, { name: string; capabilities?: { reasoning?: boolean } }>;
        }>;
        defaults: Record<string, string>;
    }> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.config.providers();
            const data = result.data as any;
            return {
                providers: data.providers ?? [],
                defaults: data.default ?? {},
            };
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
            const result = await this._client.config.get();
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
            this.emit("error", error);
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
            const result = await this._client.vcs.get();
            const data = result.data as any;
            return { branch: data.branch ?? "" };
        } catch (error) {
            this.emit("error", error);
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
            mode?: string;
            hidden?: boolean;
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
            // 过滤出主要的、非隐藏的 agent
            return data
                .filter((a) => (a.mode === "primary" || a.mode === "all") && !a.hidden)
                .map((a) => ({
                    name: a.name,
                    title: a.title,
                    mode: a.mode,
                    hidden: a.hidden,
                    color: a.color,
                    model: a.model,
                    variant: a.variant,
                }));
        } catch (error) {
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
     * 执行命令
     */
    async executeCommand(sessionId: string, command: string, args: string = ""): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log(`[OpenCodeService] 执行命令: /${command}`, args);
            await this._client.session.command({
                sessionID: sessionId,
                command,
                arguments: args,
            });
        } catch (error) {
            console.error("[OpenCodeService] 执行命令失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 获取可用的技能列表
     */
    async getSkills(): Promise<
        Array<{
            name: string;
            description: string;
            location?: string;
        }>
    > {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            const result = await this._client.app.skills();
            const data = (result.data ?? []) as any[];
            return data.map((skill: any) => ({
                name: skill.name,
                description: skill.description || "",
                location: skill.location,
            }));
        } catch (error) {
            console.error("[OpenCodeService] 获取技能列表失败:", error);
            this.emit("error", error);
            throw error;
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
     */
    async summarizeSession(sessionId: string): Promise<void> {
        if (!this._client) {
            throw new Error("未连接到 OpenCode 服务器");
        }

        try {
            console.log(`[OpenCodeService] 压缩会话: ${sessionId}`);
            await this._client.session.summarize({ sessionID: sessionId });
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

        try {
            console.log(`[OpenCodeService] 撤销会话: ${sessionId} 到消息 ${messageId}`);
            await this._client.session.revert({ sessionID: sessionId, messageID: messageId });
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

        try {
            console.log(`[OpenCodeService] 重做会话: ${sessionId}`);
            await this._client.session.unrevert({ sessionID: sessionId });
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

            console.log(`[OpenCodeService] Fork 成功，新会话 ID: ${session.id}`);
            return session;
        } catch (error) {
            console.error("[OpenCodeService] Fork 会话失败:", error);
            this.emit("error", error);
            throw error;
        }
    }

    /**
     * 开始 SSE 监听
     */
    private _startSSEListener(): void {
        this._stopSSEListener();

        if (!this._client) {
            return;
        }

        // 不等待，在后台运行
        (async () => {
            try {
                // 使用 SDK 的全局事件监听
                this._eventController = new AbortController();

                const client = this._client;
                if (!client) {
                    console.warn("[OpenCodeService] 客户端不可用");
                    return;
                }

                const result = await client.global.event();
                if (!result || !result.stream) {
                    console.warn("[OpenCodeService] 无法创建全局事件监听");
                    return;
                }

                // result.stream 才是 async iterable
                const eventStream = result.stream as AsyncIterable<any>;

                console.log("[OpenCodeService] 开始监听 SSE 事件流");

                // 监听事件
                for await (const event of eventStream) {
                    if (this._eventController.signal.aborted) {
                        break;
                    }

                    this._handleSSEEvent(event);
                }
            } catch (error) {
                if ((error as any).name === "AbortError") {
                    console.log("[OpenCodeService] SSE 监听已停止");
                } else {
                    console.error("[OpenCodeService] SSE 监听错误:", error);
                }
            }
        })();
    }

    /**
     * 停止 SSE 监听
     */
    private _stopSSEListener(): void {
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
                "[OpenCodeService] _activeAssistantMessageId:",
                this._activeAssistantMessageId,
            );
            if (sessionId) {
                // 更新会话状态为 IDLE
                const sessionInfo = this._activeSessions.get(sessionId);
                if (sessionInfo) {
                    sessionInfo.status = OpenCodeSessionStatus.IDLE;
                    sessionInfo.updatedAt = Date.now();
                    this.emit("sessionStatusChanged", sessionInfo);
                }
                // 发出 sessionIdle 事件，通知前端所有工作已完成
                console.log("[OpenCodeService] 发出 sessionIdle 事件");
                this.emit("sessionIdle", { sessionId });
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
                    if (
                        role === "assistant" &&
                        messageInfo.parts &&
                        Array.isArray(messageInfo.parts)
                    ) {
                        console.log("[OpenCodeService] 助手消息包含 parts:", {
                            messageId,
                            partsCount: messageInfo.parts.length,
                            partsTypes: messageInfo.parts.map((p: any) => p.type),
                        });

                        // 设置活动助手消息 ID
                        this._activeAssistantMessageId = messageId;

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
                        console.log("[OpenCodeService] 跳过用户消息的 part:", messageId);
                        return;
                    }

                    // 跟踪当前活动的助手消息 ID（用于关联 diff 事件）
                    // 注意：如果 messageRole 未知（undefined），也设置 ID，因为用户消息已被过滤
                    if (messageId && (messageRole === "assistant" || messageRole === undefined)) {
                        this._activeAssistantMessageId = messageId;
                        console.log(
                            "[OpenCodeService] 设置活动助手消息 ID:",
                            messageId,
                            "messageRole:",
                            messageRole,
                        );
                    }

                    // 只发送助手消息的 part
                    console.log("[OpenCodeService] message.part.updated:", {
                        sessionId,
                        partId: part.id,
                        partType: part.type,
                        messageID: part.messageID,
                        hasContent: !!(part as any).text || !!(part as any).content,
                        contentPreview: (
                            (part as any).text ||
                            (part as any).content ||
                            ""
                        )?.substring(0, 50),
                    });
                    this.emit("messageDelta", { sessionId, data: part });
                }
                break;

            case "message.part.delta":
                // OpenCode 消息部分增量更新
                // properties 包含: messageID, partID, field, delta, sessionID
                if (sessionId && properties) {
                    console.log("[OpenCodeService] message.part.delta:", {
                        sessionId,
                        messageID: properties.messageID,
                        partID: properties.partID,
                        field: properties.field,
                        deltaLength: properties.delta?.length,
                        deltaPreview: properties.delta?.substring(0, 30),
                    });
                    this.emit("messageDelta", { sessionId, data: properties });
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
                if (sessionId && properties) {
                    console.log("[OpenCodeService] session.created 事件:", {
                        sessionId,
                        properties,
                    });
                    // 会话已经创建，更新本地状态
                    const sessionInfo = this._activeSessions.get(sessionId);
                    if (sessionInfo) {
                        this.emit("sessionCreated", sessionInfo);
                    }
                }
                break;

            case "session.diff":
                // 代码差异事件 - 添加到当前活动的助手消息
                if (sessionId && properties) {
                    // 如果有活动的助手消息，关联 diff 到它
                    if (this._activeAssistantMessageId) {
                        this.emit("messageDelta", {
                            sessionId,
                            data: {
                                type: "diff",
                                messageID: this._activeAssistantMessageId,
                                ...properties,
                            },
                        });
                        console.log(
                            "[OpenCodeService] session.diff 关联到消息:",
                            this._activeAssistantMessageId,
                        );
                    } else {
                        // 没有活动的消息，发出 diff 但没有 messageID
                        // ChatView 会将这类 diff 添加到最新的 streaming 消息
                        this.emit("messageDelta", {
                            sessionId,
                            data: { type: "diff", ...properties },
                        });
                        console.log("[OpenCodeService] session.diff 无关联消息，发送原始 diff");
                    }
                }
                break;

            case "permission.asked":
                if (sessionId && properties) {
                    this.emit("permissionRequested", { sessionId, data: properties });
                }
                break;

            case "question.asked":
                if (sessionId && properties) {
                    this.emit("questionAsked", { sessionId, data: properties });
                }
                break;

            case "error":
                this.emit("error", properties);
                break;

            default:
                console.log(`[OpenCodeService] 未处理的事件类型: ${eventType}`);
        }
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

    /**
     * 清理资源（扩展卸载时调用）
     */
    async dispose(): Promise<void> {
        await this.shutdown();
        this.removeAllListeners();
    }
}
