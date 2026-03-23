/**
 * Webview Message Handler Types
 *
 * Type definitions for webview message handling system.
 * Provides strongly-typed message handlers to replace the large switch statement.
 *
 * @module webview/handlers/types
 */

import * as vscode from "vscode";
import { ClaudeService } from "../../services/ClaudeService";
import { ConversationService } from "../../services/ConversationService";
import { MCPService } from "../../services/MCPService";
import { OpenCodeConfigService } from "../../services/OpenCodeConfigService";
import { OpenCodeService } from "../../services/OpenCodeService";
import { PermissionService } from "../../services/PermissionService";
import { SkillConfig, SkillContent, SkillsService } from "../../services/SkillsService";
// import { UsageService } from "../../services/UsageService";  // 禁用 API 速率限制功能

// ============================================================================
// Message Types
// ============================================================================

/**
 * Base webview message interface
 */
export interface WebviewMessage {
    type: string;
    [key: string]: unknown;
}

/**
 * Context provided to message handlers
 */
export interface MessageHandlerContext {
    // Services
    claudeService: ClaudeService;
    conversationService: ConversationService;
    permissionService: PermissionService;
    mcpService: MCPService;
    openCodeService: OpenCodeService;
    openCodeConfigService?: OpenCodeConfigService;
    skillsService: SkillsService;
    // usageService?: UsageService;  // 禁用 API 速率限制功能

    // Extension context
    extensionContext: vscode.ExtensionContext;

    // Methods for posting messages to webview
    postMessage: (message: unknown) => void;
    sendAndSaveMessage: (message: unknown) => void;

    // State accessors
    getState: () => PanelState;
    setState: (updates: Partial<PanelState>) => void;

    // Settings
    sendCurrentSettings: () => void;
    updateSettings: (settings: Record<string, unknown>) => Promise<void>;

    // Session management
    newSession: () => Promise<void>;
    loadConversation: (filename: string) => void;

    // Other utilities
    openFileInEditor: (
        filePath: string,
        line?: number,
        column?: number,
        preview?: boolean,
    ) => Promise<void>;
    openDiffEditor: (oldContent: string, newContent: string, filePath: string) => Promise<void>;
    openMarkdownPreview: (content: string, title?: string) => Promise<void>;
    sendConversationList: () => void;
    sendPermissions: () => Promise<void>;
    loadMCPServers: () => Promise<void>;
    enableYoloMode: () => Promise<void>;
    getClipboardText: () => Promise<void>;
    setSelectedModel: (model: string) => void;

    // Usage tracking
    // refreshUsage?: () => Promise<void>;  // 禁用 API 速率限制功能

    // Conversation saving (for saving interrupted conversations)
    saveConversation: () => Promise<void>;

    // Skills management
    loadSkills: () => Promise<void>;
    uploadSkill: (fileName: string, fileData: string) => Promise<SkillConfig>;
    toggleSkill: (id: string, enabled: boolean) => Promise<SkillConfig>;
    deleteSkill: (id: string) => Promise<void>;
    getSkillContent: (id: string) => Promise<SkillContent>;
    updateSkill: (id: string, name: string, description: string, content: string) => Promise<SkillConfig>;
    resetBuiltInSkills: () => Promise<void>;
}

/**
 * Panel state that can be accessed/modified by handlers
 */
export interface PanelState {
    totalCost: number;
    totalTokensInput: number;
    totalTokensOutput: number;
    totalCacheReadTokens: number;
    totalCacheCreationTokens: number;
    requestCount: number;
    isProcessing: boolean;
    hasOpenOutput: boolean;
    draftMessage: string;
    selectedModel: string;
    subscriptionType: string | undefined;
    accountInfoFetchedThisSession: boolean;
}

/**
 * Message handler function type
 */
export type MessageHandler = (
    message: WebviewMessage,
    context: MessageHandlerContext,
) => Promise<void> | void;

/**
 * Map of message types to their handlers
 */
export type MessageHandlerMap = Record<string, MessageHandler>;

/**
 * 登录检查装饰器
 * 在需要登录的操作前检查登录状态，如果未登录则跳转到登录页
 * @param handler 原始处理器
 * @returns 包装后的处理器
 */
export function requireLogin(handler: MessageHandler): MessageHandler {
    return async (message: WebviewMessage, context: MessageHandlerContext) => {
        const isLoggedIn = await context.claudeService.checkCannAssistLoginStatus();
        if (!isLoggedIn) {
            console.log("[RequireLogin] User not logged in, redirecting to login page");
            
            try {
                // 获取当前活动的GUI模式
                const activeGui = await vscode.commands.executeCommand("getContext", "cann-assist.activeGUI") as string | undefined;
                console.log("[RequireLogin] Current active GUI mode:", activeGui);
                
                if (activeGui && activeGui !== "cann-assist") {
                    // 如果在GUI模式下（claude-code 或 opencode），直接切换到登录模式
                    console.log("[RequireLogin] Current mode is GUI:", activeGui, ", switching to login view");
                    
                    // 显示提示信息并直接切换到登录界面
                    vscode.window.showInformationMessage("请先登录 CANNBOT 才能使用此功能");
                    vscode.commands.executeCommand("switchToCannAssist");
                    
                } else {
                    // 如果在侧边栏模式下，使用原有的逻辑
                    console.log("[RequireLogin] Current mode is sidebar, using original redirect logic");
                    await vscode.commands.executeCommand("workbench.view.extension.cann-assist");
                    await vscode.commands.executeCommand("workbench.action.closeActiveEditor");
                    vscode.window.showInformationMessage("请先登录 CANNBOT 才能使用此功能");
                }
            } catch (error) {
                console.error("[RequireLogin] Error checking current mode:", error);
                // 如果检测失败，使用默认的侧边栏逻辑
                await vscode.commands.executeCommand("workbench.view.extension.cann-assist");
                await vscode.commands.executeCommand("workbench.action.closeActiveEditor");
                vscode.window.showInformationMessage("请先登录 CANNBOT 才能使用此功能");
            }
            
            return;
        }
        return handler(message, context);
    };
}