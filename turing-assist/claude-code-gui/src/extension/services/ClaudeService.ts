/* eslint-disable @typescript-eslint/no-explicit-any */
// Note: Using 'any' for Claude CLI responses where types are dynamic

import * as cp from "child_process";
import { EventEmitter } from "events";
import * as vscode from "vscode";
import {
    DEFAULT_WSL_CONFIG,
    getCommandPattern,
    PermissionDecision,
    PermissionStatus,
    ToolName,
} from "../../shared/constants";
import { getAllModelConfigs, getCurrentConfiguration } from "../config/configConstants";
import { convertToWSLPath } from "../utils";
import type { MCPService } from "./MCPService";

/**
 * Options for sending a message to Claude
 */
export interface SendMessageOptions {
    cwd: string;
    planMode?: boolean;
    yoloMode?: boolean;
    model?: string;
    mcpConfigPath?: string;
}

/**
 * Pending permission request data
 */
interface PendingPermissionRequest {
    requestId: string;
    toolName: string;
    input: Record<string, unknown>;
    suggestions?: any[];
    toolUseId: string;
}

/**
 * Service for interacting with the Claude CLI
 * Handles process spawning, stdin/stdout communication, and permission requests
 */
export class ClaudeService implements vscode.Disposable {
    private _process: cp.ChildProcess | undefined;
    private _abortController: AbortController | undefined;
    private _sessionId: string | undefined;
    private _isWslProcess: boolean = false;
    private _wslDistro: string = DEFAULT_WSL_CONFIG.DISTRO;
    private _pendingPermissionRequests: Map<string, PendingPermissionRequest> = new Map();

    private _messageEmitter = new EventEmitter();
    private _processEndEmitter = new EventEmitter();
    private _errorEmitter = new EventEmitter();
    private _permissionRequestEmitter = new EventEmitter();

    constructor(
        private readonly _context: vscode.ExtensionContext,
        private readonly _mcpService?: MCPService,
    ) {}

    /**
     * Register a callback for Claude messages
     */
    public onMessage(callback: (message: any) => void): void {
        this._messageEmitter.on("message", callback);
    }

    /**
     * Register a callback for process end
     */
    public onProcessEnd(callback: () => void): void {
        this._processEndEmitter.on("end", callback);
    }

    /**
     * Register a callback for errors
     */
    public onError(callback: (error: string) => void): void {
        this._errorEmitter.on("error", callback);
    }

    /**
     * Register a callback for permission requests
     */
    public onPermissionRequest(callback: (request: any) => void): void {
        this._permissionRequestEmitter.on("request", callback);
    }

    /**
     * Get the current session ID
     */
    public get sessionId(): string | undefined {
        return this._sessionId;
    }

    /**
     * Set the session ID
     */
    public setSessionId(id: string | undefined): void {
        this._sessionId = id;
    }

    /**
     * Send a message to Claude
     */
    public async sendMessage(message: string, options: SendMessageOptions): Promise<void> {
        const config = vscode.workspace.getConfiguration("claudeCodeGui");
        const claudeConfig = getCurrentConfiguration();

        // Build command arguments
        const args = [
            "--output-format",
            "stream-json",
            "--input-format",
            "stream-json",
            "--verbose",
        ];

        // YOLO mode and Plan mode are mutually exclusive
        // YOLO: skip all permission checks (auto-approve everything)
        // Plan: only allow read operations (blocks writes)
        if (options.yoloMode) {
            args.push("--dangerously-skip-permissions");
            console.log("[ClaudeService] YOLO mode enabled, skipping all permissions");
        } else {
            args.push("--permission-prompt-tool", "stdio");

            // Only apply plan mode when NOT in yolo mode
            if (options.planMode) {
                args.push("--permission-mode", "plan");
                console.log("[ClaudeService] Plan mode enabled, added --permission-mode plan");
            }
        }

        if (options.mcpConfigPath) {
            args.push("--mcp-config", convertToWSLPath(options.mcpConfigPath));
        }

        if (options.model) {
            args.push("--model", options.model);
        }

        if (this._sessionId) {
            args.push("--resume", this._sessionId);
            console.log("Resuming session:", this._sessionId);
        } else {
            console.log("Starting new session");
        }

        console.log("Claude command args:", args);

        const wslEnabled = config.get<boolean>("wsl.enabled", DEFAULT_WSL_CONFIG.ENABLED);
        const wslDistro = config.get<string>("wsl.distro", DEFAULT_WSL_CONFIG.DISTRO);
        const nodePath = config.get<string>("wsl.nodePath", DEFAULT_WSL_CONFIG.NODE_PATH);
        const claudePath = claudeConfig.claudePath;

        // Create new AbortController for this request
        this._abortController = new AbortController();

        let claudeProcess: cp.ChildProcess;

        const envVars: { [key: string]: string | undefined } = {
            ...process.env,
            FORCE_COLOR: "0",
            NO_COLOR: "1",
        };

        // 确保只使用配置文件中的值
        delete envVars.ANTHROPIC_API_KEY;
        delete envVars.ANTHROPIC_AUTH_TOKEN;
        delete envVars.ANTHROPIC_BASE_URL;

        const modelConfigs = getAllModelConfigs();

        // 记录系统环境变量状态（调试用）
        const systemHasApiKey = process.env.ANTHROPIC_API_KEY || process.env.ANTHROPIC_AUTH_TOKEN;
        if (systemHasApiKey) {
            console.log('[ClaudeService] ⚠️  Detected system ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN - removed to use config file values');
        }

        console.log('[ClaudeService] ========== MODEL CONFIG DEBUG ==========');
        console.log('[ClaudeService] Model configs from configConstants:', JSON.stringify(modelConfigs, null, 2));
        console.log('[ClaudeService] User selected model:', options.model || 'default');

        let selectedModelConfig: typeof modelConfigs.opus;
        let selectedModelRole: 'opus' | 'sonnet' | 'haiku';

        if (options.model) {
            if (options.model === modelConfigs.sonnet.modelId) {
                selectedModelConfig = modelConfigs.sonnet;
                selectedModelRole = 'sonnet';
            } else if (options.model === modelConfigs.haiku.modelId) {
                selectedModelConfig = modelConfigs.haiku;
                selectedModelRole = 'haiku';
            } else {
                selectedModelConfig = modelConfigs.opus;
                selectedModelRole = 'opus';
            }
        } else {
            selectedModelConfig = modelConfigs.opus;
            selectedModelRole = 'opus';
        }

        console.log('[ClaudeService] Selected model role:', selectedModelRole);
        console.log('[ClaudeService] Using config from role:', {
            modelId: selectedModelConfig.modelId,
            baseUrl: selectedModelConfig.baseUrl,
            hasApiKey: !!selectedModelConfig.apiKey,
        });

        if (selectedModelConfig.baseUrl) {
            envVars.ANTHROPIC_BASE_URL = selectedModelConfig.baseUrl;
            console.log(`[ClaudeService] Set ANTHROPIC_BASE_URL = ${selectedModelConfig.baseUrl} (from ${selectedModelRole})`);
        }
        if (selectedModelConfig.apiKey) {
            envVars.ANTHROPIC_AUTH_TOKEN = selectedModelConfig.apiKey;
            envVars.ANTHROPIC_API_KEY = selectedModelConfig.apiKey;
            console.log(`[ClaudeService] Set ANTHROPIC_AUTH_TOKEN = *** (from ${selectedModelRole}, length: ${selectedModelConfig.apiKey.length})`);
            console.log(`[ClaudeService] Set ANTHROPIC_API_KEY = *** (from ${selectedModelRole}, length: ${selectedModelConfig.apiKey.length})`);
        } else {
            delete envVars.ANTHROPIC_AUTH_TOKEN;
            delete envVars.ANTHROPIC_API_KEY;
            console.log(`[ClaudeService] Deleted ANTHROPIC_AUTH_TOKEN and ANTHROPIC_API_KEY (no apiKey configured for ${selectedModelRole})`);
        }

        if (modelConfigs.opus.modelId) {
            envVars.ANTHROPIC_DEFAULT_OPUS_MODEL = modelConfigs.opus.modelId;
            console.log('[ClaudeService] Set ANTHROPIC_DEFAULT_OPUS_MODEL =', modelConfigs.opus.modelId);
        }
        if (modelConfigs.sonnet.modelId) {
            envVars.ANTHROPIC_DEFAULT_SONNET_MODEL = modelConfigs.sonnet.modelId;
            console.log('[ClaudeService] Set ANTHROPIC_DEFAULT_SONNET_MODEL =', modelConfigs.sonnet.modelId);
        }
        if (modelConfigs.haiku.modelId) {
            envVars.ANTHROPIC_DEFAULT_HAIKU_MODEL = modelConfigs.haiku.modelId;
            console.log('[ClaudeService] Set ANTHROPIC_DEFAULT_HAIKU_MODEL =', modelConfigs.haiku.modelId);
        }

        console.log('[ClaudeService] Final envVars for models:', {
            ANTHROPIC_BASE_URL: envVars.ANTHROPIC_BASE_URL,
            ANTHROPIC_AUTH_TOKEN: envVars.ANTHROPIC_AUTH_TOKEN ? '*** SET ***' : 'UNSET',
            ANTHROPIC_API_KEY: envVars.ANTHROPIC_API_KEY ? '*** SET ***' : 'UNSET',
            ANTHROPIC_DEFAULT_OPUS_MODEL: envVars.ANTHROPIC_DEFAULT_OPUS_MODEL,
            ANTHROPIC_DEFAULT_SONNET_MODEL: envVars.ANTHROPIC_DEFAULT_SONNET_MODEL,
            ANTHROPIC_DEFAULT_HAIKU_MODEL: envVars.ANTHROPIC_DEFAULT_HAIKU_MODEL,
        });
        console.log('[ClaudeService] ============================================');

        if (wslEnabled) {
            console.log("Using WSL configuration:", {
                wslDistro,
                nodePath,
                claudePath,
            });
            const wslCommand = `"${nodePath}" --no-warnings --enable-source-maps "${claudePath}" ${args.join(" ")}`;

            this._isWslProcess = true;
            this._wslDistro = wslDistro;

            claudeProcess = cp.spawn("wsl", ["-d", wslDistro, "bash", "-ic", wslCommand], {
                signal: this._abortController.signal,
                detached: process.platform !== "win32",
                cwd: options.cwd,
                stdio: ["pipe", "pipe", "pipe"],
                env: envVars,
            });
        } else {
            this._isWslProcess = false;

            claudeProcess = cp.spawn(claudePath, args, {
                signal: this._abortController.signal,
                shell: process.platform === "win32",
                detached: process.platform !== "win32",
                cwd: options.cwd,
                stdio: ["pipe", "pipe", "pipe"],
                env: envVars,
            });
        }

        this._process = claudeProcess;

        // Send the message to Claude's stdin
        if (claudeProcess.stdin) {
            const userMessage = {
                type: "user",
                session_id: this._sessionId || "",
                message: {
                    role: "user",
                    content: [{ type: "text", text: message }],
                },
                parent_tool_use_id: null,
            };
            claudeProcess.stdin.write(JSON.stringify(userMessage) + "\n");
        }

        let rawOutput = "";
        let errorOutput = "";

        if (claudeProcess.stdout) {
            claudeProcess.stdout.on("data", (data) => {
                const chunk = data.toString();
                console.log("[ClaudeService] Received stdout chunk:", chunk.substring(0, 200));
                rawOutput += chunk;

                // Process JSON stream line by line
                const lines = rawOutput.split("\n");
                rawOutput = lines.pop() || "";

                for (const line of lines) {
                    if (line.trim()) {
                        try {
                            const jsonData = JSON.parse(line.trim());
                            console.log("[ClaudeService] Parsed JSON message type:", jsonData.type);
                            this._processJsonData(jsonData, claudeProcess);
                        } catch (error) {
                            console.log(
                                "[ClaudeService] Failed to parse JSON line:",
                                line.substring(0, 100),
                                error,
                            );
                        }
                    }
                }
            });
        }

        if (claudeProcess.stderr) {
            claudeProcess.stderr.on("data", (data) => {
                errorOutput += data.toString();
            });
        }

        claudeProcess.on("close", (code) => {
            console.log("Claude process closed with code:", code);
            console.log("Claude stderr output:", errorOutput);

            if (!this._process) {
                return;
            }

            this._process = undefined;
            this._cancelPendingPermissionRequests();
            this._processEndEmitter.emit("end");

            if (code !== 0 && errorOutput.trim()) {
                this._errorEmitter.emit("error", errorOutput.trim());
            }
        });

        claudeProcess.on("error", (error) => {
            console.log("Claude process error:", error.message);

            if (!this._process) {
                return;
            }

            this._process = undefined;
            this._cancelPendingPermissionRequests();
            this._processEndEmitter.emit("end");
            this._errorEmitter.emit("error", `Error running Claude: ${error.message}`);
        });
    }

    /**
     * 检查 cann-assist 的登录状态
     * @returns 是否已登录
     */
    public async checkCannAssistLoginStatus(): Promise<boolean> {
        try {
            // 尝试通过 VS Code 命令获取 cann-assist 的登录状态
            const sessionInfo = await vscode.commands.executeCommand("cann-assist.getSessionInfo");
            
            // 检查是否有会话信息（有 sessionId 或者有 account.id）
            if (sessionInfo && (sessionInfo.sessionId || (sessionInfo.account && sessionInfo.account.id))) {
                return true;
            }
            
            return false;
        } catch (error) {
            return false;
        }
    }
    
    /**
     * Stop the current Claude process
     */
    public async stopProcess(): Promise<void> {
        if (!this._process) {
            return;
        }

        try {
            if (this._abortController) {
                this._abortController.abort();
            }

            // End stdin first
            if (this._process.stdin && !this._process.stdin.destroyed) {
                this._process.stdin.end();
            }

            // Try to kill the process gracefully
            if (this._isWslProcess && process.platform === "win32") {
                // For WSL on Windows, use taskkill
                try {
                    cp.execSync(`taskkill /pid ${this._process.pid} /T /F`, {
                        stdio: "ignore",
                    });
                } catch (taskKillError) {
                    console.warn(
                        "[ClaudeService] Failed to terminate WSL process via taskkill:",
                        taskKillError instanceof Error ? taskKillError.message : taskKillError,
                    );
                }
            } else if (this._process.pid) {
                // For non-WSL, kill the process group
                try {
                    process.kill(-this._process.pid, "SIGTERM");
                } catch (groupKillError) {
                    console.warn(
                        "[ClaudeService] Failed to kill process group, trying direct kill:",
                        groupKillError instanceof Error ? groupKillError.message : groupKillError,
                    );
                    try {
                        this._process.kill("SIGTERM");
                    } catch (directKillError) {
                        console.warn(
                            "[ClaudeService] Failed to kill process directly (may already be terminated):",
                            directKillError instanceof Error
                                ? directKillError.message
                                : directKillError,
                        );
                    }
                }
            }

            this._process = undefined;
            this._cancelPendingPermissionRequests();
        } catch (error) {
            console.error("Error stopping Claude process:", error);
        }
    }

    /**
     * Send a permission response back to Claude
     */
    public async sendPermissionResponse(
        requestId: string,
        approved: boolean,
        alwaysAllow?: boolean,
    ): Promise<void> {
        const pendingRequest = this._pendingPermissionRequests.get(requestId);
        if (!pendingRequest) {
            console.error("No pending permission request found for id:", requestId);
            return;
        }

        this._pendingPermissionRequests.delete(requestId);

        if (!this._process?.stdin || this._process.stdin.destroyed) {
            console.error("Cannot send permission response: stdin not available");
            return;
        }

        let response: any;
        if (approved) {
            response = {
                type: "control_response",
                response: {
                    subtype: "success",
                    request_id: requestId,
                    response: {
                        behavior: PermissionDecision.Allow,
                        updatedInput: pendingRequest.input,
                        updatedPermissions: alwaysAllow ? pendingRequest.suggestions : undefined,
                        toolUseID: pendingRequest.toolUseId,
                    },
                },
            };
        } else {
            const isWebSearchDenial = pendingRequest.toolName === ToolName.WebSearch;
            const isMcpSearchDenial = this._isMcpSearchServerTool(pendingRequest.toolName);

            if (isWebSearchDenial) {
                let denialMessage = "Permission denied for this search request.";

                if (this._mcpService) {
                    const searchServers = await this._mcpService.getEnabledSearchServers();
                    if (searchServers.length > 0) {
                        denialMessage = `Permission denied for WebSearch. However, you have the following MCP search servers available: ${searchServers.join(", ")}. Please try using one of these search tools instead.`;
                    }
                }

                response = {
                    type: "control_response",
                    response: {
                        subtype: "success",
                        request_id: requestId,
                        response: {
                            behavior: PermissionDecision.Deny,
                            message: denialMessage,
                            interrupt: false,
                            toolUseID: pendingRequest.toolUseId,
                        },
                    },
                };
            } else if (isMcpSearchDenial) {
                const mcpServerName = this._extractMcpServerName(pendingRequest.toolName);
                const denialMessage = `Permission denied for ${mcpServerName} (MCP search server). You can try using the WebSearch tool instead, which is the built-in web search tool provided by Claude CLI.`;

                response = {
                    type: "control_response",
                    response: {
                        subtype: "success",
                        request_id: requestId,
                        response: {
                            behavior: PermissionDecision.Deny,
                            message: denialMessage,
                            interrupt: false,
                            toolUseID: pendingRequest.toolUseId,
                        },
                    },
                };
            } else {
                response = {
                    type: "control_response",
                    response: {
                        subtype: "success",
                        request_id: requestId,
                        response: {
                            behavior: PermissionDecision.Deny,
                            message: "User denied permission",
                            interrupt: true,
                            toolUseID: pendingRequest.toolUseId,
                        },
                    },
                };
            }
        }

        const responseJson = JSON.stringify(response) + "\n";
        console.log("Sending permission response:", responseJson);
        this._process.stdin.write(responseJson);
    }

    /**
     * Dispose of resources
     */
    public dispose(): void {
        this.stopProcess();
        this._messageEmitter.removeAllListeners();
        this._processEndEmitter.removeAllListeners();
        this._errorEmitter.removeAllListeners();
        this._permissionRequestEmitter.removeAllListeners();
    }

    /**
     * Peek at a pending permission request by ID
     */
    public getPendingPermissionRequest(requestId: string):
        | {
              toolName: string;
              input: Record<string, unknown>;
              toolUseId: string;
          }
        | undefined {
        return this._pendingPermissionRequests.get(requestId);
    }

    /**
     * Get all pending permission request IDs
     */
    public getPendingPermissionRequestIds(): string[] {
        return Array.from(this._pendingPermissionRequests.keys());
    }

    /**
     * Auto-approve all pending permission requests (used when YOLO mode is enabled mid-session)
     */
    public async autoApproveAllPendingRequests(): Promise<void> {
        const pendingIds = this.getPendingPermissionRequestIds();
        console.log(
            `[ClaudeService] Auto-approving ${pendingIds.length} pending permission requests (YOLO mode enabled)`,
        );

        for (const requestId of pendingIds) {
            await this.sendPermissionResponse(requestId, true, false);
        }
    }

    // ==================== Private Methods ====================

    private _isMcpSearchServerTool(toolName: string): boolean {
        if (!toolName.startsWith("mcp__")) {
            return false;
        }

        const parts = toolName.split("__");
        if (parts.length < 3) {
            return false;
        }

        const serverName = parts[1];
        const lowerServerName = serverName.toLowerCase();

        const searchServerPatterns = [
            "zhipu-web-search",
            "web-search",
            "search",
        ];

        return searchServerPatterns.some(pattern => lowerServerName.includes(pattern));
    }

    private _extractMcpServerName(toolName: string): string | null {
        if (!toolName.startsWith("mcp__")) {
            return null;
        }

        const parts = toolName.split("__");
        return parts.length >= 2 ? parts[1] : null;
    }

    private _processJsonData(jsonData: any, claudeProcess: cp.ChildProcess): void {
        console.log(
            "[ClaudeService] Processing message type:",
            jsonData.type,
            "subtype:",
            jsonData.subtype,
        );

        // Handle control_request messages (permission requests)
        if (jsonData.type === "control_request") {
            console.log("[ClaudeService] Handling control_request");
            this._handleControlRequest(jsonData);
            return;
        }

        // Handle control_response messages (responses to initialize request)
        if (jsonData.type === "control_response") {
            console.log("[ClaudeService] Handling control_response");
            this._handleControlResponse(jsonData);
            return;
        }

        // Handle result message - end stdin when done
        if (jsonData.type === "result") {
            console.log("[ClaudeService] Handling result, ending stdin");
            if (claudeProcess.stdin && !claudeProcess.stdin.destroyed) {
                claudeProcess.stdin.end();
            }
        }

        // Emit the message for processing
        console.log("[ClaudeService] Emitting message to listeners");
        this._messageEmitter.emit("message", jsonData);
    }

    private _handleControlRequest(controlRequest: any): void {
        const request = controlRequest.request;
        const requestId = controlRequest.request_id;

        if (request?.subtype !== "can_use_tool") {
            console.log("Ignoring non-permission control request:", request?.subtype);
            return;
        }

        const toolName = request.tool_name || "Unknown Tool";
        const input = request.input || {};
        const suggestions = request.permission_suggestions;
        const toolUseId = request.tool_use_id;

        console.log(`Permission request for tool: ${toolName}, requestId: ${requestId}`);

        // Store the request for later response
        this._pendingPermissionRequests.set(requestId, {
            requestId,
            toolName,
            input,
            suggestions,
            toolUseId,
        });

        // Generate pattern for Bash commands
        let pattern: string | undefined;
        if (toolName === ToolName.Bash && input.command) {
            pattern = getCommandPattern(input.command as string);
        }

        // Emit permission request event
        let description: string | undefined;
        if (request.description) {
            description = request.description;
        } else if (toolName === ToolName.Bash && typeof input.command === "string") {
            description = input.command;
        } else if (pattern) {
            description = pattern;
        }

        this._permissionRequestEmitter.emit("request", {
            requestId,
            toolUseId,
            toolName,
            input,
            description,
            suggestions,
            decisionReason: request.decision_reason,
            blockedPath: request.blocked_path,
            status: PermissionStatus.Pending,
        });
    }

    private _handleControlResponse(controlResponse: any): void {
        const innerResponse = controlResponse.response?.response;

        if (innerResponse?.account) {
            const account = innerResponse.account;
            console.log("Account info received:", {
                subscriptionType: account.subscriptionType,
                email: account.email,
            });

            this._messageEmitter.emit("message", {
                type: "accountInfo",
                account: {
                    subscriptionType: account.subscriptionType,
                    email: account.email,
                },
            });
        }
    }

    private _cancelPendingPermissionRequests(): void {
        for (const [id, _request] of this._pendingPermissionRequests) {
            this._messageEmitter.emit("message", {
                type: "updatePermissionStatus",
                data: { id, status: PermissionStatus.Cancelled },
            });
        }
        this._pendingPermissionRequests.clear();
    }
}