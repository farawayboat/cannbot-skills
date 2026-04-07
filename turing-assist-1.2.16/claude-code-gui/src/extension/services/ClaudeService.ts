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
import { getSystemPrompt } from "../../shared/constants/system-prompt";
import { convertToWSLPath } from "../utils";
import { getUserEnv } from "../utils/userEnv";
import { ClaudeProcessPool } from "./ClaudeProcessPool";
import { ConversationMessage, ConversationService } from "./ConversationService";
import type { MCPService } from "./MCPService";
import { MultiSessionProcessPoolManager } from "./MultiSessionProcessPoolManager";

/**
 * Estimate token count for a given text
 * This is a rough estimation - actual tokenization may vary by model
 */
function estimateTokenCount(text: string): number {
    if (!text) return 0;

    // Remove extra whitespace and normalize
    const normalizedText = text.trim().replace(/\s+/g, " ");

    // Simple heuristic: average ~4 characters per token for English text
    // This is a reasonable approximation for most cases
    return Math.ceil(normalizedText.length / 4);
}

/**
 * Built-in CLI commands that should NOT be formatted as skills
 * These are handled directly by the CLI, not through the Skill tool
 */
const BUILT_IN_COMMANDS = new Set([
    "/compact",
    "/clear",
    "/help",
    "/init",
    "/config",
    "/model",
    "/cost",
    "/logout",
    "/terminal-setup",
    "/permissions",
    "/mcp",
    "/memory",
    "/doctor",
    "/resume",
    "/review",
    "/update-config",
    "/debug",
    "/simplify",
    "/batch",
    "/loop",
    "/claude-api",
    "/receiving-code-review",
    "/context",
    "/heap",
    "/heapdump",
    "/pr-comments",
    "/release-notes",
    "/security-review",
    "/insights",
]);

/**
 * Format slash command message
 * Returns:
 *   - null for built-in commands (send directly without system prompt)
 *   - formatted string for skills
 *   - original message if no slash command found
 */
function formatSlashCommandMessage(message: string): string | null {
    // Find a line that starts with /
    const lines = message.split("\n");
    let slashCommandLineIndex = -1;
    let slashCommandLine = "";

    for (let i = 0; i < lines.length; i++) {
        const trimmedLine = lines[i].trim();
        if (trimmedLine.startsWith("/")) {
            slashCommandLineIndex = i;
            slashCommandLine = trimmedLine;
            break;
        }
    }

    // No slash command found
    if (slashCommandLineIndex === -1) {
        return message;
    }

    // Extract command name (first word after /)
    const commandMatch = slashCommandLine.match(/^\/(\S+)/);
    if (commandMatch) {
        const commandName = "/" + commandMatch[1];

        // Check if it's a built-in command - return null to skip system prompt
        if (BUILT_IN_COMMANDS.has(commandName)) {
            console.log(
                "[ClaudeService] formatSlashCommandMessage - built-in command, skip system prompt:",
                commandName,
            );
            return null;
        }
    }

    console.log("[ClaudeService] formatSlashCommandMessage - found skill:", slashCommandLine);

    // Split by double space to separate command from user context
    const doubleSpaceIndex = slashCommandLine.indexOf("  ");

    let formattedCommand: string;
    if (doubleSpaceIndex === -1) {
        // No double space, just the command
        formattedCommand = `use ${slashCommandLine} slash command`;
    } else {
        // Has command and user context
        const command = slashCommandLine.substring(0, doubleSpaceIndex).trim();
        const userContext = slashCommandLine.substring(doubleSpaceIndex).trim();
        formattedCommand = `use ${command} slash command. ${userContext}`;
    }

    // Replace the slash command line with formatted version
    lines[slashCommandLineIndex] = formattedCommand;
    const result = lines.join("\n");

    console.log("[ClaudeService] formatSlashCommandMessage - output:", result);
    return result;
}

/**
 * Estimate total token count for conversation history
 */
function estimateConversationTokenCount(conversationHistory: ConversationMessage[]): number {
    let totalTokens = 0;

    for (const message of conversationHistory) {
        if (message.type === "userInput" && typeof message.data === "string") {
            totalTokens += estimateTokenCount(message.data);
        } else if (message.type === "output" && typeof message.text === "string") {
            totalTokens += estimateTokenCount(message.text);
        } else if (message.type === "sessionInfo") {
            // Session info messages are typically small
            totalTokens += 50;
        } else if (message.type === "compacting" || message.type === "compactBoundary") {
            // System messages are very small
            totalTokens += 10;
        }
        // Add some overhead for message structure/formatting
        totalTokens += 10;
    }

    return totalTokens;
}

/**
 * Build enhanced context with full token control using sliding window strategy
 *
 * NOTE: This function now returns the original message without adding conversation history.
 * Conversation history is managed by Claude CLI through --resume and --session-id parameters.
 * The GUI no longer needs to manually prepend history to prompts.
 *
 * @param conversationHistory - The conversation history (ignored, kept for API compatibility)
 * @param currentMessage - The current user message
 * @param config - Configuration options for context building (ignored, kept for API compatibility)
 * @returns Promise<string> The original message without modifications
 */
async function buildEnhancedContextWithFullTokenControl(
    conversationHistory: ConversationMessage[],
    currentMessage: string,
    config: {
        windowRounds: number;
        maxContextTokens: number;
    },
): Promise<string> {
    // Since we now use Claude CLI's --resume and --session-id for session management,
    // we no longer need to manually add conversation history to the prompt.
    // The CLI handles session continuity internally.
    return currentMessage;
}

/**
 * Truncate text to fit within specified token count
 */
function truncateTextToTokens(text: string, maxTokens: number): string {
    if (!text) return "";

    const estimatedCharsPerToken = 4;
    const maxChars = maxTokens * estimatedCharsPerToken;

    if (text.length <= maxChars) {
        return text;
    }

    // Find a good truncation point (prefer end of sentence or line)
    let truncateIndex = maxChars;

    // Look for sentence endings or newlines near the truncation point
    const sentenceEndRegex = /[.!?]\s/g;
    let lastSentenceEnd = -1;
    let match;
    while ((match = sentenceEndRegex.exec(text.substring(0, maxChars))) !== null) {
        lastSentenceEnd = match.index + match[0].length;
    }

    if (lastSentenceEnd > maxChars * 0.8) {
        truncateIndex = lastSentenceEnd;
    } else {
        // Look for newline
        const lastNewline = text.lastIndexOf("\n", maxChars);
        if (lastNewline > maxChars * 0.8) {
            truncateIndex = lastNewline;
        }
    }

    return text.substring(0, truncateIndex) + "...";
}

/**
 * Attachment data for files and images
 */
export interface AttachmentData {
    type: "file" | "image";
    name: string;
    size: number;
    dataUrl?: string;
}

/**
 * Options for sending a message to Claude
 */
export interface SendMessageOptions {
    cwd: string;
    planMode?: boolean;
    yoloMode?: boolean;
    model?: string;
    mcpConfigPath?: string;
    attachments?: AttachmentData[];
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
    private _planMode: boolean = false;
    private _pendingPermissionRequests: Map<string, PendingPermissionRequest> = new Map();
    private _lastAssistantMessage: string | undefined;

    private _messageEmitter = new EventEmitter();
    private _processEndEmitter = new EventEmitter();
    private _errorEmitter = new EventEmitter();
    private _permissionRequestEmitter = new EventEmitter();
    private _sessionIdChangeEmitter = new EventEmitter();

    // Process pool management
    private _processPool: ClaudeProcessPool | undefined; // Legacy single pool (deprecated)
    private _multiSessionPoolManager: MultiSessionProcessPoolManager | undefined;
    private _currentSessionId: string | undefined; // Track current session for cleanup

    // Track current active instance for permission responses
    private _currentProcessInstance: any = undefined;

    // Session management
    private _isNewSession: boolean = true; // Track if this is a new session (for CLI --session-id vs --resume)

    // Context management
    private _conversationService: ConversationService;

    constructor(
        private readonly _context: vscode.ExtensionContext,
        conversationService: ConversationService,
        private readonly _mcpService?: MCPService,
    ) {
        this._conversationService = conversationService;
    }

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
     * Register a callback for session ID changes
     */
    public onSessionIdChange(callback: (sessionId: string | undefined) => void): void {
        this._sessionIdChangeEmitter.on("change", callback);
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
        if (this._sessionId !== id) {
            const oldSessionId = this._sessionId;
            this._sessionId = id;
            this._currentSessionId = id; // Track current session for cleanup
            // Update conversation service session ID
            this._conversationService.setCurrentSessionId(id);
            console.log(`[ClaudeService] Session ID changed: ${oldSessionId} -> ${id}`);
            this._sessionIdChangeEmitter.emit("change", id);
        }
    }

    /**
     * Set whether this is a new session (for CLI --session-id vs --resume)
     */
    public setIsNewSession(isNew: boolean): void {
        this._isNewSession = isNew;
        console.log(`[ClaudeService] Session type: ${isNew ? "NEW" : "RESUMING"}`);
    }

    /**
     * Clean up the previous session's process pool resources
     */
    public cleanupPreviousSession(): void {
        const config = vscode.workspace.getConfiguration("claudeCodeGui");
        const perSessionProcessPool = config.get<boolean>(
            "performance.perSessionProcessPool",
            true,
        );

        if (perSessionProcessPool && this._multiSessionPoolManager) {
            // The cleanup is handled automatically when new sessions are created
            // and when the multi-session manager's cleanup timer runs
            console.log(
                "[ClaudeService] Previous session cleanup will be handled by multi-session manager",
            );
        }
    }

    /**
     * Generate a new session ID (UUID format for CLI compatibility)
     */
    private _generateSessionId(): string {
        // Use crypto.randomUUID() for proper UUID format
        return crypto.randomUUID();
    }

    /**
     * Save attachments to disk and return file paths
     */
    private async _saveAttachments(attachments: AttachmentData[], cwd: string): Promise<string[]> {
        const fs = require("fs");
        const path = require("path");
        const savedPaths: string[] = [];

        // Create attachments directory
        const attachmentsDir = path.join(cwd, ".claude-attachments");
        if (!fs.existsSync(attachmentsDir)) {
            fs.mkdirSync(attachmentsDir, { recursive: true });
        }

        for (const attachment of attachments) {
            if (!attachment.dataUrl) continue;

            // Extract base64 data from dataUrl
            const base64Data = attachment.dataUrl.split(",")[1];
            if (!base64Data) continue;

            // Generate unique filename
            const timestamp = Date.now();
            const safeName = attachment.name.replace(/[^a-zA-Z0-9.-]/g, "_");
            const filename = `${timestamp}-${safeName}`;
            const filePath = path.join(attachmentsDir, filename);

            // Save file
            fs.writeFileSync(filePath, Buffer.from(base64Data, "base64"));
            savedPaths.push(filePath);

            console.log("[ClaudeService] Saved attachment:", filePath);
        }

        return savedPaths;
    }

    /**
     * Build message with attachments reference
     */
    private _buildMessageWithAttachments(
        message: string,
        attachmentPaths: string[],
        cwd: string,
    ): string {
        if (attachmentPaths.length === 0) {
            return message;
        }

        const path = require("path");
        const attachmentRefs = attachmentPaths
            .map((p) => {
                const relativePath = path.relative(cwd, p);
                return `[Attached file: ${path.basename(p)} (${relativePath})]`;
            })
            .join("\n");

        return `${message}\n\n${attachmentRefs}`;
    }

    /**
     * Send a message to Claude
     */
    public async sendMessage(message: string, options: SendMessageOptions): Promise<void> {
        console.log("[DEBUG] === CLAUDE SERVICE SEND MESSAGE START ===");
        console.log("[DEBUG] [ClaudeService] Message length:", message.length);
        console.log("[DEBUG] [ClaudeService] Options:", JSON.stringify(options, null, 2));
        console.log("[DEBUG] [ClaudeService] Current session ID:", this._sessionId);
        console.log(
            "[DEBUG] [ClaudeService] Process pool enabled:",
            vscode.workspace
                .getConfiguration("claudeCodeGui")
                .get<boolean>("performance.enableProcessPool", false),
        );
        console.log(
            "[DEBUG] [ClaudeService] Per-session process pool enabled:",
            vscode.workspace
                .getConfiguration("claudeCodeGui")
                .get<boolean>("performance.perSessionProcessPool", true),
        );

        // Update plan mode state
        this._planMode = options.planMode === true;
        console.log("[DEBUG] [ClaudeService] Plan mode:", this._planMode);

        // Ensure SessionID is set before sending message
        if (!this._sessionId) {
            this._sessionId = this._generateSessionId();
            console.log(`[DEBUG] [ClaudeService] Generated new session ID: ${this._sessionId}`);
            this._sessionIdChangeEmitter.emit("change", this._sessionId);
            // Set the current session ID in conversation service
            this._conversationService.setCurrentSessionId(this._sessionId);
        } else {
            console.log(`[DEBUG] [ClaudeService] Using existing session ID: ${this._sessionId}`);
        }

        // Process attachments if present
        let enhancedMessage = message;
        if (options.attachments && options.attachments.length > 0) {
            console.log("[ClaudeService] Processing attachments:", options.attachments.length);
            const attachmentPaths = await this._saveAttachments(options.attachments, options.cwd);
            enhancedMessage = this._buildMessageWithAttachments(
                message,
                attachmentPaths,
                options.cwd,
            );
            console.log("[ClaudeService] Enhanced message with attachments");
        }

        const config = vscode.workspace.getConfiguration("claudeCodeGui");

        // Check if process pool is enabled
        const enableProcessPool = config.get<boolean>("performance.enableProcessPool", false);

        if (enableProcessPool) {
            console.log("[DEBUG] [ClaudeService] Using process pool mode");
            await this._sendMessageWithProcessPool(enhancedMessage, options, config);
        } else {
            console.log("[DEBUG] [ClaudeService] Using single process mode");
            await this._sendMessageWithSingleProcess(enhancedMessage, options, config);
        }
        console.log("[DEBUG] === CLAUDE SERVICE SEND MESSAGE END ===");
    }

    /**
     * Send message using process pool for better performance
     */
    private async _sendMessageWithProcessPool(
        message: string,
        options: SendMessageOptions,
        config: vscode.WorkspaceConfiguration,
    ): Promise<void> {
        console.log("[ClaudeService] ========== SEND MESSAGE ==========");
        console.log("[ClaudeService] Session ID:", this._sessionId);
        console.log("[ClaudeService] Is New Session:", this._isNewSession);
        console.log("[ClaudeService] Message length:", message.length);
        console.log("[ClaudeService] Message preview:", message.substring(0, 200) + "...");
        console.log("[ClaudeService] ========== MULTI-SESSION PROCESS POOL MODE ==========");

        // Ensure we have a valid session ID
        if (!this._sessionId) {
            throw new Error("Session ID is required for process pool mode");
        }

        // Check if per-session process pool is enabled (default: true)
        const perSessionProcessPool = config.get<boolean>(
            "performance.perSessionProcessPool",
            true,
        );

        if (perSessionProcessPool) {
            console.log("[ClaudeService] Per-session process pool enabled");

            // Initialize multi-session pool manager if not already created
            if (!this._multiSessionPoolManager) {
                console.log("[ClaudeService] Initializing multi-session process pool manager...");
                const enableSessionSync = config.get<boolean>(
                    "performance.sessionSyncEnabled",
                    false,
                );
                const poolConfig = {
                    maxInstances: config.get<number>("performance.processPoolSize", 3),
                    minInstances: 1,
                    idleTimeout: config.get<number>("performance.idleTimeout", 300000),
                    enableSessionSync,
                    cacheConfig: {
                        l1Size: config.get<number>("performance.cacheL1Size", 50),
                        l2Size: config.get<number>("performance.cacheL2Size", 200),
                        l3Size: config.get<number>("performance.cacheL3Size", 500),
                    },
                };

                const maxSessions = config.get<number>("performance.maxConcurrentSessions", 10);
                const sessionIdleTimeout = config.get<number>(
                    "performance.sessionPoolIdleTimeout",
                    600000,
                );

                this._multiSessionPoolManager = new MultiSessionProcessPoolManager(
                    poolConfig,
                    maxSessions,
                    sessionIdleTimeout,
                );
                console.log("[ClaudeService] ✅ Multi-session process pool manager initialized");
            }

            // Get the process pool for this specific session
            const sessionPool = this._multiSessionPoolManager.getPoolForSession(this._sessionId);

            // Get available process instance from the session-specific pool
            console.log("[ClaudeService] Getting available process instance from session pool...");
            console.log(
                "[ClaudeService] Session type:",
                this._isNewSession ? "NEW (will use --session-id)" : "RESUMING (will use --resume)",
            );
            const processInstance = await sessionPool.getAvailableInstance({
                ...options,
                sessionId: this._sessionId,
                isResuming: !this._isNewSession,
            });
            console.log("[ClaudeService] ✅ Process instance obtained:", processInstance.getId());

            // Set up event listeners and continue with message sending
            this._setupProcessInstanceEventListeners(processInstance);
            this._currentProcessInstance = processInstance;
            console.log("[ClaudeService] Set current process instance:", processInstance.getId());

            // Build enhanced context with full token control
            const enableContextCompression = config.get<boolean>(
                "performance.enableContextCompression",
                false,
            );
            let enhancedMessage = message;

            if (enableContextCompression) {
                console.log("[ClaudeService] Context compression enabled");
                const conversationHistory = this._conversationService.getCurrentConversation();
                const contextHistory =
                    conversationHistory.length > 0
                        ? conversationHistory.slice(0, -1)
                        : conversationHistory;

                const contextConfig = {
                    windowRounds: config.get<number>("performance.contextWindowRounds", 5),
                    maxContextTokens: config.get<number>("performance.maxContextTokens", 180000),
                };

                enhancedMessage = await buildEnhancedContextWithFullTokenControl(
                    contextHistory,
                    message,
                    contextConfig,
                );
            } else {
                enhancedMessage = message;
            }

            // Format slash command if present
            const formattedMessage = formatSlashCommandMessage(enhancedMessage);

            // Build final message - built-in commands don't need system prompt
            let messageWithSystemPrompt: string;
            if (formattedMessage === null) {
                // Built-in command: send directly without system prompt
                messageWithSystemPrompt = enhancedMessage;
                console.log("[ClaudeService] Built-in command - sending without system prompt");
            } else {
                // Normal message or skill: prepend system prompt
                const systemPrompt = getSystemPrompt(options.planMode === true);
                messageWithSystemPrompt = `${systemPrompt}\n\n---\n\n${formattedMessage}`;
            }

            console.log("[ClaudeService] Sending message to process instance...");
            console.log("[ClaudeService] === FINAL PROMPT SENT TO CLAUDE ===");
            console.log("[ClaudeService] Session ID:", this._sessionId);
            console.log("[ClaudeService] Plan mode:", options.planMode);
            console.log(
                "[ClaudeService] Prompt length:",
                messageWithSystemPrompt.length,
                "characters",
            );
            console.log(
                "[ClaudeService] Estimated tokens:",
                estimateTokenCount(messageWithSystemPrompt),
            );
            console.log("[ClaudeService] Full prompt:");
            console.log(messageWithSystemPrompt);
            console.log("[ClaudeService] === END OF FINAL PROMPT ===");
            await processInstance.sendMessage(this._sessionId || "", messageWithSystemPrompt);
            console.log("[ClaudeService] ✅ Message sent successfully to process pool");
            console.log("[ClaudeService] ====================================");

            // Mark session as no longer new after first message
            this._isNewSession = false;
            return;
        }

        // Fallback to legacy single process pool mode
        console.log("[ClaudeService] Using legacy single process pool mode");

        // Initialize process pool if not already created
        if (!this._processPool) {
            console.log("[ClaudeService] Initializing new process pool...");
            const enableSessionSync = config.get<boolean>("performance.sessionSyncEnabled", false);
            const poolConfig = {
                maxInstances: config.get<number>("performance.processPoolSize", 3),
                minInstances: 1,
                idleTimeout: config.get<number>("performance.idleTimeout", 300000),
                enableSessionSync,
                cacheConfig: {
                    l1Size: config.get<number>("performance.cacheL1Size", 50),
                    l2Size: config.get<number>("performance.cacheL2Size", 200),
                    l3Size: config.get<number>("performance.cacheL3Size", 500),
                },
            };
            console.log(
                "[ClaudeService] Process pool configuration:",
                JSON.stringify(poolConfig, null, 2),
            );
            this._processPool = new ClaudeProcessPool(poolConfig);
            console.log("[ClaudeService] ✅ Process pool initialized successfully");
        } else {
            console.log("[ClaudeService] ✅ Process pool already exists, reusing existing pool");
        }

        // Get available process instance from pool
        console.log("[ClaudeService] Getting available process instance from pool...");
        console.log(
            "[ClaudeService] Session type:",
            this._isNewSession ? "NEW (will use --session-id)" : "RESUMING (will use --resume)",
        );
        const processInstance = await this._processPool.getAvailableInstance({
            ...options,
            sessionId: this._sessionId,
            isResuming: !this._isNewSession,
        });
        console.log("[ClaudeService] ✅ Process instance obtained:", processInstance.getId());

        // If context compression is enabled, compress the message context
        const enableContextCompression = config.get<boolean>(
            "performance.enableContextCompression",
            false,
        );
        let enhancedMessage = message;

        if (enableContextCompression) {
            console.log("[ClaudeService] Context compression enabled");
            // Retrieve current conversation history
            const conversationHistory = this._conversationService.getCurrentConversation();

            // Exclude the current user message from context compression
            // The current user message is the last message in the history
            const contextHistory =
                conversationHistory.length > 0
                    ? conversationHistory.slice(0, -1)
                    : conversationHistory;

            // Use new hybrid strategy with full token control
            const contextConfig = {
                windowRounds: config.get<number>("performance.contextWindowRounds", 5),
                maxContextTokens: config.get<number>("performance.maxContextTokens", 180000),
            };

            enhancedMessage = await buildEnhancedContextWithFullTokenControl(
                contextHistory,
                message,
                contextConfig,
            );
        } else {
            enhancedMessage = message;
        }

        // Set up event listeners to forward events from process instance
        this._setupProcessInstanceEventListeners(processInstance);

        // Track current active instance for permission responses
        this._currentProcessInstance = processInstance;
        console.log("[ClaudeService] Set current process instance:", processInstance.getId());

        // Send message to the process instance
        console.log("[ClaudeService] Sending message to process instance...");
        console.log("[ClaudeService] === FINAL PROMPT SENT TO CLAUDE ===");
        console.log("[ClaudeService] Session ID:", this._sessionId);
        console.log("[ClaudeService] Prompt length:", enhancedMessage.length, "characters");
        console.log("[ClaudeService] Estimated tokens:", estimateTokenCount(enhancedMessage));
        console.log("[ClaudeService] Full prompt:");
        console.log(enhancedMessage);
        console.log("[ClaudeService] === END OF FINAL PROMPT ===");
        await processInstance.sendMessage(this._sessionId || "", enhancedMessage);
        console.log("[ClaudeService] ✅ Message sent successfully to process pool");
        console.log("[ClaudeService] ====================================");

        // Mark session as no longer new after first message
        this._isNewSession = false;
    }

    /**
     * Send message using single process (original behavior)
     */
    private async _sendMessageWithSingleProcess(
        message: string,
        options: SendMessageOptions,
        config: vscode.WorkspaceConfiguration,
    ): Promise<void> {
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
                console.log("[ClaudeService] Plan mode enabled");
            }
        }

        if (options.mcpConfigPath) {
            args.push("--mcp-config", convertToWSLPath(options.mcpConfigPath));
        }

        // Default model: claude-haiku-4-5-20251001
        //args.push("--model", "claude-haiku-4-5-20251001");
        args.push("--model", "opus");

        // Note: System prompt is now prepended to user messages instead of using --append-system-prompt

        if (this._sessionId) {
            args.push("--resume", this._sessionId);
            console.log("Resuming session:", this._sessionId);
        } else {
            console.log("Starting new session");
        }

        // If context compression is enabled, compress the message context
        const enableContextCompression = config.get<boolean>(
            "performance.enableContextCompression",
            false,
        );
        let enhancedMessage = message;

        if (enableContextCompression) {
            console.log("[ClaudeService] Context compression enabled");
            // Retrieve current conversation history
            const conversationHistory = this._conversationService.getCurrentConversation();

            // Exclude the current user message from context compression
            // The current user message is the last message in the history
            const contextHistory =
                conversationHistory.length > 0
                    ? conversationHistory.slice(0, -1)
                    : conversationHistory;

            // Use new hybrid strategy with full token control
            const contextConfig = {
                windowRounds: config.get<number>("performance.contextWindowRounds", 5),
                maxContextTokens: config.get<number>("performance.maxContextTokens", 180000),
            };

            enhancedMessage = await buildEnhancedContextWithFullTokenControl(
                contextHistory,
                message,
                contextConfig,
            );
        } else {
            enhancedMessage = message;
        }

        console.log("[ClaudeService] Claude CLI command args:", args);
        console.log("[ClaudeService] YOLO mode status for CLI:", {
            yoloMode: options.yoloMode,
            isYOLOEnabled: options.yoloMode === true,
            planMode: options.planMode,
            hasDangerouslySkipPermissions: args.includes("--dangerously-skip-permissions"),
            hasPermissionPromptTool: args.includes("--permission-prompt-tool"),
        });

        const wslEnabled = config.get<boolean>("wsl.enabled", DEFAULT_WSL_CONFIG.ENABLED);
        const wslDistro = config.get<string>("wsl.distro", DEFAULT_WSL_CONFIG.DISTRO);
        const nodePath = config.get<string>("wsl.nodePath", DEFAULT_WSL_CONFIG.NODE_PATH);
        const claudePath = config.get<string>("wsl.claudePath", DEFAULT_WSL_CONFIG.CLAUDE_PATH);

        // Create new AbortController for this request
        this._abortController = new AbortController();

        let claudeProcess: cp.ChildProcess;

        if (wslEnabled) {
            console.log("Using WSL configuration:", {
                wslDistro,
                nodePath,
                claudePath,
            });
            const wslCommand = `"${nodePath}" --no-warnings --enable-source-maps "${claudePath}" ${args.join(" ")}`;

            this._isWslProcess = true;
            this._wslDistro = wslDistro;

            const userEnv = getUserEnv();
            claudeProcess = cp.spawn("wsl", ["-d", wslDistro, "bash", "-ic", wslCommand], {
                signal: this._abortController.signal,
                detached: process.platform !== "win32",
                cwd: options.cwd,
                stdio: ["pipe", "pipe", "pipe"],
                env: {
                    ...userEnv,
                    FORCE_COLOR: "0",
                    NO_COLOR: "1",
                },
            });
        } else {
            this._isWslProcess = false;

            const userEnv = getUserEnv();
            claudeProcess = cp.spawn("claude", args, {
                signal: this._abortController.signal,
                shell: process.platform === "win32",
                detached: process.platform !== "win32",
                cwd: options.cwd,
                stdio: ["pipe", "pipe", "pipe"],
                env: {
                    ...userEnv,
                    FORCE_COLOR: "0",
                    NO_COLOR: "1",
                },
            });
        }

        this._process = claudeProcess;

        // Format slash command if present
        const formattedMessage = formatSlashCommandMessage(enhancedMessage);

        // Build final message - built-in commands don't need system prompt
        let messageWithSystemPrompt: string;
        if (formattedMessage === null) {
            // Built-in command: send directly without system prompt
            messageWithSystemPrompt = enhancedMessage;
            console.log("[ClaudeService] Built-in command - sending without system prompt");
        } else {
            // Normal message or skill: prepend system prompt
            const systemPrompt = getSystemPrompt(options.planMode === true);
            messageWithSystemPrompt = `${systemPrompt}\n\n---\n\n${formattedMessage}`;
        }

        console.log("[ClaudeService] Sending message to single process...");
        console.log("[ClaudeService] === FINAL PROMPT SENT TO CLAUDE ===");
        console.log("[ClaudeService] Session ID:", this._sessionId);
        console.log("[ClaudeService] Plan mode:", options.planMode);
        console.log("[ClaudeService] Prompt length:", messageWithSystemPrompt.length, "characters");
        console.log(
            "[ClaudeService] Estimated tokens:",
            estimateTokenCount(messageWithSystemPrompt),
        );
        console.log("[ClaudeService] Full prompt:");
        console.log(messageWithSystemPrompt);
        console.log("[ClaudeService] === END OF FINAL PROMPT ===");
        if (claudeProcess.stdin) {
            const userMessage = {
                type: "user",
                session_id: this._sessionId || "",
                message: {
                    role: "user",
                    content: [{ type: "text", text: messageWithSystemPrompt }],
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
     * Setup event listeners to forward events from process instance
     */
    private _setupProcessInstanceEventListeners(processInstance: any): void {
        // Remove existing listeners to avoid duplication
        if (typeof processInstance.removeAllListeners === "function") {
            processInstance.removeAllListeners();
            console.log("[ClaudeService] Removed existing event listeners from process instance");
        }

        // Forward events from process instance
        processInstance.onMessage((message: any) => {
            console.log("[ClaudeService] Received message from process instance:", message.type);

            // No result message filtering - all result messages need to be processed for state management

            // Store assistant messages for duplicate detection
            if (message.type === "assistant" && message.message?.content) {
                const content = message.message.content
                    .map((item: any) => item.text)
                    .join("\n")
                    .trim();
                this._lastAssistantMessage = content;
            }

            this._messageEmitter.emit("message", message);
        });

        processInstance.onProcessEnd(() => {
            console.log("[ClaudeService] Process instance ended");
            this._currentProcessInstance = undefined;
            console.log("[ClaudeService] Cleared current active instance reference");
            this._processEndEmitter.emit("end");
        });

        processInstance.onError((error: string) => {
            console.log("[ClaudeService] Process instance error:", error);
            this._errorEmitter.emit("error", error);
        });

        processInstance.onPermissionRequest((request: any) => {
            console.log("[ClaudeService] Process instance permission request:", request.toolName);
            this._permissionRequestEmitter.emit("request", request);
        });
    }

    /**
     * Stop the current Claude process
     */
    public async stopProcess(): Promise<void> {
        console.log("[ClaudeService] === STOP PROCESS CALLED ===");
        console.log("[ClaudeService] Current session ID:", this._sessionId);
        console.log(
            "[ClaudeService] Current process instance:",
            this._currentProcessInstance?.getId(),
        );
        console.log("[ClaudeService] Has abort controller:", !!this._abortController);
        console.log("[ClaudeService] Has main process:", !!this._process);

        const config = vscode.workspace.getConfiguration("claudeCodeGui");
        const enableProcessPool = config.get<boolean>("performance.enableProcessPool", false);
        const perSessionProcessPool = config.get<boolean>(
            "performance.perSessionProcessPool",
            true,
        );

        console.log("[ClaudeService] Process pool config:", {
            enableProcessPool,
            perSessionProcessPool,
        });

        if (enableProcessPool) {
            if (perSessionProcessPool && this._multiSessionPoolManager && this._sessionId) {
                // For multi-session process pool mode, stop the current session's process
                console.log(
                    "[ClaudeService] Multi-session process pool mode enabled, stopping process for current session",
                );

                // First, try to stop the current active instance if it exists and is active
                if (this._currentProcessInstance && this._currentProcessInstance.isActive()) {
                    console.log(
                        "[ClaudeService] Stopping current active instance:",
                        this._currentProcessInstance.getId(),
                    );
                    this._currentProcessInstance.dispose();
                    console.log(
                        "[ClaudeService] Disposed current active instance:",
                        this._currentProcessInstance.getId(),
                    );
                    this._currentProcessInstance = undefined;
                    console.log("[ClaudeService] Cleared current active instance reference");
                    return;
                }

                // Fallback: Get the session-specific pool and stop any active instance
                const sessionPool = this._multiSessionPoolManager.getPoolForSession(
                    this._sessionId,
                );
                const instances = sessionPool.getAllInstances();

                console.log("[ClaudeService] Session pool instances count:", instances.length);
                let foundActiveInstance = false;
                // Find and stop active instances for this session
                for (const instance of instances) {
                    console.log(
                        "[ClaudeService] Checking instance:",
                        instance.getId(),
                        "isActive:",
                        instance.isActive(),
                    );
                    if (instance.isActive()) {
                        console.log(
                            "[ClaudeService] Found active instance for current session:",
                            instance.getId(),
                        );
                        instance.dispose();
                        console.log("[ClaudeService] Disposed instance:", instance.getId());
                        foundActiveInstance = true;
                        break;
                    }
                }

                if (!foundActiveInstance) {
                    console.log(
                        "[ClaudeService] WARNING: No active instance found for current session!",
                    );
                }

                // Clear current active instance reference
                this._currentProcessInstance = undefined;
                console.log("[ClaudeService] Cleared current active instance reference");

                return;
            } else if (this._processPool) {
                // For legacy single process pool mode
                console.log(
                    "[ClaudeService] Legacy process pool mode enabled, stopping process for current session",
                );

                // First, try to stop the current active instance if it exists and is active
                if (this._currentProcessInstance && this._currentProcessInstance.isActive()) {
                    console.log(
                        "[ClaudeService] Stopping current active instance:",
                        this._currentProcessInstance.getId(),
                    );
                    this._currentProcessInstance.dispose();
                    console.log(
                        "[ClaudeService] Disposed current active instance:",
                        this._currentProcessInstance.getId(),
                    );
                    this._currentProcessInstance = undefined;
                    console.log("[ClaudeService] Cleared current active instance reference");
                    return;
                }

                // Fallback: Get all instances from the pool
                const instances = this._processPool.getAllInstances();

                console.log("[ClaudeService] Process pool instances count:", instances.length);
                let foundActiveInstance = false;
                // Find instances that are active and handle the current session
                for (const instance of instances) {
                    console.log(
                        "[ClaudeService] Checking instance:",
                        instance.getId(),
                        "isActive:",
                        instance.isActive(),
                        "hasSessionId:",
                        this._sessionId ? instance.hasSessionId(this._sessionId) : "no session",
                    );
                    if (
                        instance.isActive() &&
                        this._sessionId &&
                        instance.hasSessionId(this._sessionId)
                    ) {
                        console.log(
                            "[ClaudeService] Found active instance for current session:",
                            instance.getId(),
                        );
                        instance.dispose();
                        console.log("[ClaudeService] Disposed instance:", instance.getId());
                        foundActiveInstance = true;
                        break;
                    }
                }

                if (!foundActiveInstance) {
                    console.log(
                        "[ClaudeService] WARNING: No active instance found with matching session ID!",
                    );
                    // Try to find any active instance as fallback
                    for (const instance of instances) {
                        if (instance.isActive()) {
                            console.log(
                                "[ClaudeService] Fallback: Found active instance (different session):",
                                instance.getId(),
                            );
                            instance.dispose();
                            console.log(
                                "[ClaudeService] Disposed fallback instance:",
                                instance.getId(),
                            );
                            foundActiveInstance = true;
                            break;
                        }
                    }
                }

                if (!foundActiveInstance) {
                    console.log("[ClaudeService] WARNING: No active instances found at all!");
                }

                // Clear current active instance reference
                this._currentProcessInstance = undefined;
                console.log("[ClaudeService] Cleared current active instance reference");

                return;
            }
        }

        console.log("[ClaudeService] Using non-process-pool mode to stop process");
        if (!this._process) {
            console.log("[ClaudeService] No main process found to stop");
            return;
        }

        try {
            console.log("[ClaudeService] Stopping main process with PID:", this._process.pid);
            if (this._abortController) {
                console.log("[ClaudeService] Aborting current request");
                this._abortController.abort();
            }

            // End stdin first
            if (this._process.stdin && !this._process.stdin.destroyed) {
                console.log("[ClaudeService] Ending stdin for process");
                this._process.stdin.end();
            }

            // Try to kill the process gracefully
            if (this._isWslProcess && process.platform === "win32") {
                // For WSL on Windows, use taskkill
                try {
                    cp.execSync(`taskkill /pid ${this._process.pid} /T /F`, {
                        stdio: "ignore",
                    });
                    console.log(
                        "[ClaudeService] Terminated WSL process with taskkill:",
                        this._process.pid,
                    );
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
                    console.log("[ClaudeService] Terminated process group:", -this._process.pid);
                } catch (groupKillError) {
                    console.warn(
                        "[ClaudeService] Failed to kill process group, trying direct kill:",
                        groupKillError instanceof Error ? groupKillError.message : groupKillError,
                    );
                    try {
                        this._process.kill("SIGTERM");
                        console.log(
                            "[ClaudeService] Terminated process with SIGTERM:",
                            this._process.pid,
                        );
                    } catch (directKillError) {
                        console.warn(
                            "[ClaudeService] Failed to kill process directly (may already be terminated):",
                            directKillError instanceof Error
                                ? directKillError.message
                                : directKillError,
                        );
                        // Try SIGKILL as a last resort
                        try {
                            this._process.kill("SIGKILL");
                            console.log(
                                "[ClaudeService] Terminated process with SIGKILL:",
                                this._process.pid,
                            );
                        } catch (killError) {
                            console.warn(
                                "[ClaudeService] Failed to kill process with SIGKILL:",
                                killError instanceof Error ? killError.message : killError,
                            );
                        }
                    }
                }
            }

            this._process = undefined;
            this._cancelPendingPermissionRequests();
            console.log("[ClaudeService] Process stopped and resources cleaned up");
        } catch (error) {
            console.error("Error stopping Claude process:", error);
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
        const config = vscode.workspace.getConfiguration("claudeCodeGui");
        const enableProcessPool = config.get<boolean>("performance.enableProcessPool", false);
        const perSessionProcessPool = config.get<boolean>(
            "performance.perSessionProcessPool",
            true,
        );

        if (enableProcessPool) {
            if (perSessionProcessPool && this._multiSessionPoolManager && this._sessionId) {
                // In multi-session process pool mode, use the current active instance
                console.log(
                    "[ClaudeService] Multi-session process pool mode enabled, using current active instance for permission response",
                );

                if (this._currentProcessInstance) {
                    console.log(
                        "[ClaudeService] Found current active instance, forwarding permission response",
                    );
                    this._currentProcessInstance.sendPermissionResponse(
                        requestId,
                        approved,
                        alwaysAllow,
                        selectedOptions,
                    );
                    return;
                } else {
                    console.error(
                        "[ClaudeService] No current active instance available, trying fallback",
                    );
                    // Fallback: try to find the instance by checking the session-specific pool
                    const sessionPool = this._multiSessionPoolManager.getPoolForSession(
                        this._sessionId,
                    );
                    const instances = sessionPool.getAllInstances();
                    for (const instance of instances) {
                        if (instance.hasPendingPermissionRequest(requestId)) {
                            console.log(
                                "[ClaudeService] Found instance with pending permission request, forwarding response",
                            );
                            instance.sendPermissionResponse(
                                requestId,
                                approved,
                                alwaysAllow,
                                selectedOptions,
                            );
                            return;
                        }
                    }
                }
            } else if (this._processPool) {
                // In legacy single process pool mode, use the current active instance
                console.log(
                    "[ClaudeService] Legacy process pool mode enabled, using current active instance for permission response",
                );

                if (this._currentProcessInstance) {
                    console.log(
                        "[ClaudeService] Found current active instance, forwarding permission response",
                    );
                    this._currentProcessInstance.sendPermissionResponse(
                        requestId,
                        approved,
                        alwaysAllow,
                        selectedOptions,
                    );
                    return;
                } else {
                    console.error(
                        "[ClaudeService] No current active instance available, trying fallback",
                    );
                    // Fallback: try to find the instance by checking all instances in the pool
                    const instances = this._processPool.getAllInstances();
                    for (const instance of instances) {
                        if (instance.hasPendingPermissionRequest(requestId)) {
                            console.log(
                                "[ClaudeService] Found instance with pending permission request, forwarding response",
                            );
                            instance.sendPermissionResponse(
                                requestId,
                                approved,
                                alwaysAllow,
                                selectedOptions,
                            );
                            return;
                        }
                    }
                }
            }
        }

        // Fallback: check if request is in local pending requests
        const pendingRequest = this._pendingPermissionRequests.get(requestId);
        if (pendingRequest) {
            console.log("[ClaudeService] Found pending permission request in local storage");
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
                            updatedPermissions: alwaysAllow
                                ? pendingRequest.suggestions
                                : undefined,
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

            const responseJson = JSON.stringify(response) + "\n";
            console.log("Sending permission response:", responseJson);
            this._process.stdin.write(responseJson);
        } else {
            console.error("No pending permission request found for id:", requestId);
        }
    }

    /**
     * Check if user is logged in to cannbot
     * @returns Promise<boolean> true if logged in, false otherwise
     */
    public async checkCannbotLoginStatus(): Promise<boolean> {
        try {
            const sessionInfo = (await vscode.commands.executeCommand(
                "cannbot.getSessionInfo",
            )) as any;
            const isLoggedIn = !!(
                sessionInfo &&
                (sessionInfo.sessionId || (sessionInfo.account && sessionInfo.account.id))
            );
            console.log("[ClaudeService] Login status check:", { isLoggedIn, sessionInfo });
            return isLoggedIn;
        } catch (error) {
            console.warn("[ClaudeService] Failed to check login status:", error);
            return false;
        }
    }

    /**
     * Check if Claude CLI is installed
     * Executes 'claude --version' to verify installation
     * Supports both native and WSL environments
     * @returns Promise with installation status, version, and error info
     */
    public async checkClaudeCliInstalled(): Promise<{
        installed: boolean;
        version?: string;
        error?: string;
    }> {
        const platform = process.platform;
        const config = vscode.workspace.getConfiguration("claudeCodeGui");
        const wslEnabled = config.get<boolean>("wsl.enabled", DEFAULT_WSL_CONFIG.ENABLED);

        try {
            const { execSync } = await import("child_process");
            let output: string;

            if (wslEnabled) {
                const wslDistro = config.get<string>("wsl.distro", DEFAULT_WSL_CONFIG.DISTRO);
                console.log(`[ClaudeService] Checking Claude CLI in WSL (${wslDistro})...`);
                output = execSync(`wsl -d ${wslDistro} -- claude --version`, {
                    encoding: "utf-8",
                    timeout: 15000,
                });
            } else if (platform === "win32") {
                console.log("[ClaudeService] Checking Claude CLI on Windows...");
                output = execSync("claude --version", {
                    encoding: "utf-8",
                    timeout: 15000,
                    shell: "cmd.exe",
                });
            } else {
                console.log("[ClaudeService] Checking Claude CLI on Unix...");
                output = execSync("claude --version", {
                    encoding: "utf-8",
                    timeout: 15000,
                });
            }

            const versionMatch = output.match(/(\d+\.\d+\.\d+)/);
            if (versionMatch) {
                const version = versionMatch[1];
                console.log("[ClaudeService] Claude CLI version:", version);
                return { installed: true, version };
            } else {
                // 输出不包含版本号，可能是错误消息
                console.warn(
                    "[ClaudeService] Claude CLI output does not match version pattern:",
                    output,
                );
                return {
                    installed: false,
                    error: "Claude CLI 未安装或不在 PATH 中",
                };
            }
        } catch (error: any) {
            console.error("[ClaudeService] Claude CLI check failed:", error.message);
            return {
                installed: false,
                error: "Claude CLI 未安装或不在 PATH 中",
            };
        }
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
        this._sessionIdChangeEmitter.removeAllListeners();

        // Dispose multi-session process pool manager if it exists
        if (this._multiSessionPoolManager) {
            if (this._currentSessionId) {
                this._multiSessionPoolManager.cleanupSessionPool(this._currentSessionId);
            }
            this._multiSessionPoolManager.dispose();
            this._multiSessionPoolManager = undefined;
        }

        // Dispose legacy process pool if it exists
        if (this._processPool) {
            this._processPool.dispose();
            this._processPool = undefined;
        }
    }

    /**
     * Clear all process pools to force creation of new processes with updated config
     * This is useful when MCP configuration changes
     */
    public clearProcessPools(): void {
        console.log("[ClaudeService] Clearing all process pools for config update");

        // Clear multi-session process pool manager
        if (this._multiSessionPoolManager) {
            this._multiSessionPoolManager.clearAllPools();
        }

        // Clear legacy process pool
        if (this._processPool) {
            this._processPool.clearAllInstances();
        }

        // Clear current process instance reference
        this._currentProcessInstance = undefined;

        console.log("[ClaudeService] All process pools cleared");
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
        // First check local pending requests
        const localRequest = this._pendingPermissionRequests.get(requestId);
        if (localRequest) {
            return localRequest;
        }

        // In process pool mode, check the current active instance
        const config = vscode.workspace.getConfiguration("claudeCodeGui");
        const enableProcessPool = config.get<boolean>("performance.enableProcessPool", false);

        if (enableProcessPool && this._currentProcessInstance) {
            return this._currentProcessInstance.getPendingPermissionRequest(requestId);
        }

        return undefined;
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
    public autoApproveAllPendingRequests(): void {
        const pendingIds = this.getPendingPermissionRequestIds();
        console.log(
            `[ClaudeService] Auto-approving ${pendingIds.length} pending permission requests (YOLO mode enabled)`,
        );

        for (const requestId of pendingIds) {
            this.sendPermissionResponse(requestId, true, false);
        }
    }

    // ==================== Private Methods ====================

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

            // Filter out duplicate result messages that contain the same content as assistant messages
            if (jsonData.result && this._lastAssistantMessage) {
                // Check if the result content is similar to the last assistant message
                const resultContent = jsonData.result.trim();
                const assistantContent = this._lastAssistantMessage.trim();

                // If they are similar, don't emit this message to avoid duplication
                if (resultContent.includes(assistantContent.substring(0, 100))) {
                    console.log("[ClaudeService] Filtering out duplicate result message");
                    return;
                }
            }
        }

        // Store assistant messages for duplicate detection
        if (jsonData.type === "assistant" && jsonData.message?.content) {
            const content = jsonData.message.content
                .map((item: any) => item.text)
                .join("\n")
                .trim();
            this._lastAssistantMessage = content;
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

        // Debug logging for all permission requests
        console.log("[ClaudeService] Permission request received:", {
            toolName,
            hasCommand: !!input.command,
            command: input.command ? (input.command as string).substring(0, 100) : undefined,
        });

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

        // Note: Removed GUI-level tool restrictions. Claude CLI manages tool behavior internally.
        // - find command: CLI decides whether to allow or suggest Glob tool
        // - Plan mode: CLI handles permission mode via --permission-mode flag
        // GUI no longer interferes with CLI's default behavior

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