/**
 * Webview Message Handlers
 *
 * Message handler implementations for webview communication.
 * Each handler function handles a specific message type from the webview.
 *
 * @module webview/handlers/messageHandlers
 */

import * as crypto from "crypto";
import * as path from "path";
import * as vscode from "vscode";
import { FileMentionService } from "../../services/FileMentionService";
import { opencodeMessageHandlers } from "./opencodeHandlers";
import type { MessageHandlerContext, MessageHandlerMap, WebviewMessage } from "./types";
import { requireLogin } from "./types";

// ============================================================================
// Session Handlers
// ============================================================================

const handleSendMessage = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const text = (message.message ?? message.text) as string | undefined;
    if (!text) {
        console.log("[MessageHandler] Empty message, returning");
        return;
    }
    const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
    const cwd = workspaceFolder ? workspaceFolder.uri.fsPath : process.cwd();

    // Build message with thinking mode prefix if enabled
    let actualMessage = text;
    const thinkingMode = message.thinkingMode as boolean | undefined;
    if (thinkingMode) {
        actualMessage = "ULTRATHINK THROUGH THIS STEP BY STEP: \n" + text;
    }

    const state = context.getState();
    context.setState({
        isProcessing: true,
        draftMessage: "",
        hasOpenOutput: false,
    });

    // Ensure session ID is set before saving message
    // This prevents messages from being saved to a temporary session
    if (!context.claudeService.sessionId) {
        const newSessionId = crypto.randomUUID();
        context.claudeService.setSessionId(newSessionId);
        context.claudeService.setIsNewSession(true);
        console.log(
            "[MessageHandler] Generated new session ID before saving message:",
            newSessionId,
        );
    }

    // Save user input in conversation history
    context.sendAndSaveMessage({ type: "userInput", data: text });

    // Set processing state
    context.postMessage({ type: "setProcessing", isProcessing: true });
    context.postMessage({ type: "loading", message: "CANNBot正在处理中..." });

    // Get configuration and message options
    const config = vscode.workspace.getConfiguration("claudeCodeGui");
    const yoloMode = message.yoloMode as boolean | undefined;
    const planMode = message.planMode as boolean | undefined;

    console.log("[MessageHandler] YOLO mode switch status:", {
        fromMessage: message.yoloMode,
        resolvedValue: yoloMode,
        isYOLOEnabled: yoloMode === true,
        planMode: planMode,
        model: state.selectedModel || undefined,
    });

    console.log("[MessageHandler] Sending message with options:", {
        planMode,
        yoloMode,
        model: state.selectedModel || undefined,
    });

    // Get attachments from message
    const attachments = message.attachments as
        | Array<{
              type: "file" | "image";
              name: string;
              size: number;
              dataUrl?: string;
          }>
        | undefined;

    console.log("[MessageHandler] Attachments:", attachments?.length || 0);

    // Get filtered MCP config path (only includes enabled servers)
    const mcpConfigPath = await context.mcpService.getFilteredConfigPath();
    console.log("[MessageHandler] MCP config path:", mcpConfigPath);

    // Send message to Claude with attachments
    await context.claudeService.sendMessage(actualMessage, {
        cwd,
        planMode,
        yoloMode,
        model: state.selectedModel || undefined,
        mcpConfigPath,
        attachments,
    });
};

const handleNewSession = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.newSession();
};

const handleStopGeneration = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[MessageHandler] === STOP GENERATION REQUEST RECEIVED ===");
    console.log("[MessageHandler] Current session state:", context.getState());
    // Save the conversation before stopping (so interrupted conversations are preserved)
    await context.saveConversation();
    console.log("[MessageHandler] Conversation saved, calling claudeService.stopProcess()");
    await context.claudeService.stopProcess();

    // Clear processing state to update frontend UI
    console.log("[MessageHandler] Clearing processing state and updating frontend");
    context.postMessage({ type: "setProcessing", isProcessing: false });
    context.postMessage({ type: "loading", message: "" });
    context.postMessage({ type: "clearLoading" });

    // Persist and update state for window focus recovery
    await context.extensionContext.workspaceState.update("claude.webviewState", {
        isProcessing: false,
    });
    context.setState({ isProcessing: false });

    console.log("[MessageHandler] === STOP GENERATION COMPLETED ===");
};

const handleClearConversation = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.newSession();
};

// ============================================================================
// Conversation Handlers
// ============================================================================

const handleGetConversationList = (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): void => {
    context.sendConversationList();
};

const handleLoadConversation = (message: WebviewMessage, context: MessageHandlerContext): void => {
    const filename = message.filename as string | undefined;
    if (filename) {
        context.loadConversation(filename);
    }
};

const handleDeleteConversation = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const filename = message.filename as string | undefined;
    if (filename) {
        const deleted = await context.conversationService.deleteConversation(filename);
        if (deleted) {
            context.postMessage({
                type: "conversationDeleted",
                filename,
            });
            context.sendConversationList();
        }
    }
};

const handleRenameConversation = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const sessionId = message.sessionId as string | undefined;
    const newTitle = message.newTitle as string | undefined;

    if (sessionId && newTitle) {
        const renamed = await context.conversationService.renameConversation(sessionId, newTitle);
        if (renamed) {
            context.postMessage({
                type: "conversationRenamed",
                sessionId,
                newTitle,
            });
            context.sendConversationList();
        }
    }
};

// ============================================================================
// Settings Handlers
// ============================================================================

const handleGetSettings = (_message: WebviewMessage, context: MessageHandlerContext): void => {
    context.sendCurrentSettings();
};

const handleRequestState = (_message: WebviewMessage, context: MessageHandlerContext): void => {
    const state = context.getState();
    const currentMessages = context.conversationService.getCurrentConversation();

    let restoreState: Record<string, unknown> | undefined;
    if (currentMessages.length > 0) {
        restoreState = {
            messages: currentMessages,
            sessionId: context.claudeService.sessionId ?? null,
            totalCost: state.totalCost,
            totalTokens: {
                input: state.totalTokensInput,
                output: state.totalTokensOutput,
            },
            isProcessing: state.isProcessing,
        };
    }

    context.postMessage({
        type: "restoreState",
        state: restoreState,
    });

    // Usage service disabled - API rate limit feature temporarily disabled
    // const usageData = context.usageService.currentUsage;
    // if (usageData) {
    //     context.postMessage({
    //         type: "usageData",
    //         data: usageData,
    //     });
    // } else {
    //     const usageError = context.usageService.lastError;
    //     if (usageError) {
    //         context.postMessage({
    //             type: "usageError",
    //             error: usageError,
    //         });
    //     }
    // }
};

const handleSaveState = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.extensionContext.workspaceState.update("claude.webviewState", message.state);
};

const handleSaveSettings = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const settings = message.settings as Record<string, unknown> | undefined;
    if (settings) {
        await context.updateSettings(settings);
    }
};

const handleSelectModel = (message: WebviewMessage, context: MessageHandlerContext): void => {
    const model = message.model as string | undefined;
    if (model) {
        context.setSelectedModel(model);
    }
};

// ============================================================================
// File Handlers
// ============================================================================

const handleOpenFile = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.openFileInEditor(
        message.filePath as string,
        message.line as number | undefined,
        message.column as number | undefined,
        message.preview as boolean | undefined,
    );
};

const handleOpenDiff = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.openDiffEditor(
        message.oldContent as string,
        message.newContent as string,
        message.filePath as string,
    );
};

const handleOpenMarkdownPreview = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const content = message.content as string | undefined;
    if (!content) {
        return;
    }
    const title = typeof message.title === "string" ? message.title : undefined;
    await context.openMarkdownPreview(content, title);
};

// ============================================================================
// Permission Handlers
// ============================================================================

const handlePermissionResponse = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const requestId = (message.requestId ?? message.id) as string | undefined;
    const decision = (message.decision as string) ?? "deny";
    const approved = decision !== "deny";
    // Check for alwaysAllow flag in the message
    const alwaysAllow = (message.alwaysAllow as boolean) ?? false;
    // Get custom pattern if provided
    const pattern = (message.pattern as string) ?? undefined;

    const pendingRequest = requestId
        ? context.claudeService.getPendingPermissionRequest(requestId)
        : undefined;

    if (requestId) {
        context.claudeService.sendPermissionResponse(requestId, approved, alwaysAllow);
    }

    if (alwaysAllow && pendingRequest) {
        await context.permissionService.savePermission(
            pendingRequest.toolName,
            pendingRequest.input,
            pattern,
        );
    }
};

const handleQuestionResponse = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const requestId = (message.requestId ?? message.id) as string | undefined;
    const denied = (message.denied as boolean) ?? false;
    const selectedOptions = (message.selectedOptions as string[]) || [];

    if (requestId) {
        if (denied) {
            context.claudeService.sendPermissionResponse(requestId, false);
        } else {
            context.claudeService.sendPermissionResponse(requestId, true, false, selectedOptions);
        }
    }
};

const handleGetPermissions = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.sendPermissions();
};

const handleRemovePermission = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.permissionService.removePermission(
        message.toolName as string,
        message.command as string,
    );
    await context.sendPermissions();
};

const handleAddPermission = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.permissionService.addPermission(
        message.toolName as string,
        message.command as string,
    );
    await context.sendPermissions();
};

// ============================================================================
// MCP Handlers
// ============================================================================

const handleLoadMCPServers = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.loadMCPServers();
};

const handleSaveMCPServer = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const config = message.config as
        | {
              type?: "http" | "sse" | "stdio";
              command?: string;
              args?: string[];
              env?: Record<string, string>;
              cwd?: string;
              url?: string;
              headers?: Record<string, string>;
          }
        | undefined;
    if (!config) {
        return;
    }

    const hasCommand = typeof config.command === "string" && config.command.length > 0;
    const hasUrl = typeof config.url === "string" && config.url.length > 0;
    if (!hasCommand && !hasUrl) {
        return;
    }

    await context.mcpService.saveServer(message.name as string, config);
    // Regenerate filtered config and clear process pools
    await context.mcpService.getFilteredConfigPath();
    context.claudeService.clearProcessPools();
    await context.loadMCPServers();
};

const handleDeleteMCPServer = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.mcpService.deleteServer(message.name as string);
    // Regenerate filtered config to ensure deleted server is removed from enabled list
    await context.mcpService.getFilteredConfigPath();
    // Clear process pools to force creation of new processes with updated MCP config
    context.claudeService.clearProcessPools();
    await context.loadMCPServers();
};

const handleToggleMCPServer = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const serverId = message.name as string | undefined;
    const enabled = message.enabled as boolean | undefined;
    if (serverId === undefined || enabled === undefined) {
        return;
    }
    await context.mcpService.updateServer(serverId, { enabled });
    // Regenerate filtered config to ensure disabled servers are excluded
    await context.mcpService.getFilteredConfigPath();
    // Clear process pools to force creation of new processes with updated MCP config
    context.claudeService.clearProcessPools();
    await context.loadMCPServers();
};

// ============================================================================
// Skills Handlers
// ============================================================================

const handleLoadSkills = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.loadSkills();
};

const handleUploadSkill = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const fileName = message.fileName as string | undefined;
    const fileData = message.fileData as string | undefined;

    if (!fileName || !fileData) {
        context.postMessage({
            type: "skillError",
            error: "Invalid upload request: missing file data",
        });
        return;
    }

    try {
        const skill = await context.uploadSkill(fileName, fileData);
        context.postMessage({
            type: "skillUploaded",
            skill,
        });
        await context.loadSkills();
    } catch (error) {
        context.postMessage({
            type: "skillError",
            error: error instanceof Error ? error.message : "Failed to upload skill",
        });
    }
};

const handleToggleSkill = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const id = message.id as string | undefined;
    const enabled = message.enabled as boolean | undefined;

    if (id === undefined || enabled === undefined) {
        return;
    }

    try {
        const skill = await context.toggleSkill(id, enabled);
        context.postMessage({
            type: "skillToggled",
            id,
            enabled,
            skill,
        });
    } catch (error) {
        context.postMessage({
            type: "skillError",
            error: error instanceof Error ? error.message : "Failed to toggle skill",
            id,
        });
    }
};

const handleDeleteSkill = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const id = message.id as string | undefined;

    if (!id) {
        return;
    }

    try {
        await context.deleteSkill(id);
        context.postMessage({
            type: "skillDeleted",
            id,
        });
    } catch (error) {
        context.postMessage({
            type: "skillError",
            error: error instanceof Error ? error.message : "Failed to delete skill",
            id,
        });
    }
};

const handleGetSkillContent = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const id = message.id as string | undefined;

    if (!id) {
        return;
    }

    try {
        const content = await context.getSkillContent(id);
        context.postMessage({
            type: "skillContentLoaded",
            content,
        });
    } catch (error) {
        context.postMessage({
            type: "skillError",
            error: error instanceof Error ? error.message : "Failed to load skill content",
            id,
        });
    }
};

const handleUpdateSkill = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const { id, name, description, content } = message as unknown as {
        id: string;
        name: string;
        description: string;
        content: string;
    };

    if (!id || !name || !content) {
        context.postMessage({
            type: "skillError",
            error: "Missing required fields for updating skill",
        });
        return;
    }

    try {
        const skill = await context.updateSkill(id, name, description, content);
        context.postMessage({
            type: "skillUpdated",
            skill,
        });
    } catch (error) {
        context.postMessage({
            type: "skillError",
            error: error instanceof Error ? error.message : "Failed to update skill",
            id,
        });
    }
};

const handleResetBuiltInSkills = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    try {
        await context.resetBuiltInSkills();
    } catch (error) {
        context.postMessage({
            type: "skillError",
            error: error instanceof Error ? error.message : "Failed to reset built-in skills",
        });
    }
};

const handleFetchClaudeCliSkills = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[MessageHandler] handleFetchClaudeCliSkills called");
    try {
        // Check if force refresh is requested
        const forceRefresh = (message as any).forceRefresh === true;
        if (forceRefresh) {
            console.log("[MessageHandler] Force refresh requested, clearing cache...");
            context.skillsService.clearCliSkillsCache();
        }

        console.log("[MessageHandler] Calling skillsService.fetchClaudeCliSkills()...");
        const skills = await context.skillsService.fetchClaudeCliSkills();
        console.log("[MessageHandler] fetchClaudeCliSkills returned:", skills.length, "skills");
        context.postMessage({
            type: "claudeCliSkills",
            skills,
        });
        console.log("[MessageHandler] Sent claudeCliSkills message to webview");
    } catch (error) {
        console.error("[MessageHandler] Failed to fetch Claude CLI skills:", error);
        context.postMessage({
            type: "claudeCliSkills",
            skills: [],
            error:
                error instanceof Error ? error.message : "Failed to fetch skills from Claude CLI",
        });
    }
};

// ============================================================================
// Utility Handlers
// ============================================================================

const handleCopyToClipboard = async (
    message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> => {
    await vscode.env.clipboard.writeText((message.text as string) ?? "");
};

const handleOpenExternal = async (
    message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> => {
    const url = message.url as string | undefined;
    if (url) {
        await vscode.env.openExternal(vscode.Uri.parse(url));
    }
};

const handleOpenFolder = async (
    message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> => {
    const folderPath = message.folderPath as string | undefined;
    if (folderPath) {
        await vscode.commands.executeCommand("revealFileInOS", vscode.Uri.file(folderPath));
    }
};

const handleShowInfo = (message: WebviewMessage, _context: MessageHandlerContext): void => {
    const msg = message.message as string | undefined;
    if (msg) {
        vscode.window.showInformationMessage(msg);
    }
};

const handleShowError = (message: WebviewMessage, _context: MessageHandlerContext): void => {
    const msg = message.message as string | undefined;
    if (msg) {
        vscode.window.showErrorMessage(msg);
    }
};

const handleInstallClaude = (_message: WebviewMessage, context: MessageHandlerContext): void => {
    context.postMessage({ type: "showInstallModal" });
};

const handleLogin = (_message: WebviewMessage, context: MessageHandlerContext): void => {
    context.postMessage({ type: "showLoginModal" });
};

const handleSaveInputText = (message: WebviewMessage, context: MessageHandlerContext): void => {
    context.setState({ draftMessage: (message.text as string) ?? "" });
};

const handleEnableYoloMode = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.enableYoloMode();
};

const handleGetClipboardText = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    await context.getClipboardText();
};

// const handleRefreshUsage = async (  // 禁用 API 速率限制功能
//     _message: WebviewMessage,
//     context: MessageHandlerContext,
// ): Promise<void> => {
//     await context.refreshUsage();
// };

const handleRevertFile = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const filePath = message.filePath as string | undefined;
    const oldContent = message.oldContent as string | undefined;

    if (!filePath || oldContent === undefined) {
        return;
    }

    try {
        const uri = vscode.Uri.file(filePath);
        const encoder = new TextEncoder();
        await vscode.workspace.fs.writeFile(uri, encoder.encode(oldContent));

        vscode.window.showInformationMessage(`Reverted changes to ${path.basename(filePath)}`);

        context.postMessage({
            type: "fileReverted",
            filePath,
            success: true,
        });
    } catch (error) {
        vscode.window.showErrorMessage(`Failed to revert: ${path.basename(filePath)}`);
        context.postMessage({
            type: "fileReverted",
            filePath,
            success: false,
            error: String(error),
        });
    }
};

// ============================================================================
// New Conversation API Handlers for Unified Storage
// ============================================================================

const handleLoadConversationApi = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const id = message.id as string;
    if (!id) {
        context.postMessage({ type: "conversationLoaded", conversation: null });
        return;
    }

    try {
        // Load conversation from ConversationService
        const conversationIndex = context.conversationService.getConversationIndex();
        const entry = conversationIndex.find((e) => e.filename === id);

        if (entry) {
            const conversation = context.conversationService.loadConversation(entry.filename);
            if (conversation) {
                // Convert to frontend format
                const frontendConversation = {
                    summary: {
                        id: entry.filename,
                        title: `Conversation ${entry.filename}`,
                        preview: entry.firstUserMessage.substring(0, 100),
                        createdAt: new Date(entry.startTime).getTime(),
                        updatedAt: new Date(entry.endTime).getTime(),
                        messageCount: entry.messageCount,
                        sessionId: entry.sessionId,
                    },
                    messages: conversation.messages.map((msg) => ({
                        id: msg.timestamp || Date.now().toString(),
                        role: msg.type === "userInput" ? "user" : "assistant",
                        content: msg.type === "userInput" ? msg.data : (msg.text ?? msg.data),
                        timestamp: msg.timestamp,
                    })),
                };

                context.postMessage({
                    type: "conversationLoaded",
                    conversation: frontendConversation,
                });
                return;
            }
        }

        context.postMessage({ type: "conversationLoaded", conversation: null });
    } catch (error) {
        console.error("Error loading conversation:", error);
        context.postMessage({ type: "conversationLoaded", conversation: null });
    }
};

const handleSaveConversationApi = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const messages = message.messages as any[];
    const title = message.title as string | undefined;

    try {
        // Save conversation using ConversationService
        // For now, we'll use the existing save mechanism
        // In a full implementation, this would create a new conversation

        // Create a temporary conversation ID
        const id = `temp-${Date.now()}`;

        // Add messages to current conversation
        for (const msg of messages) {
            if (msg.role === "user") {
                context.sendAndSaveMessage({ type: "userInput", data: msg.content });
            } else {
                context.sendAndSaveMessage({ type: "output", text: msg.content });
            }
        }

        context.postMessage({ type: "conversationSaved", id });
    } catch (error) {
        console.error("Error saving conversation:", error);
        context.postMessage({ type: "conversationSaved", id: null });
    }
};

const handleUpdateConversationApi = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const id = message.id as string;
    const messages = message.messages as any[];
    const title = message.title as string | undefined;

    try {
        // Update conversation using ConversationService
        // This is a simplified implementation
        context.postMessage({ type: "conversationUpdated" });
    } catch (error) {
        console.error("Error updating conversation:", error);
        context.postMessage({ type: "conversationUpdated" });
    }
};

const handleDeleteConversationApi = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const id = message.id as string;
    if (!id) return;

    try {
        // Delete conversation using ConversationService
        await context.conversationService.deleteConversation(id);
        context.postMessage({ type: "conversationDeleted" });
    } catch (error) {
        console.error("Error deleting conversation:", error);
        context.postMessage({ type: "conversationDeleted" });
    }
};

const handleGetConversationsApi = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    try {
        // Get all conversations from ConversationService
        const conversationIndex = context.conversationService.getConversationIndex();
        const summaries = conversationIndex.map((entry) => ({
            id: entry.filename,
            title: `Conversation ${entry.filename}`,
            preview: entry.firstUserMessage.substring(0, 100),
            createdAt: new Date(entry.startTime).getTime(),
            updatedAt: new Date(entry.endTime).getTime(),
            messageCount: entry.messageCount,
            sessionId: entry.sessionId,
        }));

        context.postMessage({ type: "conversationsLoaded", conversations: summaries });
    } catch (error) {
        console.error("Error getting conversations:", error);
        context.postMessage({ type: "conversationsLoaded", conversations: [] });
    }
};

const handleCreateConversationApi = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const title = message.title as string | undefined;

    try {
        // Create new conversation with fresh session
        context.claudeService.setSessionId(undefined);
        context.conversationService.clearCurrentConversation();
        const id = `new-${Date.now()}`;
        context.postMessage({ type: "conversationCreated", id });
    } catch (error) {
        console.error("Error creating conversation:", error);
        context.postMessage({ type: "conversationCreated", id: null });
    }
};

// ============================================================================
// File Mention Handlers
// ============================================================================

const handleFileMentionRequest = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const query = message.query as string | undefined;
    const files = await FileMentionService.getInstance().getFiles(query);
    context.postMessage({
        type: "fileMentionResponse",
        files,
    });
};

const handleSwitchToCannAssist = async (
    _message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> => {
    try {
        await vscode.commands.executeCommand("setContext", "cann-assist.activeGUI", "cann-assist");
        await vscode.commands.executeCommand("cann-assist.GUIView.focus");
        console.log("[MessageHandler] Switched to CANN-ASSIST view");
    } catch (error) {
        console.error("[MessageHandler] Failed to switch to CANN-ASSIST:", error);
        vscode.window.showErrorMessage("切换到 CANN-ASSIST 失败");
    }
};

const handleSwitchToClaudeGui = async (
    _message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> => {
    try {
        await vscode.commands.executeCommand("setContext", "cann-assist.activeGUI", "claude-code");
        await vscode.commands.executeCommand("claude-code-gui.chatView.focus");
        console.log("[MessageHandler] Switched to Claude Code GUI view");
    } catch (error) {
        console.error("[MessageHandler] Failed to switch to Claude Code GUI:", error);
        vscode.window.showErrorMessage("切换到 Claude Code GUI 失败");
    }
};

const handleSwitchToOpenCode = async (
    _message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> => {
    try {
        await vscode.commands.executeCommand("setContext", "cann-assist.activeGUI", "opencode");
        await vscode.commands.executeCommand("cann-assist.newSessionWithSpecificMode", "opencode");
        console.log("[MessageHandler] Switched to OpenCode view");
    } catch (error) {
        console.error("[MessageHandler] Failed to switch to OpenCode:", error);
        vscode.window.showErrorMessage("切换到 OpenCode 失败");
    }
};

const handleFileContentRequest = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const filePaths = message.filePaths as string[] | undefined;
    if (!filePaths || filePaths.length === 0) {
        context.postMessage({
            type: "fileContentResponse",
            results: [],
            error: "未提供文件路径",
        });
        return;
    }

    try {
        const results = await FileMentionService.getInstance().readFilesContent(filePaths);
        context.postMessage({
            type: "fileContentResponse",
            results,
        });
    } catch (error) {
        context.postMessage({
            type: "fileContentResponse",
            results: [],
            error: error instanceof Error ? error.message : String(error),
        });
    }
};

/**
 * Handle isProcessing state update from webview
 * This syncs the processing state to VSCode context for title bar button state
 */
const handleUpdateProcessingContext = (
    message: WebviewMessage,
    _context: MessageHandlerContext,
): void => {
    const isProcessing = message.isProcessing as boolean;
    console.log("[MessageHandler] Updating isProcessing context:", isProcessing);
    vscode.commands.executeCommand("setContext", "claude-code-gui.isProcessing", isProcessing);
};

/**
 * Handle check Claude CLI installation request
 * Executes claude --version to verify installation
 */
const handleCheckClaudeCli = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    console.log("[MessageHandler] handleCheckClaudeCli 开始执行...");
    const result = await context.claudeService.checkClaudeCliInstalled();
    console.log("[MessageHandler] Claude CLI 检测结果:", result);
    const responseMessage = {
        type: "claudeCliStatus",
        installed: result.installed,
        version: result.version,
        error: result.error,
    };
    console.log("[MessageHandler] 发送 claudeCliStatus 消息到前端:", responseMessage);
    context.postMessage(responseMessage);
};

// ============================================================================

// ============================================================================
// Handler Map
// ============================================================================

/**
 * Map of message types to their handler functions.
 * This replaces the large switch statement in PanelProvider.
 */
export const messageHandlers: MessageHandlerMap = {
    // Session handlers
    sendMessage: requireLogin(handleSendMessage),
    startSession: requireLogin(handleNewSession),
    newSession: requireLogin(handleNewSession),
    endSession: handleStopGeneration,
    stopGeneration: handleStopGeneration,
    stopRequest: handleStopGeneration,
    clearConversation: requireLogin(handleClearConversation),

    // Conversation handlers
    getConversationList: requireLogin(handleGetConversationList),
    loadConversation: requireLogin(handleLoadConversation),
    deleteConversation: handleDeleteConversation,
    renameConversation: handleRenameConversation,

    // New conversation API handlers for unified storage
    loadConversationApi: handleLoadConversationApi,
    saveConversationApi: handleSaveConversationApi,
    updateConversationApi: handleUpdateConversationApi,
    deleteConversationApi: handleDeleteConversationApi,
    getConversationsApi: handleGetConversationsApi,
    createConversationApi: handleCreateConversationApi,

    // Settings handlers
    getSettings: handleGetSettings,
    requestState: handleRequestState,
    saveState: handleSaveState,
    saveSettings: handleSaveSettings,
    updateSettings: handleSaveSettings,
    selectModel: handleSelectModel,

    // File handlers
    openFile: handleOpenFile,
    openDiff: handleOpenDiff,
    openMarkdownPreview: handleOpenMarkdownPreview,
    fileMentionRequest: handleFileMentionRequest,
    fileContentRequest: handleFileContentRequest,

    // View switching
    switchToCannAssist: handleSwitchToCannAssist,
    switchToClaudeGui: handleSwitchToClaudeGui,
    switchToOpenCode: handleSwitchToOpenCode,

    // Permission handlers
    permissionResponse: handlePermissionResponse,
    questionResponse: handleQuestionResponse,
    getPermissions: handleGetPermissions,
    removePermission: handleRemovePermission,
    addPermission: handleAddPermission,

    // MCP handlers
    loadMCPServers: handleLoadMCPServers,
    saveMCPServer: handleSaveMCPServer,
    deleteMCPServer: handleDeleteMCPServer,
    toggleMCPServer: handleToggleMCPServer,

    // Skills handlers
    loadSkills: handleLoadSkills,
    uploadSkill: handleUploadSkill,
    toggleSkill: handleToggleSkill,
    deleteSkill: handleDeleteSkill,
    getSkillContent: handleGetSkillContent,
    updateSkill: handleUpdateSkill,
    resetBuiltInSkills: handleResetBuiltInSkills,
    fetchClaudeCliSkills: handleFetchClaudeCliSkills,

    // Utility handlers
    copyToClipboard: handleCopyToClipboard,
    openExternal: handleOpenExternal,
    openFolder: handleOpenFolder,
    showInfo: handleShowInfo,
    showError: handleShowError,
    installClaude: handleInstallClaude,
    login: handleLogin,
    saveInputText: handleSaveInputText,
    enableYoloMode: handleEnableYoloMode,
    getClipboardText: handleGetClipboardText,
    // refreshUsage: handleRefreshUsage,  // 禁用 API 速率限制功能
    revertFile: handleRevertFile,

    // State sync handlers
    updateProcessingContext: handleUpdateProcessingContext,
    checkClaudeCli: handleCheckClaudeCli,

    // OpenCode handlers
    ...opencodeMessageHandlers,
};

/**
 * Handle a webview message using the handler map.
 * Returns true if the message was handled, false otherwise.
 */
export function handleWebviewMessage(
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<boolean> {
    const handler = messageHandlers[message.type];
    if (handler) {
        const result = handler(message, context);
        if (result instanceof Promise) {
            return result.then(() => true);
        }
        return Promise.resolve(true);
    }
    console.log("Unknown message type:", message.type);
    return Promise.resolve(false);
}
