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
import { MarketplaceService } from "../../services/MarketplaceService";
import { MCPService } from "../../services/MCPService";
import { OpenCodeBuiltInSkillsService } from "../../services/OpenCodeBuiltInSkillsService";
import { OpenCodeConfigService } from "../../services/OpenCodeConfigService";
import { OpenCodeService } from "../../services/OpenCodeService";
import { PermissionService } from "../../services/PermissionService";
import { SkillConfig, SkillContent, SkillsService } from "../../services/SkillsService";
// import { UsageService } from "../../services/UsageService";  // 禁用 API 速率限制功能
import type { WorkspaceRouter } from "../../services/WorkspaceRouter";
import type { WorkspaceManager } from "../../services/workspace-manager";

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
    openCodeBuiltInSkillsService?: OpenCodeBuiltInSkillsService;
    skillsService: SkillsService;
    marketplaceService: MarketplaceService;
    // usageService?: UsageService;  // 禁用 API 速率限制功能

    // Phase 2: 多工作区路由
    workspaceManager: WorkspaceManager;
    workspaceRouter: WorkspaceRouter;

    // Phase 4: per-session 服务路由（SkillsService/MarketplaceService 为有状态服务，
    // 多 workspace 下不能复用单例，需通过 sessionId 路由到正确的 workspace 实例）
    getSkillsServiceForSession: (sessionId: string) => SkillsService | null;
    getMarketplaceServiceForSession: (sessionId: string) => MarketplaceService | null;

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
    return (async (message: WebviewMessage, context: MessageHandlerContext) => {
        const isLoggedIn = await context.claudeService.checkCannbotLoginStatus();
        if (!isLoggedIn) {
            console.log("[RequireLogin] User not logged in, redirecting to login page");
            
            // 跳转到登录页面
            await vscode.commands.executeCommand("workbench.view.extension.cannbot");
            await vscode.commands.executeCommand("workbench.action.closeActiveEditor");
            
            // 发送消息到webview，触发登录页面跳转
            context.postMessage({
                type: "navigateTo",
                path: "/login"
            });
            
            vscode.window.showInformationMessage("请先登录 CANNBot 才能使用此功能");
            return;
        }
        return handler(message, context);
    }) as MessageHandler;
}