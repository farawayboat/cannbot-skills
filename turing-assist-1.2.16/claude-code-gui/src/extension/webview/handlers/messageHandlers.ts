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

const handleSendMessage = requireLogin(async (
    message: WebviewMessage,
    context: MessageHandlerContext,
) => {
    const text = (message.message ?? message.text) as string | undefined;
    if (!text) {
        console.log("[MessageHandler] Empty message, returning");
        return;
    }
    // Phase 2: 优先通过 WorkspaceManager 获取工作目录
    const entries = context.workspaceManager.getAllEntries();
    const cwd = entries.length > 0 ? entries[0].directory : (vscode.workspace.workspaceFolders?.[0]?.uri.fsPath ?? process.cwd());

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
    context.postMessage({ type: "setProcessing", isProcessing: true, sessionId: context.claudeService.sessionId });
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
});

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
    // Save the conversation before stopping (so interrupted conversations are preserved)
    try {
        await context.saveConversation();
    } catch (err) {
    }
    await context.claudeService.stopProcess();

    // Clear processing state to update frontend UI
    context.postMessage({ type: "setProcessing", isProcessing: false, sessionId: context.claudeService.sessionId });
    context.postMessage({ type: "loading", message: "" });
    context.postMessage({ type: "clearLoading" });

    // Persist and update state for window focus recovery
    await context.extensionContext.workspaceState.update("claude.webviewState", {
        isProcessing: false,
    });
    context.setState({ isProcessing: false });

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

const handleSwitchToCannbot = async (
    _message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> => {
    try {
        await vscode.commands.executeCommand("setContext", "cannbot.activeGUI", "cannbot");
        await vscode.commands.executeCommand("cannbot.GUIView.focus");
        console.log("[MessageHandler] Switched to CANNBot view");
    } catch (error) {
        console.error("[MessageHandler] Failed to switch to CANNBot:", error);
        vscode.window.showErrorMessage("切换到 CANNBot 失败");
    }
};

const handleSwitchToClaudeGui = async (
    _message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> => {
    try {
        await vscode.commands.executeCommand("setContext", "cannbot.activeGUI", "claude-code");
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
        await vscode.commands.executeCommand("setContext", "cannbot.activeGUI", "opencode");
        await vscode.commands.executeCommand("cannbot.newSessionWithSpecificMode", "opencode");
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
// Marketplace Handlers
// ============================================================================

const handleGetMarketplace = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    try {
        const index = await context.marketplaceService.loadIndex();
        context.postMessage({ type: "marketplaceLoaded", index });
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        console.warn("[MessageHandler] getMarketplace failed:", error);
        // Keep the legacy `marketplaceLoaded {index:null}` for stores still
        // driving Loading/Empty off it, AND push a structured error event for
        // the 5-state UI to show retry-able failure.
        context.postMessage({ type: "marketplaceLoaded", index: null, error });
        context.postMessage({
            type: "marketplaceError",
            code: classifyMarketplaceError(err),
            message: error,
        });
    }
};

function classifyMarketplaceError(err: unknown): "NOT_FOUND" | "PARSE_ERROR" | "IO_ERROR" | "UNKNOWN" {
    const msg = err instanceof Error ? err.message : String(err);
    if (/not found/i.test(msg)) {
        return "NOT_FOUND";
    }
    if (err instanceof SyntaxError || /JSON/i.test(msg)) {
        return "PARSE_ERROR";
    }
    if (/ENOENT|EACCES|EISDIR|EPERM|EIO/.test(msg)) {
        return "IO_ERROR";
    }
    return "UNKNOWN";
}

const handleRetryMarketplace = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    // Invalidate caches and re-load. The service's public API doesn't expose
    // a reload() — re-using loadIndex after the watcher's invalidate() hook is
    // the intended flow, but here the trigger is an explicit user action so
    // we call reloadIndex() which forces a fresh disk read.
    try {
        const svc = context.marketplaceService as unknown as { reloadIndex?: () => Promise<unknown> };
        const index = typeof svc.reloadIndex === "function"
            ? await svc.reloadIndex()
            : await context.marketplaceService.loadIndex();
        context.postMessage({ type: "marketplaceLoaded", index });
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        console.warn("[MessageHandler] retryMarketplace failed:", error);
        context.postMessage({ type: "marketplaceLoaded", index: null, error });
        context.postMessage({
            type: "marketplaceError",
            code: classifyMarketplaceError(err),
            message: error,
        });
    }
};

const handleGetTeamDetail = async (
    message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> => {
    const teamName = message.teamName as string | undefined;
    if (!teamName) {
        _context.postMessage({
            type: "teamDetailLoaded",
            teamName: null,
            detail: null,
            error: "teamName is required",
        });
        return;
    }
    try {
        // 缓存不存在时自动下载 team zip，避免详情页空
        const isCached = await vscode.commands.executeCommand<boolean>("cannbot.package.isCached", teamName);
        if (!isCached) {
            console.log(`[MessageHandler] team "${teamName}" 未缓存，自动下载...`);
            await vscode.commands.executeCommand("cannbot.package.ensure", teamName);
        }
        const detail = await vscode.commands.executeCommand<any>("cannbot.package.getTeamDetail", teamName);
        _context.postMessage({ type: "teamDetailLoaded", teamName, detail });
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        _context.postMessage({ type: "teamDetailLoaded", teamName, detail: null, error });
    }
};

const handleGetSkillForm = async (
    message: WebviewMessage,
    _context: MessageHandlerContext,
): Promise<void> => {
    const skillName = message.skillName as string | undefined;
    console.log(`[handleGetSkillForm] received, skillName="${skillName}"`);
    if (!skillName) {
        _context.postMessage({
            type: "skillFormLoaded",
            skillName: null,
            form: null,
            error: "skillName is required",
        });
        return;
    }
    try {
        // 使用 PackageManager.getSkillForm 命令
        const form = await vscode.commands.executeCommand<any>("cannbot.package.getSkillForm", skillName);
        console.log(`[handleGetSkillForm] result for "${skillName}": ${form ? `form(title="${form.title}")` : "null"}`);
        _context.postMessage({ type: "skillFormLoaded", skillName, form });
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        console.error(`[handleGetSkillForm] ERROR for "${skillName}":`, error);
        _context.postMessage({ type: "skillFormLoaded", skillName, form: null, error });
    }
};

const handleGetSkillMeta = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const requestId = (message.requestId as string | undefined) ?? "";
    const skillName = message.skillName as string | undefined;
    if (!skillName) {
        context.postMessage({
            type: "skillMeta",
            requestId,
            skillName: null,
            data: null,
            error: "skillName is required",
        });
        return;
    }
    try {
        const data = await context.marketplaceService.getSkillMeta(skillName);
        context.postMessage({ type: "skillMeta", requestId, skillName, data });
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        console.warn("[MessageHandler] getSkillMeta failed:", error);
        context.postMessage({ type: "skillMeta", requestId, skillName, data: null, error });
    }
};

const handlePickDirectory = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const requestId = (message.requestId as string | undefined) ?? "";
    const options = (message.options as Record<string, unknown> | undefined) ?? {};
    try {
        const paths = await context.marketplaceService.pickDirectory({
            candidates: options.candidates === true,
            glob: Array.isArray(options.glob) ? (options.glob as string[]) : undefined,
            maxDepth: typeof options.maxDepth === "number" ? options.maxDepth : undefined,
            title: typeof options.title === "string" ? options.title : undefined,
            defaultUri: typeof options.defaultUri === "string" ? options.defaultUri : undefined,
        });
        context.postMessage({ type: "directoryPicked", requestId, paths });
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        context.postMessage({ type: "directoryPicked", requestId, paths: [], error });
    }
};

const handleValidatePath = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const targetPath = message.path as string | undefined;
    const checks = (message.checks as Record<string, unknown> | undefined) ?? {};

    if (!targetPath) {
        context.postMessage({
            type: "pathValidated",
            path: targetPath ?? "",
            ok: false,
            failures: { notExist: true },
        });
        return;
    }

    const normalizedChecks = {
        mustExist: checks.mustExist === true,
        shouldBeDirectory: checks.shouldBeDirectory === true,
        shouldContain: Array.isArray(checks.shouldContain)
            ? (checks.shouldContain as unknown[]).filter(
                  (x): x is string => typeof x === "string" && x.length > 0,
              )
            : undefined,
    };

    try {
        const result = await context.marketplaceService.validatePath(
            targetPath,
            normalizedChecks,
        );
        context.postMessage({
            type: "pathValidated",
            path: targetPath,
            ok: result.ok,
            failures: result.failures,
        });
    } catch (err) {
        // Defensive: validatePath swallows its own fs errors; surface anything else
        // without breaking the form.
        const error = err instanceof Error ? err.message : String(err);
        console.warn("[MessageHandler] validatePath failed:", error);
        context.postMessage({
            type: "pathValidated",
            path: targetPath,
            ok: false,
            error,
        });
    }
};

// ============================================================================
// Team / Skill action handlers (Phase 3)
// ============================================================================

const LAST_SESSION_KEY = "cannbot:lastSession";
const LAST_SKILL_KEY = "cannbot:lastSkill";

/**
 * Merge index metadata (displayName/icon) onto a persisted record when we can.
 * Errors are swallowed: persistence must not fail the user action.
 */
async function resolveTeamMeta(
    context: MessageHandlerContext,
    teamName: string,
): Promise<{ displayName?: string; icon?: string; totalSteps?: number }> {
    try {
        const index = await context.marketplaceService.loadIndex();
        const plugin = index?.plugins?.find((p) => p.name === teamName);
        let totalSteps: number | undefined;
        try {
            const detail = await context.marketplaceService.getTeamDetail(teamName);
            const steps = detail?.workflow?.steps;
            if (Array.isArray(steps)) {
                totalSteps = steps.length;
            }
        } catch {
            // 非关键：拿不到 detail 就不带 totalSteps
        }
        return {
            displayName: plugin?.displayName,
            icon: plugin?.icon,
            totalSteps,
        };
    } catch {
        return {};
    }
}

async function resolveSkillMeta(
    context: MessageHandlerContext,
    skillName: string,
): Promise<{ title?: string; icon?: string }> {
    try {
        const index = await context.marketplaceService.loadIndex();
        const skill = index?.skills?.find((s) => s.name === skillName);
        return { title: skill?.title, icon: skill?.icon };
    } catch {
        return {};
    }
}

const handleStartTeam = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const teamStartMs = Date.now();
    const teamName = message.teamName as string | undefined;
    const claimedWs = (message.workspaceUri ?? message.directory) as string | undefined;
    const fallbackDir = context.workspaceManager.getAllEntries()[0]?.directory
        ?? vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
    const directory = claimedWs
        ? (context.workspaceManager.getEntryForWorkspace(String(claimedWs))?.directory ?? fallbackDir)
        : fallbackDir;
    const description = message.description as string | undefined;

    if (!teamName) {
        context.postMessage({ type: "teamStarted", ok: false, error: "缺少 teamName" });
        return;
    }
    if (!directory) {
        context.postMessage({
            type: "teamStarted",
            ok: false,
            teamName,
            error: "未指定目录且无工作区",
        });
        return;
    }

    try {
        const callStartMs = Date.now();
        const { sessionId, teamDir } = await context.openCodeService.startTeam({
            teamName,
            directory,
            description,
        });
        const afterStartMs = Date.now();

        // R4.5 M3-6：createSession（startTeam 内部调用）已写入正确的 SessionBinding，
        // sessionDirectory = _teamWorkspaceDir（agent 实际工作目录）。
        // 此处不重复 setBinding，避免用父工作区 directory 覆盖正确值。
        // 只设 activeSessionId + 推送 sessionBindingChanged 给前端。
        try {
            const store = context.openCodeService.sessionBindings;
            if (!store.loaded) store.loadFromGlobalState();
            await store.setActiveSessionId(sessionId);
        } catch (bindErr) {
            console.warn("[MessageHandler] startTeam: setActiveSessionId 失败（非致命）:", bindErr);
        }

        // R4.5 M3-6：向前端回推 sessionBindingChanged（teamName/versionChannel/sessionDirectory
        // 同步到前端 session Map，teamModeState 派生自动更新）。
        // sessionDirectory 从 binding store 读取（createSession 已写入正确值），不用 directory。
        const binding = context.openCodeService.sessionBindings.getBinding(sessionId);
        context.postMessage({
            type: "sessionBindingChanged",
            sessionId,
            teamName,
            versionChannel: "stable",
            sessionDirectory: binding?.sessionDirectory || directory,
        });

        // 持久化 lastSession + 推给 webview
        const meta = await resolveTeamMeta(context, teamName);
        const displayName = meta.displayName;
        const totalSteps = meta.totalSteps;
        const initialStep = totalSteps && totalSteps > 0 ? 1 : undefined;
        const record = {
            teamName,
            teamDisplayName: displayName,
            teamIcon: meta.icon,
            directory,
            description,
            startedAt: Date.now(),
            sessionId,
            step: initialStep,
            totalSteps,
        };
        try {
            await context.extensionContext.workspaceState.update(LAST_SESSION_KEY, record);
        } catch (persistErr) {
            console.warn("[MessageHandler] 持久化 lastSession 失败（忽略）:", persistErr);
        }

        // 1) 成功结果 — 给 frontend 订阅 teamStarted 用，扁平字段（与 frontend store 对齐）
        context.postMessage({
            type: "teamStarted",
            ok: true,
            sessionId,
            mode: "team",
            teamName,
            displayName,
            teamDir,
            step: initialStep,
            totalSteps,
            lastSession: record,
            initialPrompt: description || undefined, // P3: 前端可显示为第一条用户消息
        });
        // 2) 只读模式通知 — 用 nested team envelope（与 frontend activeExecutionStore 对齐）
        context.postMessage({
            type: "activeModeChanged",
            mode: "team",
            team: {
                teamName,
                displayName,
                step: initialStep,
                totalSteps,
            },
            teamDir,
        });
        const totalMs = Date.now() - teamStartMs;
    } catch (err) {
        const totalMs = Date.now() - teamStartMs;
        const error = err instanceof Error ? err.message : String(err);
        context.postMessage({ type: "teamStarted", ok: false, teamName, error });
    }
};

// V2: 打开 Team 工作区目录
const handleOpenTeamFolder = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const teamName = message.teamName as string;
    if (!teamName) return;
    const dir = context.workspaceManager.getAllEntries()[0]?.directory
        ?? vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
    if (!dir) return;
    const teamDir = path.join(dir, ".cannbot", "teams", teamName);
    const uri = vscode.Uri.file(teamDir);
    await vscode.commands.executeCommand("revealFileInOS", uri);
};

// V2: 编辑 Agent（在 VS Code 中打开 .md 文件）
const handleEditAgent = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const teamName = message.teamName as string;
    const agentName = message.agentName as string;
    if (!teamName || !agentName) return;
    const dir = context.workspaceManager.getAllEntries()[0]?.directory
        ?? vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
    if (!dir) return;
    const agentPath = path.join(dir, ".cannbot", "teams", teamName, ".opencode", "agents", `${agentName}.md`);
    const uri = vscode.Uri.file(agentPath);
    const doc = await vscode.workspace.openTextDocument(uri);
    await vscode.window.showTextDocument(doc);
};

// V2: 恢复单个 Agent 到原始版本
const handleRestoreAgent = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const agentName = message.agentName as string;
    if (!agentName) return;
    try {
        await context.openCodeService.restoreAgent(agentName);
        context.postMessage({ type: "agentRestored", agentName });
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        context.postMessage({ type: "agentRestored", agentName, error });
    }
};

const handleInvokeSkill = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const skillName = message.skillName as string | undefined;
    const args = (message.args as Record<string, unknown> | undefined) ?? {};

    if (!skillName) {
        context.postMessage({ type: "skillInvoked", ok: false, error: "缺少 skillName" });
        return;
    }

    try {
        const { sessionId } = await context.openCodeService.invokeSkill({ skillName, args, forceNewSession: false });

        const meta = await resolveSkillMeta(context, skillName);
        const record = {
            skillName,
            skillTitle: meta.title,
            skillIcon: meta.icon,
            args,
            invokedAt: Date.now(),
            sessionId,
        };
        try {
            await context.extensionContext.workspaceState.update(LAST_SKILL_KEY, record);
        } catch (persistErr) {
            console.warn("[MessageHandler] 持久化 lastSkill 失败（忽略）:", persistErr);
        }

        context.postMessage({
            type: "skillInvoked",
            ok: true,
            sessionId,
            mode: "agent",
            skillName,
            args,
            lastSkill: record,
        });
        context.postMessage({ type: "activeModeChanged", mode: "agent" });
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        console.error("[MessageHandler] invokeSkill 失败:", error);
        context.postMessage({ type: "skillInvoked", ok: false, skillName, error });
    }
};

const handleGetActiveMode = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    try {
        const snapshot = await context.openCodeService.getActiveMode();
        if (snapshot.mode === "team" && snapshot.teamName) {
            // 带上 displayName / totalSteps（从 lastSession 或 marketplace 兜底）
            const lastSession = context.extensionContext.workspaceState.get(
                LAST_SESSION_KEY,
            ) as Record<string, unknown> | undefined;
            const lastMatches =
                lastSession && lastSession.teamName === snapshot.teamName ? lastSession : null;
            let displayName =
                (lastMatches?.teamDisplayName as string | undefined) ?? undefined;
            let totalSteps = (lastMatches?.totalSteps as number | undefined) ?? undefined;
            if (!displayName || totalSteps === undefined) {
                const meta = await resolveTeamMeta(context, snapshot.teamName);
                displayName = displayName ?? meta.displayName;
                totalSteps = totalSteps ?? meta.totalSteps;
            }
            context.postMessage({
                type: "activeModeChanged",
                mode: "team",
                team: {
                    teamName: snapshot.teamName,
                    displayName,
                    step: lastMatches?.step as number | undefined,
                    totalSteps,
                    stepLabel: lastMatches?.stepLabel as string | undefined,
                },
                teamDir: snapshot.teamDir,
            });
        } else {
            context.postMessage({ type: "activeModeChanged", mode: snapshot.mode });
        }
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        console.warn("[MessageHandler] getActiveMode 失败:", error);
        context.postMessage({ type: "activeModeChanged", mode: "agent", error });
    }
};

const handleGetLastSession = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    try {
        const lastSession = context.extensionContext.workspaceState.get(LAST_SESSION_KEY) ?? null;
        const lastSkill = context.extensionContext.workspaceState.get(LAST_SKILL_KEY) ?? null;
        context.postMessage({ type: "lastSessionLoaded", lastSession, lastSkill });
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        console.warn("[MessageHandler] getLastSession 失败:", error);
        context.postMessage({
            type: "lastSessionLoaded",
            lastSession: null,
            lastSkill: null,
            error,
        });
    }
};

const handleStopActiveTask = async (
    _message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {

    // Resolve active mode first so we know which failure shape to send back.
    let mode: "ask" | "agent" | "team" = "agent";
    try {
        const snapshot = await context.openCodeService.getActiveMode();
        mode = snapshot.mode;
    } catch (err) {
    }

    const sessionId = context.openCodeService.sessionId;
    try {
        if (sessionId) {
            // stopSession internally emits teamEnded {reason:'user-stopped'} when
            // a team is active; we still send the mode downgrade below.
            await context.openCodeService.stopSession(sessionId);
        } else {
        }
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
    }

    // Always nudge the UI back to ask. For a team, PanelProvider's teamEnded
    // bridge already pushes activeModeChanged; pushing again is idempotent.
    context.postMessage({ type: "activeModeChanged", mode: "ask" });

    // For skill mode — there's no teamEnded analog, so emit a skillInvoked failure
    // so the UI can clear any skill-in-progress tag. `skillName` unknown here —
    // leave it off; the store should clear on ok:false regardless.
    if (mode === "agent") {
        context.postMessage({ type: "skillInvoked", ok: false, error: "user-stopped" });
    } else if (mode === "team") {
        // teamEnded already dispatched by stopSession → bridge; no extra push.
        // If stopSession didn't fire (no session), synthesize one for UI parity.
        if (!sessionId) {
            context.postMessage({
                type: "teamEnded",
                ok: false,
                reason: "user-stopped",
            });
        }
    }

};

const handleClearLastSession = async (
    message: WebviewMessage,
    context: MessageHandlerContext,
): Promise<void> => {
    const scope = (message.scope as string | undefined) ?? "all";
    try {
        if (scope === "team" || scope === "all") {
            await context.extensionContext.workspaceState.update(LAST_SESSION_KEY, undefined);
        }
        if (scope === "skill" || scope === "all") {
            await context.extensionContext.workspaceState.update(LAST_SKILL_KEY, undefined);
        }
        context.postMessage({ type: "lastSessionLoaded", lastSession: null, lastSkill: null });
    } catch (err) {
        const error = err instanceof Error ? err.message : String(err);
        context.postMessage({ type: "lastSessionLoaded", error });
    }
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
    switchToCannbot: handleSwitchToCannbot,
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

    // Marketplace handlers (Team/Skill directory)
    getMarketplace: handleGetMarketplace,
    retryMarketplace: handleRetryMarketplace,
    getTeamDetail: handleGetTeamDetail,
    getSkillForm: handleGetSkillForm,
    getSkillMeta: handleGetSkillMeta,
    pickDirectory: handlePickDirectory,
    validatePath: handleValidatePath,

    // Team / Skill actions + implicit mode (Phase 3)
    startTeam: handleStartTeam,
    invokeSkill: handleInvokeSkill,
    // V2: Agent edit/restore/open folder
    openTeamFolder: handleOpenTeamFolder,
    editAgent: handleEditAgent,
    restoreAgent: handleRestoreAgent,
    getActiveMode: handleGetActiveMode,
    getLastSession: handleGetLastSession,
    clearLastSession: handleClearLastSession,
    stopActiveTask: handleStopActiveTask,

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