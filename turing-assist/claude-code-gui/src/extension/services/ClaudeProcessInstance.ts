/**
 * Claude Process Pool Manager
 *
 * Manages a pool of Claude CLI processes to avoid repeated process creation overhead.
 * Implements load balancing, fault tolerance, and idle timeout cleanup.
 *
 * @module extension/services/ClaudeProcessPool
 */

import * as cp from "child_process";
import * as vscode from "vscode";
import { EventEmitter } from "events";
import {
    PermissionStatus,
    PermissionDecision,
    DEFAULT_WSL_CONFIG,
    getCommandPattern,
    ToolName,
    isToolBlockedInPlanMode,
} from "../../shared/constants";
import { convertToWSLPath } from "../utils";
import { AdaptiveCacheManager } from "./AdaptiveCacheManager";

/**
 * Options for Claude process instance
 */
interface ClaudeProcessOptions {
    cwd?: string;
    model?: string;
    mcpConfigPath?: string;
    wslEnabled?: boolean;
    wslDistro?: string;
    nodePath?: string;
    claudePath?: string;
    yoloMode?: boolean;
    planMode?: boolean;
    sessionId?: string;
    isResuming?: boolean;
}

/**
 * Represents a single Claude CLI process instance
 */
export class ClaudeProcessInstance {
    private _process: cp.ChildProcess | undefined;
    private _isActive: boolean = true;
    private _lastUsed: number = Date.now();
    private _sessionCount: number = 0;
    private _activeSessions: Set<string> = new Set<string>();
    private _messageEmitter: EventEmitter = new EventEmitter();
    private _processEndEmitter: EventEmitter = new EventEmitter();
    private _errorEmitter: EventEmitter = new EventEmitter();
    private _permissionRequestEmitter: EventEmitter = new EventEmitter();
    private _pendingPermissionRequests: Map<string, any> = new Map();

    // SessionID management
    private _sessionIds: Set<string> = new Set<string>();
    private _primarySessionId: string | undefined;

    // Reference to cache manager for context caching
    private _cacheManager?: AdaptiveCacheManager;

    // Health monitoring

    constructor(
        private readonly _options: ClaudeProcessOptions,
        private readonly _config: vscode.WorkspaceConfiguration,
        cacheManager?: AdaptiveCacheManager,
    ) {
        this._cacheManager = cacheManager;
        this._createProcess();
    }

    /**
     * Create and initialize the Claude CLI process
     */
    private _createProcess(): void {
        console.log("[ProcessInstance] ========== CREATING NEW PROCESS INSTANCE ==========");
        console.log("[ProcessInstance] Options:", JSON.stringify(this._options, null, 2));
        console.log("[ProcessInstance] Session ID:", this._options.sessionId);
        console.log("[ProcessInstance] Is Resuming:", this._options.isResuming);

        const args = [
            "--output-format",
            "stream-json",
            "--input-format",
            "stream-json",
            "--verbose",
        ];

        // Add session management parameters
        if (this._options.sessionId) {
            if (this._options.isResuming) {
                // Resume existing session
                args.push("--resume", this._options.sessionId);
                console.log("[ProcessInstance] Resuming session:", this._options.sessionId);
            } else {
                // Create new session with specific ID
                args.push("--session-id", this._options.sessionId);
                console.log(
                    "[ProcessInstance] Creating new session with ID:",
                    this._options.sessionId,
                );
            }
        }

        // YOLO mode and Plan mode are mutually exclusive
        // YOLO: skip all permission checks (auto-approve everything)
        // Plan: only allow read operations (blocks writes)
        if (this._options.yoloMode) {
            args.push("--dangerously-skip-permissions");
            console.log("[ProcessInstance] YOLO mode enabled, skipping all permissions");
        } else {
            args.push("--permission-prompt-tool", "stdio");

            // Apply plan mode when NOT in yolo mode
            if (this._options.planMode) {
                args.push("--permission-mode", "plan");
                console.log("[ProcessInstance] Plan mode enabled");
            }
        }

        // Default model: claude-haiku-4-5-20251001
        args.push("--model", "claude-haiku-4-5-20251001");

        // Add MCP config path if provided
        if (this._options.mcpConfigPath) {
            args.push("--mcp-config", this._options.mcpConfigPath);
            console.log("[ProcessInstance] MCP config path:", this._options.mcpConfigPath);
        }

        // Note: System prompt is now prepended to user messages in ClaudeService
        // instead of using --append-system-prompt to ensure it's always applied

        console.log("[ProcessInstance] Command args:", args.join(" "));
        console.log("[ProcessInstance] YOLO mode status for CLI:", {
            yoloMode: this._options.yoloMode,
            isYOLOEnabled: this._options.yoloMode === true,
            hasDangerouslySkipPermissions: args.includes("--dangerously-skip-permissions"),
            hasPermissionPromptTool: args.includes("--permission-prompt-tool"),
        });

        let claudeProcess: cp.ChildProcess;

        if (this._options.wslEnabled) {
            console.log("[ProcessInstance] Using WSL mode");
            const wslCommand = `"${this._options.nodePath}" --no-warnings --enable-source-maps "${this._options.claudePath}" ${args.join(" ")}`;
            claudeProcess = cp.spawn(
                "wsl",
                ["-d", this._options.wslDistro!, "bash", "-ic", wslCommand],
                {
                    detached: process.platform !== "win32",
                    cwd: this._options.cwd,
                    stdio: ["pipe", "pipe", "pipe"],
                    env: {
                        ...process.env,
                        FORCE_COLOR: "0",
                        NO_COLOR: "1",
                    },
                },
            );
        } else {
            console.log("[ProcessInstance] Using native mode");
            claudeProcess = cp.spawn("claude", args, {
                shell: process.platform === "win32",
                detached: process.platform !== "win32",
                cwd: this._options.cwd,
                stdio: ["pipe", "pipe", "pipe"],
                env: {
                    ...process.env,
                    FORCE_COLOR: "0",
                    NO_COLOR: "1",
                },
            });
        }

        this._process = claudeProcess;
        console.log("[ProcessInstance] ✅ Process created with PID:", this._process.pid);
        this._setupEventHandlers();

        console.log("[ProcessInstance] ✅ Event handlers set up");
        console.log("[ProcessInstance] =================================================");
    }

    /**
     * Setup health monitoring for the process
     */

    /**
     * Setup event handlers for the process
     */
    private _setupEventHandlers(): void {
        let rawOutput = "";
        let errorOutput = "";

        if (this._process?.stdout) {
            this._process.stdout.on("data", (data) => {
                const chunk = data.toString();
                console.log("[ProcessInstance] Received stdout data:", chunk);
                rawOutput += chunk;

                // Record activity for health monitoring

                // Process JSON stream line by line
                const lines = rawOutput.split("\n");
                rawOutput = lines.pop() || "";

                for (const line of lines) {
                    if (line.trim()) {
                        try {
                            const jsonData = JSON.parse(line.trim());
                            console.log(
                                "[ProcessInstance] Parsed JSON data:",
                                JSON.stringify(jsonData, null, 2),
                            );
                            this._processJsonData(jsonData);
                        } catch (error) {
                            console.log("[ProcessInstance] Failed to parse JSON line:", error);
                            console.log("[ProcessInstance] Raw line:", line);
                        }
                    }
                }
            });
        }

        if (this._process?.stderr) {
            this._process.stderr.on("data", (data) => {
                const errorChunk = data.toString();
                console.log("[ProcessInstance] Received stderr data:", errorChunk);
                errorOutput += errorChunk;
            });
        }

        this._process?.on("close", (code) => {
            console.log("[DEBUG] === PROCESS CLOSE EVENT START ===");
            console.log("[DEBUG] [ProcessInstance] Claude process closed with code:", code);
            console.log("[DEBUG] [ProcessInstance] Process reference at close:", this._process);
            console.log("[DEBUG] [ProcessInstance] Is active before close:", this._isActive);
            console.log("[DEBUG] [ProcessInstance] Current session count:", this._sessionCount);
            console.log(
                "[DEBUG] [ProcessInstance] Active sessions count:",
                this._activeSessions.size,
            );
            console.log("[DEBUG] [ProcessInstance] Error output length:", errorOutput.length);

            if (errorOutput.trim()) {
                console.log("[DEBUG] [ProcessInstance] Process error output:", errorOutput.trim());
                this._errorEmitter.emit("error", errorOutput.trim());
            }
            this._processEndEmitter.emit("end");
            this._isActive = false;
            console.log("[DEBUG] [ProcessInstance] Set isActive to false");
            console.log("[DEBUG] === PROCESS CLOSE EVENT END ===");
        });

        this._process?.on("error", (error) => {
            console.log("[ProcessInstance] Claude process error:", error.message);

            this._errorEmitter.emit("error", `Error running Claude: ${error.message}`);
            this._processEndEmitter.emit("end");
            this._isActive = false;
        });
    }

    /**
     * Send a message to this Claude process instance
     */
    public async sendMessage(sessionId: string, message: string): Promise<void> {
        console.log("[DEBUG] === PROCESS INSTANCE SEND MESSAGE START ===");
        console.log("[DEBUG] [ProcessInstance] ========== SENDING MESSAGE ==========");
        console.log("[DEBUG] [ProcessInstance] Session ID:", sessionId);
        console.log("[DEBUG] [ProcessInstance] Message length:", message.length);
        console.log("[DEBUG] [ProcessInstance] Instance ID:", this.getId());
        console.log("[DEBUG] [ProcessInstance] Process reference:", this._process);
        console.log("[DEBUG] [ProcessInstance] Stdin available:", !!this._process?.stdin);
        console.log("[DEBUG] [ProcessInstance] Stdin destroyed:", this._process?.stdin?.destroyed);
        console.log("[DEBUG] [ProcessInstance] Is active:", this._isActive);

        if (!this._process?.stdin || this._process.stdin.destroyed) {
            console.error("[DEBUG] [ProcessInstance] ❌ Error: Process stdin not available");
            console.error("[DEBUG] [ProcessInstance] Process:", this._process);
            console.error("[DEBUG] [ProcessInstance] Stdin:", this._process?.stdin);
            throw new Error("Claude process stdin not available");
        }

        this._lastUsed = Date.now();
        this._sessionCount++;
        this._activeSessions.add(sessionId);
        this._sessionIds.add(sessionId);

        // Set primary session ID if not already set
        if (!this._primarySessionId) {
            this._primarySessionId = sessionId;
            console.log("[DEBUG] [ProcessInstance] Set primary session ID:", sessionId);
        }

        console.log("[DEBUG] [ProcessInstance] Session count updated:", this._sessionCount);
        console.log("[DEBUG] [ProcessInstance] Active sessions:", this._activeSessions.size);
        console.log("[DEBUG] [ProcessInstance] Total sessions handled:", this._sessionIds.size);

        // Before sending the message, check if there's cached context to prepend
        if (this._cacheManager) {
            // Try to get cached context for this session
            const cachedContext = await this._cacheManager.get<any>(`${sessionId}-context`);
            if (cachedContext) {
                // If we have cached context, we could potentially optimize the message
                // For now, we'll just log that we have cached data
                console.log(
                    `[DEBUG] [ProcessInstance] Found cached context for session ${sessionId}`,
                );
            } else {
                console.log(
                    `[DEBUG] [ProcessInstance] No cached context found for session ${sessionId}`,
                );
            }
        }

        const userMessage = {
            type: "user",
            session_id: sessionId,
            message: {
                role: "user",
                content: [{ type: "text", text: message }],
            },
            parent_tool_use_id: null,
        };

        this._process.stdin.write(JSON.stringify(userMessage) + "\n");
        console.log("[DEBUG] [ProcessInstance] ✅ Message sent to process");
        console.log("[DEBUG] [ProcessInstance] ======================================");
        console.log("[DEBUG] === PROCESS INSTANCE SEND MESSAGE END ===");
    }

    /**
     * Process incoming JSON data from Claude
     */
    private _processJsonData(jsonData: any): void {
        console.log("[ProcessInstance] Processing JSON data of type:", jsonData.type);

        // Handle control_request messages (permission requests)
        if (jsonData.type === "control_request") {
            console.log("[ProcessInstance] Handling control request:", jsonData.request?.subtype);
            this._handleControlRequest(jsonData);
            return;
        }

        // Handle control_response messages
        if (jsonData.type === "control_response") {
            console.log("[ProcessInstance] Handling control_response");
            this._handleControlResponse(jsonData);
            return;
        }

        // Handle result message - DO NOT end stdin to allow process reuse
        if (jsonData.type === "result") {
            console.log("[ProcessInstance] Handling result message - process can be reused");
        }

        // Handle text response messages
        if (jsonData.type === "text") {
            console.log(
                "[ProcessInstance] Handling text response:",
                jsonData.text?.substring(0, 100) + (jsonData.text?.length > 100 ? "..." : ""),
            );
        }

        // Handle tool_use messages
        if (jsonData.type === "tool_use") {
            console.log(
                "[ProcessInstance] Handling tool_use message:",
                jsonData.tool_use?.tool_name,
            );
        }

        // Handle tool_result messages
        if (jsonData.type === "tool_result") {
            console.log(
                "[ProcessInstance] Handling tool_result message:",
                jsonData.tool_result?.tool_use_id,
            );
        }

        // Emit the message for processing
        console.log("[ProcessInstance] Emitting message event for processing");
        this._messageEmitter.emit("message", jsonData);
    }

    /**
     * Handle permission request
     */
    private _handleControlRequest(controlRequest: any): void {
        const request = controlRequest.request;
        const requestId = controlRequest.request_id;

        if (request?.subtype !== "can_use_tool") {
            return;
        }

        const toolName = request.tool_name || "Unknown Tool";
        const input = request.input || {};
        const suggestions = request.permission_suggestions;
        const toolUseId = request.tool_use_id;

        if (toolName === "TodoWrite") {
            console.log("[TodoWrite Debug] input.todos type:", typeof input.todos);
            console.log("[TodoWrite Debug] input.todos value:", input.todos);
            if (typeof input.todos === "string") {
                console.log("[TodoWrite Debug] todos is STRING, parsing...");
                try {
                    input.todos = JSON.parse(input.todos);
                    console.log("[TodoWrite Debug] ✅ Parsed successfully:", input.todos);
                } catch (e) {
                    console.log("[TodoWrite Debug] ❌ Parse failed:", e instanceof Error ? e.message : e);
                }
            } else {
                console.log("[TodoWrite Debug] todos is already array/object");
            }
        }

        console.log("[ProcessInstance] Permission request received:", {
            toolName,
            hasCommand: !!input.command,
            command: input.command ? (input.command as string).substring(0, 100) : undefined,
        });

        this._pendingPermissionRequests.set(requestId, {
            requestId,
            toolName,
            input,
            suggestions,
            toolUseId,
        });

        let pattern: string | undefined;
        if (toolName === ToolName.Bash && input.command) {
            pattern = getCommandPattern(input.command as string);
        }

        // 🚫 BLOCK find command - force use Glob tool instead
        if (toolName === ToolName.Bash && input.command) {
            const command = (input.command as string).trim();
            const lowerCommand = command.toLowerCase();

            // Comprehensive find command detection
            const isFindCommand =
                // Direct find at start (with optional spaces)
                /^\s*find\b/i.test(command) ||
                // find.exe variations
                /\bfind\.exe\b/i.test(command) ||
                // Common find flags that indicate find command usage
                /\bfind\s+-[a-z]/i.test(command) ||
                // Unix path style: /usr/bin/find, /bin/find
                /\/bin\/find\b/.test(command) ||
                // Windows path style
                /\\find\.exe\b/i.test(command) ||
                // Quoted find: "find, 'find
                /["']find\s/.test(command);

            console.log(
                "[ProcessInstance] Bash command check:",
                command.substring(0, 50),
                "isFind:",
                isFindCommand,
            );

            if (isFindCommand) {
                console.log("[ProcessInstance] 🚫 BLOCKED: Find command detected:", input.command);
                console.log(
                    "[ProcessInstance] Auto-rejecting and sending correction to use Glob tool",
                );

                // Send deny response to Claude
                // Note: interrupt: false allows Claude to continue and retry with Glob tool
                const denyResponse = {
                    type: "control_response",
                    response: {
                        subtype: "success",
                        request_id: requestId,
                        response: {
                            behavior: PermissionDecision.Deny,
                            message:
                                "The 'find' command is NOT allowed. You MUST use the Glob tool for file searching instead.",
                            interrupt: false,
                            toolUseID: toolUseId,
                        },
                    },
                };

                if (this._process?.stdin && !this._process.stdin.destroyed) {
                    this._process.stdin.write(JSON.stringify(denyResponse) + "\n");
                    console.log("[ProcessInstance] Sent deny response for find command");

                    // Also send a user message with correction
                    setTimeout(() => {
                        const correctionMessage = {
                            type: "user",
                            session_id: this._primarySessionId || "default",
                            message: {
                                role: "user",
                                content: [
                                    {
                                        type: "text",
                                        text: "⚠️ SYSTEM CORRECTION: The 'find' command is STRICTLY PROHIBITED. You MUST use the Glob tool instead.\n\nCORRECT usage:\n- Glob pattern: \"**/*.ts\"\n- Glob pattern: \"**/*.{js,ts}\"\n\nYour previous attempt using 'find' was automatically rejected. Please retry using Glob.",
                                    },
                                ],
                            },
                            parent_tool_use_id: toolUseId,
                        };

                        if (this._process?.stdin && !this._process.stdin.destroyed) {
                            this._process.stdin.write(JSON.stringify(correctionMessage) + "\n");
                            console.log(
                                "[ProcessInstance] Sent correction message to use Glob tool",
                            );
                        }
                    }, 100);
                }

                return; // Do not emit permission request - already handled
            }
        }

        // 🚫 Plan Mode: Block write operations in Plan mode
        if (this._options.planMode && isToolBlockedInPlanMode(toolName)) {
            console.log(
                `[ProcessInstance] 🚫 PLAN MODE BLOCKED: ${toolName} is not allowed in Plan mode`,
            );
            console.log("[ProcessInstance] Auto-rejecting and sending explanation to Claude");

            const planModeDenyResponse = {
                type: "control_response",
                response: {
                    subtype: "success",
                    request_id: requestId,
                    response: {
                        behavior: PermissionDecision.Deny,
                        message: `Plan Mode is enabled. The '${toolName}' tool is not allowed in Plan mode. Only read operations are permitted. If you need to execute this action, please ask the user to disable Plan mode first.`,
                        interrupt: false,
                        toolUseID: toolUseId,
                    },
                },
            };

            if (this._process?.stdin && !this._process.stdin.destroyed) {
                this._process.stdin.write(JSON.stringify(planModeDenyResponse) + "\n");
                console.log("[ProcessInstance] Sent deny response for Plan mode blocked tool");
            }

            return; // Do not emit permission request - already handled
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

    /**
     * Handle control response
     */
    private _handleControlResponse(controlResponse: any): void {
        const innerResponse = controlResponse.response?.response;
        if (innerResponse?.account) {
            this._messageEmitter.emit("message", {
                type: "accountInfo",
                account: {
                    subscriptionType: innerResponse.account.subscriptionType,
                    email: innerResponse.account.email,
                },
            });
        }
    }

    /**
     * Send a permission response back to Claude
     */
    public sendPermissionResponse(
        requestId: string,
        approved: boolean,
        alwaysAllow?: boolean,
        selectedOptions?: string[],
    ): void {
        console.log("[DEBUG] === SEND PERMISSION RESPONSE START ===");
        console.log(
            "[DEBUG] [ProcessInstance] Sending permission response for request:",
            requestId,
        );
        console.log("[DEBUG] [ProcessInstance] Approved:", approved);
        console.log("[DEBUG] [ProcessInstance] Always allow:", alwaysAllow);

        const pendingRequest = this._pendingPermissionRequests.get(requestId);
        if (!pendingRequest) {
            console.error(
                "[DEBUG] [ProcessInstance] No pending permission request found for id:",
                requestId,
            );
            console.log("[DEBUG] === SEND PERMISSION RESPONSE END ===");
            return;
        }

        this._pendingPermissionRequests.delete(requestId);

        console.log(
            "[DEBUG] [ProcessInstance] Stdin available before sending:",
            !!this._process?.stdin,
        );
        console.log(
            "[DEBUG] [ProcessInstance] Stdin destroyed before sending:",
            this._process?.stdin?.destroyed,
        );

        if (!this._process?.stdin || this._process.stdin.destroyed) {
            console.error(
                "[DEBUG] [ProcessInstance] Cannot send permission response: stdin not available",
            );
            console.log("[DEBUG] === SEND PERMISSION RESPONSE END ===");
            return;
        }

        let response: any;
        if (approved) {
            // For AskUserQuestion tool, include answers in updatedInput
            let finalInput = pendingRequest.input;
            if (selectedOptions && selectedOptions.length > 0) {
                // Build answers object - Claude expects answers in a specific format
                // For single question: answers can be array or the single value
                // For multiple questions: answers is an object with question index as key
                const input = pendingRequest.input as {
                    questions?: Array<{ multiSelect?: boolean }>;
                };
                const questions = input.questions || [];

                const answers: Record<number, string | string[]> = {};
                if (questions.length === 1) {
                    // Single question - use simple format
                    const question = questions[0];
                    if (question.multiSelect) {
                        answers[0] = selectedOptions;
                    } else {
                        answers[0] = selectedOptions[0];
                    }
                } else {
                    // Multiple questions - map by index
                    selectedOptions.forEach((option, idx) => {
                        answers[idx] = option;
                    });
                }

                finalInput = {
                    ...((pendingRequest.input as object) || {}),
                    answers,
                };
            }

            const responseData: any = {
                behavior: PermissionDecision.Allow,
                updatedInput: finalInput,
                updatedPermissions: alwaysAllow ? pendingRequest.suggestions : undefined,
                toolUseID: pendingRequest.toolUseId,
            };

            response = {
                type: "control_response",
                response: {
                    subtype: "success",
                    request_id: requestId,
                    response: responseData,
                },
            };
        } else {
            // Check if this is a WebSearch denial
            const isWebSearchDenial = pendingRequest.toolName === ToolName.WebSearch;
            // Check if this is an MCP tool denial (any MCP tool)
            const isMcpToolDenial = pendingRequest.toolName.startsWith("mcp__");

            let denialMessage = "User denied permission";
            let shouldInterrupt = true;

            if (isWebSearchDenial) {
                // For WebSearch denial, suggest MCP tools as an alternative
                // This allows Claude to try alternative tools (e.g., MCP servers)
                denialMessage = "Permission denied for WebSearch. You can try using MCP tools instead (tools with names starting with 'mcp__').";
                shouldInterrupt = false;
                console.log("[ProcessInstance] WebSearch denied, allowing Claude to try MCP tools");
            } else if (isMcpToolDenial) {
                // For any MCP tool denial, suggest other alternatives
                const mcpServerName = this._extractMcpServerName(pendingRequest.toolName);
                denialMessage = `Permission denied for MCP tool (${mcpServerName}). You can try using other MCP tools or built-in tools as an alternative.`;
                shouldInterrupt = false;
                console.log("[ProcessInstance] MCP tool denied:", pendingRequest.toolName);
            }

            response = {
                type: "control_response",
                response: {
                    subtype: "success",
                    request_id: requestId,
                    response: {
                        behavior: PermissionDecision.Deny,
                        message: denialMessage,
                        interrupt: shouldInterrupt,
                        toolUseID: pendingRequest.toolUseId,
                    },
                },
            };
        }

        const responseJson = JSON.stringify(response) + "\n";
        console.log("[DEBUG] [ProcessInstance] Writing permission response to stdin...");
        this._process.stdin.write(responseJson);
        console.log("[DEBUG] [ProcessInstance] Permission response written successfully");
        console.log("[DEBUG] === SEND PERMISSION RESPONSE END ===");
    }

    /**
     * Getters for event emitters
     */
    public onMessage(callback: (message: any) => void): void {
        this._messageEmitter.on("message", callback);
    }

    public onProcessEnd(callback: () => void): void {
        this._processEndEmitter.on("end", callback);
    }

    public onError(callback: (error: string) => void): void {
        this._errorEmitter.on("error", callback);
    }

    public onPermissionRequest(callback: (request: any) => void): void {
        this._permissionRequestEmitter.on("request", callback);
    }

    /**
     * Listen for retry events
     */
    public onRetryScheduled(callback: (retryInfo: any) => void): void {}

    public onRetryExecuted(callback: (retryInfo: any) => void): void {}

    public onRetriesExhausted(callback: (info: any) => void): void {}

    public onProcessRecovered(callback: (info: any) => void): void {
        this._messageEmitter.on("processRecovered", callback);
    }

    /**
     * Remove all event listeners
     */
    public removeAllListeners(): void {
        this._messageEmitter.removeAllListeners();
        this._processEndEmitter.removeAllListeners();
        this._errorEmitter.removeAllListeners();
        this._permissionRequestEmitter.removeAllListeners();
        // Health monitor events are handled separately via onRetryScheduled, onRetryExecuted, onRetriesExhausted
    }

    /**
     * Get a unique ID for this instance (placeholder implementation)
     * In a real implementation, this would return a proper instance ID
     */
    public getId(): string {
        return this._process?.pid ? `process-${this._process.pid}` : `instance-${Date.now()}`;
    }

    /**
     * Get the YOLO mode setting for this instance
     */
    public getYoloMode(): boolean | undefined {
        return this._options.yoloMode;
    }

    /**
     * Get the Plan mode setting for this instance
     */
    public getPlanMode(): boolean | undefined {
        return this._options.planMode;
    }

    /**
     * Check if this instance is still active
     */
    public isActive(): boolean {
        return this._isActive;
    }

    /**
     * Get the last used timestamp
     */
    public getLastUsed(): number {
        return this._lastUsed;
    }

    /**
     * Check if process is healthy
     */
    public isHealthy(): boolean {
        return this._isActive;
    }

    /**
     * Get the number of sessions handled
     */
    public getSessionCount(): number {
        return this._sessionCount;
    }

    /**
     * Get all session IDs handled by this instance
     */
    public getSessionIds(): Set<string> {
        return this._sessionIds;
    }

    /**
     * Get the primary session ID for this instance
     */
    public getPrimarySessionId(): string | undefined {
        return this._primarySessionId;
    }

    /**
     * Check if this instance handles a specific session ID
     */
    public hasSessionId(sessionId: string): boolean {
        return this._sessionIds.has(sessionId);
    }

    /**
     * Set the primary session ID for this instance
     */
    public setPrimarySessionId(sessionId: string): void {
        this._primarySessionId = sessionId;
        this._sessionIds.add(sessionId);
        console.log("[ProcessInstance] Set primary session ID:", sessionId);
    }

    /**
     * Check if this instance has a pending permission request for the given ID
     */
    public hasPendingPermissionRequest(requestId: string): boolean {
        return this._pendingPermissionRequests.has(requestId);
    }

    /**
     * Get a pending permission request by ID
     */
    public getPendingPermissionRequest(
        requestId: string,
    ): { toolName: string; input: Record<string, unknown>; toolUseId: string } | undefined {
        const request = this._pendingPermissionRequests.get(requestId);
        if (!request) return undefined;
        return {
            toolName: request.toolName,
            input: request.input,
            toolUseId: request.toolUseId,
        };
    }

    /**
     * Attempt to recover the process when it's unresponsive or dead
     * This will kill the old process and create a new one
     */
    private _attemptProcessRecovery(): void {
        console.log(`[ProcessInstance] Attempting process recovery...`);

        // Kill the old process if it's still running
        if (this._process && !this._process.killed) {
            console.log(`[ProcessInstance] Killing unresponsive process`);
            this._process.kill();
        }

        // Reset state
        this._isActive = true;
        this._lastUsed = Date.now();

        // Create a new process
        console.log(`[ProcessInstance] Creating new process after recovery`);
        this._createProcess();

        // Notify that process was recovered
        this._messageEmitter.emit("processRecovered", {
            instanceId: this.getId(),
            timestamp: Date.now(),
        });
    }

    // ==================== MCP Tool Helper Methods ====================

    /**
     * Extract the MCP server name from a tool name
     * For example: mcp__zhipu-web-search__search -> zhipu-web-search
     */
    private _extractMcpServerName(toolName: string): string | null {
        if (!toolName.startsWith("mcp__")) {
            return null;
        }

        const parts = toolName.split("__");
        return parts.length >= 2 ? parts[1] : null;
    }

    /**
     * Clean up resources
     */
    public dispose(): void {
        console.log("[ProcessInstance] Disposing process instance:", this.getId());
        console.log("[ProcessInstance] Process killed status:", this._process?.killed);
        console.log("[ProcessInstance] Stdin available:", !!this._process?.stdin);
        console.log("[ProcessInstance] Stdin destroyed:", this._process?.stdin?.destroyed);

        // End stdin first to stop receiving new messages
        if (this._process?.stdin && !this._process.stdin.destroyed) {
            console.log("[ProcessInstance] Ending stdin to stop message processing");
            this._process.stdin.end();
        }

        // Kill the process if it's still running
        if (this._process && !this._process.killed) {
            console.log("[ProcessInstance] Killing process with SIGTERM");
            try {
                this._process.kill("SIGTERM");
            } catch (killError) {
                console.warn(
                    "[ProcessInstance] Failed to kill process with SIGTERM:",
                    killError instanceof Error ? killError.message : killError,
                );
                // Try SIGKILL as fallback
                try {
                    console.log("[ProcessInstance] Trying SIGKILL as fallback");
                    this._process.kill("SIGKILL");
                } catch (sigKillError) {
                    console.warn(
                        "[ProcessInstance] Failed to kill process with SIGKILL:",
                        sigKillError instanceof Error ? sigKillError.message : sigKillError,
                    );
                }
            }
        }

        // Clean up event listeners and data
        this._messageEmitter.removeAllListeners();
        this._processEndEmitter.removeAllListeners();
        this._errorEmitter.removeAllListeners();
        this._permissionRequestEmitter.removeAllListeners();

        // Remove stdout/stderr event listeners if process still exists and methods are available
        if (
            this._process?.stdout &&
            typeof this._process.stdout.removeAllListeners === "function"
        ) {
            console.log("[ProcessInstance] Removing stdout event listeners");
            this._process.stdout.removeAllListeners();
        }
        if (
            this._process?.stderr &&
            typeof this._process.stderr.removeAllListeners === "function"
        ) {
            console.log("[ProcessInstance] Removing stderr event listeners");
            this._process.stderr.removeAllListeners();
        }

        this._pendingPermissionRequests.clear();
        this._sessionIds.clear();
        this._isActive = false;

        console.log("[ProcessInstance] Process instance disposed successfully");
    }
}
