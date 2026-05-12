/* eslint-disable @typescript-eslint/no-explicit-any */
// Note: Using 'any' for message handling where types are dynamic from webview/CLI

import * as crypto from "crypto";
import * as vscode from "vscode";
import { ClaudeService } from "../services/ClaudeService";
import { ConversationMessage, ConversationService } from "../services/ConversationService";
import { MarketplaceService } from "../services/MarketplaceService";
import { MCPService } from "../services/MCPService";
import { OpenCodeBuiltInSkillsService } from "../services/OpenCodeBuiltInSkillsService";
import { OpenCodeConfigService } from "../services/OpenCodeConfigService";
import { OpenCodeService } from "../services/OpenCodeService";
import { PermissionService } from "../services/PermissionService";
import { SkillConfig, SkillContent, SkillsService } from "../services/SkillsService";
import { WorkspaceManager } from "../services/workspace-manager";
import { WorkspaceRouter } from "../services/WorkspaceRouter";
// import { UsageService } from "../services/UsageService";  // 禁用 API 速率限制功能
import type { ClaudeMessage } from "../../shared/types";
import { ClaudeMessageProcessor, type MessagePoster } from "./ClaudeMessageProcessor";
import {
    handleWebviewMessage,
    type MessageHandlerContext,
    type PanelState,
    type WebviewMessage,
} from "./handlers";
import { getHtml } from "./html";
import { SessionStateManager } from "./SessionStateManager";
import { SettingsManager } from "./SettingsManager";
import { getUserLabel } from "./utils/userLabelHelper";

/**
 * Provides the main chat panel functionality
 * Can be shown either in a webview panel (editor area) or in a sidebar webview view
 */
export class PanelProvider {
    private _panel: vscode.WebviewPanel | undefined;
    private _webview: vscode.Webview | undefined;
    private _webviewView: vscode.WebviewView | undefined;
    private _disposables: vscode.Disposable[] = []; // Panel-specific disposables
    private _globalDisposables: vscode.Disposable[] = []; // Service subscriptions that persist
    private _messageHandlerDisposable: vscode.Disposable | undefined;

    // Webview ready state tracking
    private _webviewReady: boolean = false;
    private _webviewReadyResolve: (() => void) | undefined;
    private _webviewReadyPromise: Promise<void> = new Promise((resolve) => {
        this._webviewReadyResolve = resolve;
    });

    // Target mode for webview initialization
    private _targetMode: "claude" | "opencode" | undefined = undefined;

    // OpenCode service
    private readonly _openCodeService: OpenCodeService;
    /** 暴露给 extension.ts 的 deactivate() 做同步 SIGTERM 兜底 */
    public get openCodeService(): OpenCodeService { return this._openCodeService; }
    private _openCodeConfigService: OpenCodeConfigService | undefined;
    private _openCodeBuiltInSkillsService: OpenCodeBuiltInSkillsService | undefined;
    /** team 模式切换期间标记，用于跳过 connected 事件触发的冗余 MCP 加载 */
    private _isTeamModeTransitioning = false;

    // Phase 4: Per-workspace Skills/Marketplace services（有状态，不能复用单例）
    // key: workspaceUri string
    private _skillsServices: Map<string, SkillsService> = new Map();
    private _marketplaceServices: Map<string, MarketplaceService> = new Map();
    private _marketplaceInvalidationDisposables: Map<string, vscode.Disposable> = new Map();

    // Extracted managers
    private readonly _stateManager: SessionStateManager;
    private readonly _settingsManager: SettingsManager;
    private readonly _messageProcessor: ClaudeMessageProcessor;

    // Phase 1/2: Workspace 管理
    private readonly _workspaceManager: WorkspaceManager;
    private readonly _workspaceRouter: WorkspaceRouter;

    constructor(
        private readonly _extensionUri: vscode.Uri,
        private readonly _context: vscode.ExtensionContext,
        private readonly _claudeService: ClaudeService,
        private readonly _conversationService: ConversationService,
        private readonly _permissionService: PermissionService,
        private readonly _mcpService: MCPService,
        // private readonly _usageService: UsageService,  // 禁用 API 速率限制功能
    ) {
        // Initialize OpenCode service
        // R4.5 M2：传入 context.globalState 作为 BindingMemento（§Q3 L1 权威源）
        this._openCodeService = new OpenCodeService(_context.globalState);

        // Initialize OpenCode config service (will be set up when workspace is available)
        const workspaceFolders = vscode.workspace.workspaceFolders;
        const projectRoot = workspaceFolders?.[0]?.uri?.fsPath;

        // 重要：设置 OpenCodeService 的工作目录
        // 这样服务器启动时会在正确的工作目录中运行，能够找到正确的会话数据
        if (projectRoot) {
            this._openCodeService.setCwd(projectRoot);
            console.log("[PanelProvider] 设置 OpenCodeService 工作目录:", projectRoot);
        }

        this._openCodeConfigService = new OpenCodeConfigService(_context, projectRoot);

        // Initialize OpenCode built-in skills service
        this._openCodeBuiltInSkillsService = new OpenCodeBuiltInSkillsService();

        // Setup config file watcher for real-time updates
        this._setupConfigWatcher();

        // Initialize managers
        this._stateManager = new SessionStateManager();
        this._settingsManager = new SettingsManager();

        // Load saved model preference
        const defaultModel = this._settingsManager.getDefaultModel();
        const savedModel = this._context.workspaceState.get<string>(
            "claude.selectedModel",
            defaultModel,
        );
        this._stateManager.selectedModel = savedModel === "default" ? defaultModel : savedModel;
        if (savedModel === "default") {
            this._context.workspaceState.update(
                "claude.selectedModel",
                this._stateManager.selectedModel,
            );
        }

        // Note: Removed automatic session restoration on startup
        // Application starts fresh - new session will be created on first message
        // or when user clicks "New Conversation"
        // Session restoration only happens when explicitly loading a conversation

        // Load cached subscription type
        this._stateManager.subscriptionType =
            this._context.globalState.get("claude.subscriptionType");

        // Initialize message processor
        const messagePoster: MessagePoster = {
            postMessage: (msg) => this._postMessage(msg),
            sendAndSaveMessage: (msg) => this._sendAndSaveMessage(msg),
        };

        this._messageProcessor = new ClaudeMessageProcessor(this._stateManager, messagePoster, {
            onSubscriptionTypeReceived: (subscriptionType) => {
                this._stateManager.subscriptionType = subscriptionType;
                this._context.globalState.update("claude.subscriptionType", subscriptionType);
            },
            onProcessingComplete: (result) => {
                // Always use our managed session ID, not the one from Claude CLI
                const sessionId = this._claudeService.sessionId;
                if (sessionId) {
                    this._conversationService.saveCurrentConversation({
                        sessionId,
                        totalCost: this._stateManager.totalCost,
                        totalTokens: {
                            input: this._stateManager.totalTokensInput,
                            output: this._stateManager.totalTokensOutput,
                        },
                    });
                    // Save sessionId to workspaceState
                    this._context.workspaceState.update("claude.currentSessionId", sessionId);
                    console.log("[PanelProvider] Saved conversation with sessionId:", sessionId);
                    console.log(
                        "[PanelProvider] Persisted sessionId to workspaceState:",
                        sessionId,
                    );
                } else {
                    console.warn(
                        "[PanelProvider] Could not save conversation: no sessionId available",
                    );
                }
            },
        });

        // Phase 1: Initialize WorkspaceManager
        this._workspaceManager = new WorkspaceManager(_context, _context.globalState);

        // Phase 2: Initialize WorkspaceRouter
        this._workspaceRouter = new WorkspaceRouter(this._workspaceManager);

        // Phase 1: 注册当前 workspace folders
        this._workspaceManager.initialize().catch((err) => {
            console.error("[PanelProvider] WorkspaceManager 初始化失败:", err);
        });

        // Inject workspaceUri resolver into OpenCodeService
        this._openCodeService.setWorkspaceUriResolver((directory: string) => {
            const folders = vscode.workspace.workspaceFolders;
            if (!folders) return null;
            const folder = WorkspaceManager.matchWorkspace(directory, folders);
            const result = folder?.uri.toString() ?? null;
            return result;
        });

        // Phase 1: 绑定 SessionBindingStore 迁移
        this._migrateBindingsForWorkspace().catch((err) => {
            console.error("[PanelProvider] SessionBinding 迁移失败:", err);
        });

        // Set up Claude service event handlers
        this._setupClaudeServiceHandlers();

        // Set up OpenCode service event handlers
        this._setupOpenCodeServiceHandlers();

        // Set up Usage service event handlers
        // this._setupUsageServiceHandlers();  // 禁用 API 速率限制功能
    }

    /**
     * Set up event handlers for OpenCode service
     */
    private _setupOpenCodeServiceHandlers(): void {
        // 监听 OpenCode 消息事件
        this._openCodeService.on("messageDelta", (data: any) => {
            // 后端防线：如果该 session 已被停止（abort 无效），不再转发到 webview
            if (data.sessionId && this._openCodeService.isSessionStopped(data.sessionId)) {
                return;
            }
            const workspaceUri = this._getWorkspaceUriForSession(data.sessionId);
            this._postMessage({
                type: "opencode.messageDelta",
                sessionId: data.sessionId,
                workspaceUri,
                data: data.data,
            });
        });

        this._openCodeService.on("messageComplete", (data: any) => {
            // 后端防线：已停止 session 的 messageComplete 也不转发
            if (data.sessionId && this._openCodeService.isSessionStopped(data.sessionId)) {
                return;
            }
            const workspaceUri = this._getWorkspaceUriForSession(data.sessionId);
            this._postMessage({
                type: "opencode.messageComplete",
                sessionId: data.sessionId,
                workspaceUri,
                data: data.data,
            });
        });

        this._openCodeService.on("sessionStatusChanged", (sessionInfo: any) => {
            const workspaceUri = this._getWorkspaceUriForSession(sessionInfo?.sessionId);
            this._postMessage({
                type: "opencode.sessionStatusChanged",
                sessionInfo,
                workspaceUri,
            });

            // OpenCode 模式下会话可并行运行，不禁用标题栏按钮
            // Claude Code 旧模式的 isProcessing 概念不适用
        });

        this._openCodeService.on("permissionRequested", (data: any) => {
            console.log("[PanelProvider] OpenCode permissionRequested:", data);
            // data 结构: { sessionId, data: PermissionRequest }
            // PermissionRequest (SDK v2): {
            //   id, sessionID, permission (权限类型名称),
            //   patterns, metadata (包含 tool, command, path 等),
            //   always, tool (工具调用引用 {messageID, callID})
            // }
            const permission = data.data;
            this._postMessage({
                type: "opencode.permissionRequested",
                sessionId: data.sessionId,
                workspaceUri: this._getWorkspaceUriForSession(data.sessionId),
                permission: {
                    id: permission?.id,
                    sessionID: permission?.sessionID || data.sessionId,
                    requestID: permission?.id, // SDK 使用 id 作为 requestID
                    // 权限类型名称（如 "bash", "edit", "todowrite"）
                    permission: permission?.permission,
                    // 工具调用引用（用于响应时定位）
                    tool: permission?.tool,
                    // metadata 中包含详细信息
                    metadata: permission?.metadata,
                    // 兼容旧字段（部分信息可能在 metadata 中）
                    path: permission?.path || permission?.metadata?.path,
                    command: permission?.command || permission?.metadata?.command,
                    message: permission?.message || permission?.metadata?.message,
                    suggestions: permission?.suggestions || permission?.metadata?.suggestions,
                },
            });
        });

        this._openCodeService.on("permissionReplied", (data: any) => {
            console.log("[PanelProvider] OpenCode permissionReplied:", data);
            // data 结构: { sessionId, data: { requestID, reply } }
            this._postMessage({
                type: "opencode.permissionReplied",
                sessionId: data.sessionId,
                workspaceUri: this._getWorkspaceUriForSession(data.sessionId),
                requestID: data.data?.requestID,
                reply: data.data?.reply,
            });
        });

        this._openCodeService.on("questionAsked", (data: any) => {
            console.log("[PanelProvider] OpenCode questionAsked:", data);
            this._postMessage({
                type: "opencode.questionAsked",
                sessionId: data.sessionId,
                workspaceUri: this._getWorkspaceUriForSession(data.sessionId),
                data: data.data,
            });
        });

        this._openCodeService.on("questionReplied", (data: any) => {
            console.log("[PanelProvider] OpenCode questionReplied:", data);
            // data 结构: { sessionId, data: { requestID, answers } }
            this._postMessage({
                type: "opencode.questionReplied",
                sessionId: data.sessionId,
                workspaceUri: this._getWorkspaceUriForSession(data.sessionId),
                requestID: data.data?.requestID,
            });
        });

        this._openCodeService.on("questionRejected", (data: any) => {
            console.log("[PanelProvider] OpenCode questionRejected:", data);
            // data 结构: { sessionId, data: { requestID } }
            this._postMessage({
                type: "opencode.questionRejected",
                sessionId: data.sessionId,
                workspaceUri: this._getWorkspaceUriForSession(data.sessionId),
                requestID: data.data?.requestID,
            });
        });

        // 监听服务器连接成功事件
        this._openCodeService.on("serverConnected", (data: any) => {
            console.log("[PanelProvider] OpenCode serverConnected:", data);
            this._postMessage({
                type: "opencode.serverConnected",
                data: data,
            });
        });

        // 监听会话创建事件（SSE session.created）
        this._openCodeService.on("sessionCreated", (sessionInfo: any) => {
            const workspaceUri = this._getWorkspaceUriForSession(sessionInfo?.sessionId);
            console.log("[PanelProvider] OpenCode sessionCreated (SSE):", sessionInfo);
            this._postMessage({
                type: "opencode.sessionCreatedFromSSE",
                session: {
                    id: sessionInfo.sessionId,
                    title: sessionInfo.title || "OpenCode Chat",
                    directory: sessionInfo.directory || "",
                    status: sessionInfo.status,
                    isFork: sessionInfo.isFork || false,
                    parentID: sessionInfo.parentID,
                    time: {
                        created: sessionInfo.createdAt,
                        updated: sessionInfo.updatedAt,
                    },
                },
                workspaceUri,
            });
        });

        // 监听会话删除事件
        this._openCodeService.on("sessionDeleted", (data: any) => {
            const workspaceUri = this._getWorkspaceUriForSession(data.sessionId);
            console.log("[PanelProvider] OpenCode sessionDeleted:", data);
            this._postMessage({
                type: "opencode.sessionDeleted",
                sessionId: data.sessionId,
                workspaceUri,
                data: data.data,
            });
        });

        // 监听消息移除事件
        this._openCodeService.on("messageRemoved", (data: any) => {
            const workspaceUri = this._getWorkspaceUriForSession(data.sessionId);
            console.log("[PanelProvider] OpenCode messageRemoved:", data);
            this._postMessage({
                type: "opencode.messageRemoved",
                sessionId: data.sessionId,
                workspaceUri,
                messageID: data.data?.messageID,
            });
        });

        // 监听消息部分移除事件
        this._openCodeService.on("messagePartRemoved", (data: any) => {
            const workspaceUri = this._getWorkspaceUriForSession(data.sessionId);
            console.log("[PanelProvider] OpenCode messagePartRemoved:", data);
            this._postMessage({
                type: "opencode.messagePartRemoved",
                sessionId: data.sessionId,
                workspaceUri,
                messageID: data.data?.messageID,
                partID: data.data?.partID,
            });
        });

        // 监听待办事项更新事件
        this._openCodeService.on("todoUpdated", (data: any) => {
            const workspaceUri = this._getWorkspaceUriForSession(data.sessionId);
            console.log("[PanelProvider] OpenCode todoUpdated:", data);
            this._postMessage({
                type: "opencode.todoUpdated",
                sessionId: data.sessionId,
                workspaceUri,
                data: data.data,
            });
        });

        this._openCodeService.on("sessionIdle", (data: any) => {
            const workspaceUri = this._getWorkspaceUriForSession(data.sessionId);
            console.log("[PanelProvider] OpenCode sessionIdle:", data);
            this._postMessage({
                type: "opencode.sessionIdle",
                sessionId: data.sessionId,
                workspaceUri,
                reason: data.reason,
                message: data.message,
            });
        });

        // 监听 session diff 事件（参考 palot 项目）
        this._openCodeService.on("sessionDiff", (data: any) => {
            const workspaceUri = this._getWorkspaceUriForSession(data.sessionId);
            console.log(
                "[PanelProvider] OpenCode sessionDiff:",
                data.sessionId,
                "diffs:",
                data.diffs?.length,
            );
            this._postMessage({
                type: "opencode.sessionDiff",
                sessionId: data.sessionId,
                workspaceUri,
                diffs: data.diffs,
            });
        });

        // 监听 OpenCode 错误事件
        this._openCodeService.on("error", (error: any) => {
            console.log("[PanelProvider] OpenCode error:", error);
            const errorMessage = this._formatErrorMessage(error);
            this._postMessage({
                type: "opencode.error",
                error: errorMessage,
            });
        });

        // 监听工具执行超时事件
        this._openCodeService.on("toolTimeout", (data: any) => {
            const workspaceUri = this._getWorkspaceUriForSession(data.sessionId);
            console.log("[PanelProvider] OpenCode toolTimeout:", data);
            this._postMessage({
                type: "opencode.toolTimeout",
                sessionId: data.sessionId,
                workspaceUri,
                toolName: data.toolName,
                callID: data.callID,
                elapsed: data.elapsed,
            });
        });

        // 监听连接状态变化
        this._openCodeService.on("connectionStatusChanged", (status: any) => {
            console.log("[PanelProvider] OpenCode connectionStatusChanged:", status);
            this._postMessage({
                type: "opencode.connectionStatusChanged",
                status,
            });
        });

        // 监听 MCP 状态变化（包括工具列表更新）
        this._openCodeService.on("mcpStatus", (data: any) => {
            console.log("[PanelProvider] OpenCode mcpStatus:", data);
            const message: Record<string, unknown> = {
                type: "opencode.mcpStatus",
                // 兼容新旧格式：新格式 {status, tools}，旧格式直接是 status
                status: data.status || data,
            };
            // 如果有工具数据，一并转发
            if (data.tools) {
                message.tools = data.tools;
            }
            this._postMessage(message);
        });

        // 监听 MCP OAuth 浏览器打开失败事件
        this._openCodeService.on("mcpBrowserOpenFailed", (data: any) => {
            console.log("[PanelProvider] OpenCode mcpBrowserOpenFailed:", data);
            this._postMessage({
                type: "opencode.mcpBrowserOpenFailed",
                mcpName: data.mcpName,
                url: data.url,
                message: data.message,
            });
        });

        // 监听项目更新事件
        this._openCodeService.on("projectUpdated", (data: any) => {
            console.log("[PanelProvider] OpenCode projectUpdated:", data);
            this._postMessage({
                type: "opencode.projectUpdated",
                data,
            });
        });

        // 监听全局销毁事件
        this._openCodeService.on("globalDisposed", () => {
            console.log("[PanelProvider] OpenCode globalDisposed");
            this._postMessage({
                type: "opencode.globalDisposed",
            });
        });

        // 监听服务器实例销毁事件
        this._openCodeService.on("serverInstanceDisposed", (data: any) => {
            console.log("[PanelProvider] OpenCode serverInstanceDisposed:", data);
            this._postMessage({
                type: "opencode.serverInstanceDisposed",
                directory: data.directory,
            });
        });

        // 监听 Team 模式服务器重启事件（enter/exit team 后触发）
        this._openCodeService.on("teamModeServerRestarted", (data: any) => {
            console.log("[PanelProvider] OpenCode teamModeServerRestarted:", data);
            this._isTeamModeTransitioning = true;
            this._postMessage({
                type: "opencode.teamModeServerRestarted",
            });
        });

        // Phase 5: Team 生命周期 — 进度 / 结束
        this._openCodeService.on("teamProgress", (data: any) => {
            this._postMessage({
                type: "teamProgress",
                teamName: data?.teamName,
                step: data?.step,
                totalSteps: data?.totalSteps,
                stepLabel: data?.stepLabel,
                source: data?.source,
            });

            // Also persist step into lastSession so "继续上次" survives reload
            if (data?.teamName) {
                try {
                    const rec = this._context.workspaceState.get<Record<string, unknown>>(
                        "cannbot:lastSession",
                    );
                    if (rec && rec.teamName === data.teamName) {
                        const updated = {
                            ...rec,
                            step: data.step ?? rec.step,
                            totalSteps: data.totalSteps ?? rec.totalSteps,
                            stepLabel: data.stepLabel ?? rec.stepLabel,
                        };
                        this._context.workspaceState.update("cannbot:lastSession", updated);
                    }
                } catch (err) {
                    console.warn("[PanelProvider] teamProgress lastSession 持久化失败（忽略）:", err);
                }
            }
        });

        this._openCodeService.on("teamEnded", (data: any) => {
            this._postMessage({
                type: "teamEnded",
                teamName: data?.teamName,
                ok: !!data?.ok,
                reason: data?.reason,
                error: data?.error,
            });
            // 回落到 ask 模式（只读，无 running task）
            this._postMessage({ type: "activeModeChanged", mode: "ask" });
        });

        // 监听 Team 模式就绪事件（API 确认后发射，包含最新的 agents/config/vcs/skills/providers 数据）
        this._openCodeService.on("teamModeReady", (data: any) => {
            console.log("[PanelProvider] OpenCode teamModeReady:", data);
            this._isTeamModeTransitioning = false;
            this._postMessage({
                type: "opencode.teamModeReady",
                agents: data?.agents || [],
                config: data?.config || null,
                vcs: data?.vcs || null,
                skills: data?.skills || [],
                providers: data?.providers || null,
            });
            // team 切换完成后加载 MCP（此时只触发一次）
            this._autoLoadAndConnectMcpServers();
        });

        // 监听连接成功
        this._openCodeService.on("connected", (data: any) => {
            console.log("[PanelProvider] OpenCode connected:", data);
            this._postMessage({
                type: "opencode.connected",
                url: data.url,
            });

            // Phase 3: 连接成功后推送 workspace 列表到前端
            this._postMessage({
                type: "opencode.workspaceListUpdated",
                workspaces: vscode.workspace.workspaceFolders?.map((f) => ({
                    uri: f.uri.toString(),
                    name: f.name,
                    fsPath: f.uri.fsPath,
                })) ?? [],
            });

            // OpenCode 连接成功后，自动加载 MCP 配置并连接 MCP 服务器
            // 避免在 team 切换期间重复加载（teamModeReady 会触发一次）
            if (!this._isTeamModeTransitioning) {
                this._autoLoadAndConnectMcpServers();
            }
        });
    }

    /**
     * 自动加载 MCP 配置并连接 MCP 服务器
     * 在 OpenCode 服务器连接成功后立即调用，提前完成 MCP 连接
     *
     * Phase 4 说明: MCP 配置通过 OpenCodeConfigService 管理，其 projectRoot
     * 由 handler 层通过 setProjectRoot() 设置。此方法使用当前配置的 projectRoot
     * 加载 MCP，单 workspace 场景下行为不变。多 workspace 下 MCP 配置的
     * per-workspace 管理需要在 handler 层确保 projectRoot 正确设置。
     */
    private async _autoLoadAndConnectMcpServers(): Promise<void> {
        if (!this._openCodeConfigService || !this._openCodeService) {
            console.log("[PanelProvider] 服务未初始化，跳过自动连接 MCP");
            return;
        }

        if (this._openCodeService.connectionStatus !== "connected") {
            console.log("[PanelProvider] OpenCode 服务未连接，跳过自动连接 MCP");
            return;
        }

        console.log("[PanelProvider] 自动加载 MCP 配置并连接服务器...");

        try {
            // 初始化项目配置（清理无效配置，将内置 MCP 写入全局配置）
            await this._openCodeConfigService.initializeProjectConfig();

            // 加载配置
            const result = await this._openCodeConfigService.loadConfigs();

            if (!result.merged.mcp || Object.keys(result.merged.mcp).length === 0) {
                console.log("[PanelProvider] 没有 MCP 配置，跳过连接");
                return;
            }

            console.log("[PanelProvider] 发现 MCP 配置:", Object.keys(result.merged.mcp));

            // 发送配置到前端（让前端知道有哪些 MCP 服务器）
            this._postMessage({
                type: "opencode.mcpConfigLoaded",
                config: result,
            });

            // 连接已启用的 MCP 服务器
            for (const [name, serverConfig] of Object.entries(result.merged.mcp)) {
                const config = serverConfig as {
                    type: "local" | "remote";
                    enabled?: boolean;
                    command?: string[];
                    environment?: Record<string, string>;
                    url?: string;
                    headers?: Record<string, string>;
                };

                // 只连接已启用的服务器
                if (config.enabled !== false) {
                    try {
                        console.log(`[PanelProvider] 自动连接 MCP 服务器: ${name}`);
                        await this._openCodeService.addMcpServer(name, config);
                        await this._openCodeService.connectMcpServer(name);
                        console.log(`[PanelProvider] MCP 服务器 ${name} 连接命令已发送`);
                    } catch (error) {
                        console.error(`[PanelProvider] 连接 MCP 服务器 ${name} 失败:`, error);
                    }
                }
            }

            // 【关键修复】连接命令完成后，获取真实状态（而不是硬编码 "connected"）
            try {
                const realStatus = await this._openCodeService.getMcpStatus();
                console.log("[PanelProvider] 自动连接 MCP 真实状态:", realStatus);

                // 同时获取工具列表
                let toolsByServer: Record<string, string[]> = {};
                try {
                    const toolIds = await this._openCodeService.getMcpToolIds();
                    // 按服务器分组工具 ID (格式: serverName__toolName)
                    for (const toolId of toolIds) {
                        const sep = toolId.indexOf("__");
                        if (sep > 0) {
                            const serverName = toolId.substring(0, sep);
                            if (!toolsByServer[serverName]) {
                                toolsByServer[serverName] = [];
                            }
                            toolsByServer[serverName].push(toolId);
                        }
                    }
                    console.log("[PanelProvider] 工具按服务器分组:", toolsByServer);
                } catch (toolError) {
                    console.warn("[PanelProvider] 获取工具 ID 失败:", toolError);
                }

                if (Object.keys(realStatus || {}).length > 0) {
                    this._postMessage({
                        type: "opencode.mcpStatus",
                        status: realStatus,
                        tools: toolsByServer,
                    });
                }
            } catch (statusError) {
                console.error("[PanelProvider] 获取 MCP 真实状态失败:", statusError);
            }
        } catch (error) {
            console.error("[PanelProvider] 自动加载 MCP 配置失败:", error);
        }
    }

    /**
     * Set up event handlers for Claude service
     */
    private _setupClaudeServiceHandlers(): void {
        this._claudeService.onMessage((message: ClaudeMessage) => {
            console.log("[PanelProvider] Received Claude message:", message.type);
            void this._messageProcessor.processMessage(message);
        });

        this._claudeService.onProcessEnd(() => {
            this._stateManager.isProcessing = false;
            this._messageProcessor.finalizeAndClear();
            this._postMessage({ type: "clearLoading" });
            this._postMessage({ type: "setProcessing", isProcessing: false });

            // Show completion notification if enabled
            this._showCompletionNotification();

            // Refresh usage data since API was called (rate limits may have changed)
            // this._usageService.onClaudeSessionEnd();  // 禁用 API 速率限制功能
        });

        this._claudeService.onError((error) => {
            this._stateManager.isProcessing = false;
            this._messageProcessor.finalizeAndClear();
            this._postMessage({ type: "clearLoading" });
            this._postMessage({ type: "setProcessing", isProcessing: false });

            if (error.includes("ENOENT") || error.includes("command not found")) {
                this._postMessage({ type: "showInstallModal" });
            } else {
                this._postMessage({ type: "error", message: error });
            }
        });

        this._claudeService.onPermissionRequest(async (request) => {
            console.log(`[PanelProvider] Permission request received: ${request.toolName}`, {
                requestId: request.requestId,
                input: request.input,
            });

            // Check if YOLO mode is enabled
            const isYoloMode = this._settingsManager.isYoloModeEnabled();
            console.log(`[PanelProvider] YOLO mode enabled: ${isYoloMode}`);

            // YOLO mode: auto-approve all permissions except AskUserQuestion
            if (isYoloMode && request.toolName !== "AskUserQuestion") {
                console.log(`[PanelProvider] YOLO mode - auto-approving ${request.toolName}`);
                this._claudeService.sendPermissionResponse(request.requestId, true, false);
                return;
            }

            // AskUserQuestion: always show dialog to user (even in YOLO mode)
            if (request.toolName === "AskUserQuestion") {
                console.log(`[PanelProvider] AskUserQuestion - showing dialog to user`);
                // Fall through to show the question dialog
            } else {
                // Non-YOLO mode: check if the tool is pre-approved
                const isPreApproved = await this._permissionService.isToolPreApproved(
                    request.toolName,
                    request.input,
                );

                console.log(`[PanelProvider] Pre-approved check result: ${isPreApproved}`);

                if (isPreApproved) {
                    console.log(
                        `[PanelProvider] Tool ${request.toolName} is pre-approved, auto-approving`,
                    );
                    // Auto-approve the request without showing dialog
                    this._claudeService.sendPermissionResponse(request.requestId, true, false);
                    return;
                }
            }

            // Show permission notification
            this._showPermissionNotification(request.toolName);

            const toolUseId = request.toolUseId || request.requestId;
            this._sendAndSaveMessage({
                type: "permissionRequest",
                data: request,
                requestId: request.requestId,
                toolUseId,
                toolName: request.toolName,
                input: request.input,
                description: request.description,
                suggestions: request.suggestions,
                decisionReason: request.decisionReason,
                blockedPath: request.blockedPath,
            });
        });
    }

    /**
     * Set up event handlers for Usage service
     * NOTE: These are global subscriptions that persist even when panel is closed
     * DISABLED: API rate limit feature temporarily disabled
     */
    // private _setupUsageServiceHandlers(): void {  // 禁用 API 速率限制功能
    //     console.log("[PanelProvider] Setting up usage service handlers...");

    //     // Subscribe to usage updates (global - persists across panel open/close)
    //     const updateSubscription = this._usageService.onUsageUpdate((data) => {
    //         console.log("[PanelProvider] ✅ Received usage update from UsageService!");
    //         console.log("[PanelProvider] Usage data:", JSON.stringify(data, null, 2));
    //         console.log("[PanelProvider] Has panel:", !!this._panel);
    //         console.log("[PanelProvider] Has webview:", !!this._webview);
    //         this._postMessage({
    //             type: "usageData",
    //             data,
    //         });
    //     });
    //     this._globalDisposables.push(updateSubscription);

    //     // Subscribe to usage errors (global - persists across panel open/close)
    //     const errorSubscription = this._usageService.onError((errorMessage) => {
    //         console.log("[PanelProvider] ⚠️ Received usage error:", errorMessage);
    //         this._postMessage({
    //             type: "usageError",
    //             error: errorMessage,
    //         });
    //     });
    //     this._globalDisposables.push(errorSubscription);

    //     console.log("[PanelProvider] Usage service handlers set up successfully");
    // }

    // private _sendUsageData(): void {  // 禁用 API 速率限制功能
    //     const usageData = this._usageService.currentUsage;
    //     if (usageData) {
    //         this._postMessage({
    //             type: "usageData",
    //             data: usageData,
    //         });
    //     }
    // }

    // private async _refreshUsage(): Promise<void> {  // 禁用 API 速率限制功能
    //     console.log("[PanelProvider] Refreshing usage data...");
    //     try {
    //         await this._usageService.fetchUsageData();
    //         this._sendUsageData();
    //     } catch (error) {
    //         console.error("[PanelProvider] Failed to refresh usage:", error);
    //     }
    // }
    /**
     * Show the panel in the editor area
     */
    public show(column: vscode.ViewColumn | vscode.Uri = vscode.ViewColumn.Two): void {
        const actualColumn = column instanceof vscode.Uri ? vscode.ViewColumn.Two : column;

        // Close sidebar if it's open
        this._closeSidebar();

        if (this._panel) {
            this._panel.reveal(actualColumn);
            return;
        }

        this._panel = vscode.window.createWebviewPanel(
            "claudeCodeGui",
            "Claude Code GUI",
            actualColumn,
            {
                enableScripts: true,
                retainContextWhenHidden: true,
                localResourceRoots: [this._extensionUri],
            },
        );

        // Set icon for the webview tab
        const iconPath = vscode.Uri.joinPath(this._extensionUri, "icon-bubble.png");
        this._panel.iconPath = iconPath;

        this._panel.webview.html = this._getHtmlForWebview();

        this._panel.onDidDispose(() => this.dispose(), null, this._disposables);

        // Send latest usage data when panel becomes visible
        // this._panel.onDidChangeViewState(  // 禁用 API 速率限制功能
        //     (e) => {
        //         if (e.webviewPanel.visible) {
        //             console.log("[PanelProvider] Panel became visible, sending latest usage data");
        //             this._sendUsageData();
        //         }
        //     },
        //     null,
        //     this._disposables,
        // );

        this._setupWebviewMessageHandler(this._panel.webview);

        // Resume session from latest conversation
        this._initializeWebview();
    }

    /**
     * Show the panel in sidebar view
     */
    public showInSidebar(): void {
        // 尝试通过命令激活侧边栏视图
        try {
            vscode.commands.executeCommand("workbench.view.extension.cannbot", true);
            vscode.commands.executeCommand("claude-code-gui.focusSidebar");
        } catch (error) {
            console.warn("[PanelProvider] 侧边栏视图激活失败，尝试创建面板", error);
            this.show(vscode.ViewColumn.Beside);
        }
    }

    /**
     * Hide the panel
     */
    public hidePanel(): void {
        if (this._panel) {
            this._panel.dispose();
            this._panel = undefined;
        }
    }

    /**
     * Show the chat in a sidebar webview
     */
    public showInWebview(webview: vscode.Webview, webviewView?: vscode.WebviewView): void {
        // Close main panel if it's open
        if (this._panel) {
            console.log("Closing main panel because sidebar is opening");
            this._panel.dispose();
            this._panel = undefined;
        }

        this._webview = webview;
        this._webviewView = webviewView;
        this._webview.html = this._getHtmlForWebview();

        this._setupWebviewMessageHandler(this._webview);

        // Initialize the webview
        this._initializeWebview();
    }

    /**
     * Close the main panel
     */
    public closeMainPanel(): void {
        if (this._panel) {
            this._panel.dispose();
            this._panel = undefined;
        }
    }

    /**
     * Reinitialize the webview (e.g., when sidebar becomes visible again)
     */
    public reinitializeWebview(): void {
        if (this._webview) {
            this._setupWebviewMessageHandler(this._webview);
            this._initializeWebview();
        }
    }

    /**
     * Load a specific conversation
     */
    public loadConversation(filename: string): void {
        const conversation = this._conversationService.loadConversation(filename);
        if (conversation) {
            this._claudeService.setSessionId(conversation.sessionId);
            this._claudeService.setIsNewSession(false); // Mark as resuming session

            // For loaded conversations (history), always set isProcessing to false
            // since historical conversations should not be in a processing state
            this._stateManager.isProcessing = false;
            this._stateManager.hasOpenOutput = false;

            // Send processing state update to frontend
            this._postMessage({ type: "setProcessing", isProcessing: false });
            this._postMessage({ type: "clearLoading" });

            this._postMessage({
                type: "restoreState",
                state: {
                    messages: conversation.messages,
                    sessionId: conversation.sessionId,
                    totalCost: conversation.totalCost,
                    totalTokens: conversation.totalTokens,
                    conversationId: conversation.filename,
                },
            });

            // Update local state
            this._stateManager.restoreFromConversation({
                totalCost: conversation.totalCost,
                totalTokens: conversation.totalTokens,
            });

            this._sendReadyMessage();
        }
    }

    /**
     * Start a new session
     */
    public async newSession(): Promise<void> {
        this._stateManager.isProcessing = false;
        this._stateManager.hasOpenOutput = false;
        this._postMessage({ type: "setProcessing", isProcessing: false });
        this._postMessage({ type: "clearLoading" });

        await this._claudeService.stopProcess();

        // Generate a new unique session ID for this session (UUID format for CLI compatibility)
        const newSessionId = crypto.randomUUID();

        // Set the session ID in both services and mark as new session
        this._claudeService.setSessionId(newSessionId);
        this._claudeService.setIsNewSession(true);
        this._conversationService.setCurrentSessionId(newSessionId);

        // Clean up previous session's process pool if multi-session mode is enabled
        this._claudeService.cleanupPreviousSession();

        // Clear any existing conversation data for this new session
        this._conversationService.clearCurrentConversation();

        // Clear saved session state to prevent restoration of old session
        this._context.workspaceState.update("claude.currentSessionId", undefined);
        this._context.workspaceState.update("claude.webviewState", undefined);

        // Reset counters
        this._stateManager.resetSession();

        // 通知前端清除消息列表，创建新会话视图
        this._postMessage({
            type: "restoreState",
            state: {
                messages: [],
                sessionId: newSessionId,
                isProcessing: false,
                totalCost: 0,
                totalTokens: { input: 0, output: 0 },
            },
        });

        console.log("[PanelProvider] Started new session with ID:", newSessionId);
    }

    /**
     * Handle configuration change that requires a new session
     */
    public newSessionOnConfigChange(): void {
        this._mcpService.initializeConfig();
        this.newSession();

        vscode.window.showInformationMessage(
            "WSL configuration changed. Started a new CANNBot session.",
            "OK",
        );
    }

    /**
     * Connect to OpenCode server (start server if not running)
     * This is called during extension activation to pre-start the server
     */
    public async connectOpenCode(): Promise<void> {
        try {
            // 先初始化项目配置（清理无效配置，将内置 MCP 写入全局配置）
            // 这必须在服务器启动之前完成，因为服务器启动时会读取配置文件
            if (this._openCodeConfigService) {
                console.log("[PanelProvider] 初始化 OpenCode 配置...");
                try {
                    await this._openCodeConfigService.initializeProjectConfig();
                    console.log("[PanelProvider] OpenCode 配置初始化完成");
                } catch (initError) {
                    console.warn("[PanelProvider] OpenCode 配置初始化失败（继续启动）:", initError);
                }
            }

            await this._openCodeService.connect();
            console.log("[PanelProvider] OpenCode server connected successfully during activation");
        } catch (error) {
            const errorMessage = error instanceof Error ? error.message : String(error);
            console.error("[PanelProvider] Failed to connect OpenCode server:", errorMessage);
            vscode.window.showWarningMessage(
                `OpenCode 服务启动失败: ${errorMessage}。OpenCode 功能可能不可用。`,
            );
        }
    }

    /**
     * Update the isProcessing context for VSCode title bar button state
     * This enables/disables the title bar buttons based on processing state
     */
    public updateProcessingContext(isProcessing: boolean): void {
        vscode.commands.executeCommand("setContext", "claude-code-gui.isProcessing", isProcessing);
    }

    /**
     * Get the main panel
     */
    public get panel(): vscode.WebviewPanel | undefined {
        return this._panel;
    }

    /**
     * Dispose of the panel (called when panel is closed)
     * NOTE: Does NOT dispose global service subscriptions - those persist
     */
    public dispose(): void {
        console.log("[PanelProvider] Disposing panel (keeping global subscriptions)");
        this._panel = undefined;

        if (this._messageHandlerDisposable) {
            this._messageHandlerDisposable.dispose();
            this._messageHandlerDisposable = undefined;
        }

        // Only dispose panel-specific disposables, not global subscriptions
        while (this._disposables.length) {
            const disposable = this._disposables.pop();
            if (disposable) {
                disposable.dispose();
            }
        }
    }

    /**
     * Dispose of all resources including global subscriptions
     * (called when extension is deactivated).
     *
     * 必须 async + await OpenCodeService.dispose()，否则 5 秒
     * SIGTERM→SIGKILL 逻辑根本来不及完成，会留下孤儿 server。
     */
    public async disposeAll(): Promise<void> {
        console.log("[PanelProvider] Disposing all resources including global subscriptions");
        this.dispose();

        // Dispose OpenCode service (await 以保证 server SIGTERM 流程完成)
        try {
            await this._openCodeService.dispose();
        } catch (err) {
            console.warn("[PanelProvider] openCodeService.dispose 出错:", err);
        }

        // Dispose OpenCode config service
        if (this._openCodeConfigService) {
            this._openCodeConfigService.dispose();
        }

        // Dispose Skills service (if created)
        // Note: SkillsService doesn't require explicit disposal

        // Dispose Marketplace service (per-workspace instances)
        for (const disposable of this._marketplaceInvalidationDisposables.values()) {
            disposable.dispose();
        }
        this._marketplaceInvalidationDisposables.clear();
        for (const service of this._marketplaceServices.values()) {
            service.dispose();
        }
        this._marketplaceServices.clear();

        // Dispose global subscriptions (service handlers)
        while (this._globalDisposables.length) {
            const disposable = this._globalDisposables.pop();
            if (disposable) {
                disposable.dispose();
            }
        }

        // Clear webview references
        this._webview = undefined;
        this._webviewView = undefined;
    }

    // ==================== Private Methods ====================

    /**
     * 设置配置文件监听器
     * 当配置文件变更时，自动重新加载并发送更新到前端
     */
    private _setupConfigWatcher(): void {
        if (!this._openCodeConfigService) {
            return;
        }

        // 开始监听配置文件变更
        this._openCodeConfigService.startWatching();

        // 订阅配置变更事件
        const disposable = this._openCodeConfigService.onDidChangeConfig(async (event) => {
            console.log(`[PanelProvider] 配置文件已变更 (${event.source}):`, event.path);

            try {
                // 重新加载合并后的配置
                const result = await this._openCodeConfigService!.loadConfigs();

                // 发送更新到前端，包含变更来源
                this._postMessage({
                    type: "opencode.mcpConfigLoaded",
                    config: result,
                    source: event.source, // 添加变更来源
                });

                console.log("[PanelProvider] 已发送 MCP 配置更新到前端，来源:", event.source);

                // 同步到 OpenCode 后端
                if (result.merged.mcp) {
                    await this._syncMcpServersToBackend(result.merged.mcp);
                }

                // 新增：刷新 providers（配置变更时热更新模型列表）
                if (this._openCodeService.connectionStatus === "connected") {
                    try {
                        // 检查是否有正在运行的会话，如果有则跳过 disposeAllInstances
                        // 避免中断正在进行的 AI 响应
                        if (this._openCodeService.hasRunningSession()) {
                            console.log("[PanelProvider] 有正在运行的会话，跳过 disposeAllInstances，稍后会自动刷新");
                        } else {
                            // 释放所有实例强制重新加载全局配置
                            // 注意：provider 配置通常在全局配置文件中，需要调用 global.dispose()
                            await this._openCodeService.disposeAllInstances();

                            // 重新获取 providers
                            const providers = await this._openCodeService.getProviders();

                            // 从 globalState 恢复 selectedModel
                            const savedSelectedModel = this._context.globalState.get<{
                                providerID: string;
                                modelID: string;
                                variant?: string;
                            }>("opencode.selectedModel");

                            // 发送到前端（包含 savedSelectedModel）
                            this._postMessage({
                                type: "opencode.providers",
                                providers: providers.providers,
                                defaults: providers.defaults,
                                savedSelectedModel: savedSelectedModel || null,
                            });
                            console.log("[PanelProvider] 配置变更后已刷新 providers 列表");
                        }
                    } catch (error) {
                        console.error("[PanelProvider] 刷新 providers 失败:", error);
                    }
                }
            } catch (error) {
                console.error("[PanelProvider] 处理配置变更失败:", error);
            }
        });

        this._globalDisposables.push(disposable);
    }

    /**
     * 同步 MCP 服务器到 OpenCode 后端
     */
    private async _syncMcpServersToBackend(mcpConfig: Record<string, any>): Promise<void> {
        if (!this._openCodeService || this._openCodeService.connectionStatus !== "connected") {
            console.log("[PanelProvider] OpenCode 服务未连接，跳过 MCP 同步");
            return;
        }

        console.log("[PanelProvider] 同步 MCP 服务器到后端:", Object.keys(mcpConfig));

        for (const [name, config] of Object.entries(mcpConfig)) {
            try {
                if (config && typeof config === "object") {
                    const enabled = (config as any).enabled !== false;
                    if (enabled) {
                        await this._openCodeService.addMcpServer(name, config as any);
                        console.log(`[PanelProvider] 已添加 MCP 服务器: ${name}`);
                    } else {
                        // 【修复】禁用的服务器需要断开连接
                        try {
                            console.log(`[PanelProvider] 断开禁用的 MCP 服务器: ${name}`);
                            await this._openCodeService.disconnectMcpServer(name);
                            console.log(`[PanelProvider] 已断开 MCP 服务器: ${name}`);
                        } catch (disconnectError) {
                            console.error(`[PanelProvider] 断开 MCP 服务器 ${name} 失败:`, disconnectError);
                        }
                    }
                }
            } catch (error) {
                console.error(`[PanelProvider] 添加 MCP 服务器 ${name} 失败:`, error);
            }
        }
    }

    private _closeSidebar(): void {
        if (this._webviewView) {
            vscode.commands.executeCommand("workbench.view.explorer");
        }
    }

    private _initializeWebview(): void {
        // Priority 1: Try to restore from current session state
        const restoreState = this._getRestoreState();
        if (restoreState && typeof restoreState === "object") {
            // Set sessionId from restore state if available
            if (restoreState.sessionId && typeof restoreState.sessionId === "string") {
                this._claudeService.setSessionId(restoreState.sessionId);
                this._conversationService.setCurrentSessionId(restoreState.sessionId);
                console.log(
                    "[PanelProvider] Restored sessionId from current session:",
                    restoreState.sessionId,
                );
            }
            this._postMessage({
                type: "restoreState",
                state: restoreState,
            });
            this._sendReadyMessage();
            return;
        }

        // Priority 2: Try to restore from workspaceState
        const savedSessionId = this._context.workspaceState.get<string>("claude.currentSessionId");
        if (savedSessionId) {
            this._claudeService.setSessionId(savedSessionId);
            this._conversationService.setCurrentSessionId(savedSessionId);
            console.log("[PanelProvider] Restored sessionId from workspaceState:", savedSessionId);
        }

        // Priority 3: Try to resume from latest conversation
        const latestConversation = this._conversationService.getLatestConversation();
        if (latestConversation) {
            // Only use sessionId from latest conversation if not already set from workspaceState
            if (!this._claudeService.sessionId && latestConversation.sessionId) {
                this._claudeService.setSessionId(latestConversation.sessionId);
                this._conversationService.setCurrentSessionId(latestConversation.sessionId);
                console.log(
                    "[PanelProvider] Restored sessionId from latest conversation:",
                    latestConversation.sessionId,
                );
            }
            this.loadConversation(latestConversation.filename);
        } else {
            // No session to restore, will generate new sessionId when first request is made
            console.log(
                "[PanelProvider] No existing session to restore, will generate new sessionId",
            );
            setTimeout(() => {
                this._sendReadyMessage();
            }, 100);
        }
    }

    private _getRestoreState(): Record<string, unknown> | undefined {
        const storedState = this._context.workspaceState.get("claude.webviewState");
        const currentMessages = this._conversationService.getCurrentConversation();

        if (currentMessages.length > 0) {
            const storedSessionId =
                storedState && typeof storedState === "object"
                    ? (storedState as { sessionId?: string }).sessionId
                    : undefined;
            return {
                messages: currentMessages,
                sessionId: this._claudeService.sessionId ?? storedSessionId ?? null,
                totalCost: this._stateManager.totalCost,
                totalTokens: {
                    input: this._stateManager.totalTokensInput,
                    output: this._stateManager.totalTokensOutput,
                },
                isProcessing: this._stateManager.isProcessing,
            };
        }

        if (storedState && typeof storedState === "object") {
            return storedState as Record<string, unknown>;
        }

        return undefined;
    }

    private _setupWebviewMessageHandler(webview: vscode.Webview): void {
        if (this._messageHandlerDisposable) {
            this._messageHandlerDisposable.dispose();
        }

        this._messageHandlerDisposable = webview.onDidReceiveMessage(
            (message) => this._handleWebviewMessage(message),
            null,
            this._disposables,
        );
    }

    /**
     * 格式化错误消息
     * 将 JSON 格式的错误如 {"name":"XxxError","data":{"message":"..."}} 转为 "XxxError: ..."
     * 纯格式化，不做翻译
     */
    private _formatErrorMessage(error: any): string {
        // 如果是字符串，尝试解析为 JSON
        let parsed: any = error;
        if (typeof error === "string") {
            try {
                parsed = JSON.parse(error);
            } catch {
                return error;
            }
        }

        // 提取字段
        const name = parsed?.name || "";
        const data = parsed?.data || {};
        const dataMessage = typeof data?.message === "string" ? data.message : "";
        const message = parsed?.message || dataMessage || "";

        // 有 name + message -> "Name: message"
        if (name && message) {
            return `${name}: ${message}`;
        }
        if (name) {
            return String(name);
        }
        if (message) {
            return String(message);
        }

        // 回退
        return typeof error === "string" ? error : JSON.stringify(error);
    }

    private _postMessage(message: Record<string, unknown>): void {
        const STOP_RESPONSES = new Set(["opencode.generationStopped", "opencode.sessionStopped", "setProcessing", "activeModeChanged", "teamEnded", "teamExited", "skillInvoked", "opencode.error"]);
        if (STOP_RESPONSES.has(message.type as string)) {
        }
        if (this._panel && this._panel.webview) {
            this._panel.webview.postMessage(message);
        } else if (this._webview) {
            this._webview.postMessage(message);
        } else {
        }
    }

    /**
     * Phase 3: SSE 事件携带 workspaceUri 的辅助方法。
     *
     * 通过 sessionId 查找所属 workspace entry，返回 workspaceUri。
     * 找不到时返回 null（SSE 事件可能是全局的），不 throw。
     */
    private _getWorkspaceUriForSession(sessionId: string | undefined | null): string | null {
        if (!sessionId) return null;
        const entry = this._workspaceManager.getEntryForSession(sessionId);
        return entry?.workspaceFolder.uri.toString() ?? null;
    }

    // Public method to post messages from extension
    public postMessage(message: Record<string, unknown>): void {
        this._postMessage(message);
    }

    /**
     * Wait for webview to be ready (received requestState message)
     * @param timeout Maximum time to wait in milliseconds
     */
    public async waitForWebviewReady(timeout: number = 5000): Promise<boolean> {
        if (this._webviewReady) {
            return true;
        }

        console.log("[PanelProvider] Waiting for webview to be ready...");

        const timeoutPromise = new Promise<boolean>((_, reject) => {
            setTimeout(() => {
                reject(new Error(`Webview ready timeout after ${timeout}ms`));
            }, timeout);
        });

        try {
            await Promise.race([this._webviewReadyPromise, timeoutPromise]);
            console.log("[PanelProvider] Webview is ready");
            return true;
        } catch (error) {
            console.warn("[PanelProvider] Webview ready wait failed:", error);
            return false;
        }
    }

    /**
     * Reset webview ready state (call when webview is reloaded)
     */
    public resetWebviewReadyState(): void {
        this._webviewReady = false;
        this._webviewReadyPromise = new Promise((resolve) => {
            this._webviewReadyResolve = resolve;
        });
        console.log("[PanelProvider] Webview ready state reset");
    }

    private _sendAndSaveMessage(message: ConversationMessage): void {
        console.log("[PanelProvider] _sendAndSaveMessage - type:", message.type);
        this._postMessage(message);
        this._conversationService.addMessage(message);
    }

    private async _sendUserLabel(): Promise<void> {
        try {
            const userLabel = await getUserLabel();

            if (userLabel) {
                this._postMessage({
                    type: "accountInfo",
                    account: {
                        subscriptionType: this._stateManager.subscriptionType,
                        label: userLabel,
                    },
                });
                console.log("[PanelProvider] User label sent:", userLabel);
            } else {
                console.log("[PanelProvider] No user label found");
            }
        } catch (e) {
            console.warn("[PanelProvider] Failed to get user label:", e);
        }
    }

    private _sendReadyMessage(): void {
        this._postMessage({
            type: "setProcessing",
            isProcessing: this._stateManager.isProcessing,
        });

        this._sendCurrentSettings();
        // 延迟获取用户标签，确保 cannbot 扩展已初始化
        setTimeout(() => this._sendUserLabel(), 1000);
        // this._sendUsageData();  // 禁用 API 速率限制功能

        // Sync built-in skills (async, don't block initialization)
        this._syncBuiltInSkills().catch((error) => {
            console.error("[PanelProvider] Failed to sync built-in skills on init:", error);
        });
    }

    private _sendCurrentSettings(): void {
        const settings = this._settingsManager.getCurrentSettings(this._stateManager.selectedModel);
        this._postMessage({
            type: "settingsUpdate",
            settings,
        });
    }

    private _getHtmlForWebview(): string {
        const webview = this._panel?.webview || this._webview;
        if (!webview) {
            return "<html><body>Loading...</body></html>";
        }
        return getHtml(webview, this._extensionUri, this._targetMode);
    }

    public setTargetMode(mode: "claude" | "opencode"): void {
        this._targetMode = mode;
    }

    public reloadWebviewWithMode(mode: "claude" | "opencode"): void {
        this._targetMode = mode;
        const webview = this._panel?.webview || this._webview;
        if (webview) {
            this._webviewReady = false;
            this._webviewReadyPromise = new Promise((resolve) => {
                this._webviewReadyResolve = resolve;
            });
            webview.html = this._getHtmlForWebview();
            this._setupWebviewMessageHandler(webview);
            console.log(`[PanelProvider] 已重新加载 webview，目标模式: ${mode}`);
        }
    }

    public switchToClaudeCode(): void {
        this._targetMode = "claude";
        const webview = this._panel?.webview || this._webview;
        if (webview) {
            webview.postMessage({
                type: "switchToClaudeGui",
            });
        }
    }

    private async _handleWebviewMessage(message: WebviewMessage): Promise<void> {
        // P0 调试：记录所有到达扩展的 webview 消息
        const msgType = (message as Record<string, unknown>).type;
        const msgSessionId = (message as Record<string, unknown>).sessionId;
        if (msgType && (typeof msgType === "string") && msgType.startsWith("opencode.")) {
            console.log("[PanelProvider] 收到 webview 消息:", msgType,
                "sessionId:", typeof msgSessionId === "string" ? (msgSessionId as string).slice(0, 16) : "无");
        }
        // Mark webview as ready when it requests state
        if (message.type === "requestState" && !this._webviewReady) {
            this._webviewReady = true;
            if (this._webviewReadyResolve) {
                this._webviewReadyResolve();
            }
            console.log("[PanelProvider] Webview marked as ready");
        }

        // 终止类消息：记录入口
        const STOP_TYPES = new Set(["stopGeneration", "endSession", "stopRequest", "stopActiveTask", "opencode.stopSession", "opencode.stopGeneration", "exitTeam"]);
        if (STOP_TYPES.has(message.type)) {
        }

        // Phase 2 (H-01): 安全校验 — OpenCode session 操作消息必须携带 sessionId
        const SESSION_REQUIRED_TYPES = new Set([
            "opencode.sendMessage",
            "opencode.stopSession",
            "opencode.stopGeneration",
            "opencode.respondPermission",
            "opencode.respondQuestion",
            "opencode.answerToolQuestion",
            "opencode.getSessionMessages",
            "opencode.deleteSession",
            "opencode.clearSession",
            "opencode.renameSession",
            "opencode.getSession",
            "opencode.getSessionDiff",
            "opencode.compactSession",
            "opencode.undoSession",
            "opencode.redoSession",
            "opencode.forkSession",
            "opencode.deleteMessage",
            "opencode.deleteMessagePart",
            "switchSession",
            "abortSwitchSession",
        ]);
        if (SESSION_REQUIRED_TYPES.has(message.type)) {
            const msg = message as Record<string, unknown>;
            if (!msg.sessionId || typeof msg.sessionId !== "string" || (msg.sessionId as string).trim().length === 0) {
                this._postMessage({
                    type: "opencode.error",
                    error: `Message ${message.type} requires sessionId`,
                });
                return;
            }
        }

        // Create handler context
        const context = this._createHandlerContext();

        // Use the handler map to process the message
        const handled = await handleWebviewMessage(message, context);

        if (!handled) {
        } else {
        }
    }

    /**
     * Create handler context for message processing
     */
    private _createHandlerContext(): MessageHandlerContext {
        return {
            // Services
            claudeService: this._claudeService,
            conversationService: this._conversationService,
            permissionService: this._permissionService,
            mcpService: this._mcpService,
            openCodeService: this._openCodeService,
            openCodeConfigService: this._openCodeConfigService,
            openCodeBuiltInSkillsService: this._openCodeBuiltInSkillsService,

            // Phase 2: 多工作区路由
            workspaceManager: this._workspaceManager,
            workspaceRouter: this._workspaceRouter,

            // Phase 4: per-session SkillsService/MarketplaceService 路由
            getSkillsServiceForSession: (sessionId: string) =>
                this._getSkillsServiceForSession(sessionId),
            getMarketplaceServiceForSession: (sessionId: string) =>
                this._getMarketplaceServiceForSession(sessionId),

            // Skills/Marketplace 默认实例（单 workspace 场景下 handler 直接使用）
            skillsService: this._getDefaultSkillsService() ?? new SkillsService(process.cwd()),
            marketplaceService: this._getDefaultMarketplaceService() ?? new MarketplaceService(this._extensionUri.fsPath, undefined),

            // Extension context
            extensionContext: this._context,

            // Methods for posting messages
            postMessage: (msg: unknown) => this._postMessage(msg as Record<string, unknown>),
            sendAndSaveMessage: (msg: unknown) =>
                this._sendAndSaveMessage(msg as ConversationMessage),

            // State accessors
            getState: () => this._getState(),
            setState: (updates: Partial<PanelState>) => this._setState(updates),

            // Settings
            sendCurrentSettings: () => this._sendCurrentSettings(),
            updateSettings: (settings: Record<string, unknown>) => this._updateSettings(settings),

            // Session management
            newSession: () => this.newSession(),
            loadConversation: (filename: string) => this.loadConversation(filename),

            // Utilities
            openFileInEditor: (
                filePath: string,
                line?: number,
                column?: number,
                preview?: boolean,
            ) => this._openFileInEditor(filePath, line, column, preview),
            openDiffEditor: (oldContent: string, newContent: string, filePath: string) =>
                this._openDiffEditor(oldContent, newContent, filePath),
            openMarkdownPreview: (content: string, title?: string) =>
                this._openMarkdownPreview(content, title),
            sendConversationList: () => this._sendConversationList(),
            sendPermissions: () => this._sendPermissions(),
            loadMCPServers: () => this._loadMCPServers(),
            enableYoloMode: () => this._enableYoloMode(),
            getClipboardText: () => this._getClipboardText(),
            setSelectedModel: (model: string) => this._setSelectedModel(model),

            // Usage tracking
            // refreshUsage: () => this._refreshUsage(),  // 禁用 API 速率限制功能

            // Conversation saving (for saving interrupted conversations)
            saveConversation: () => this._saveConversation(),

            // Skills management
            loadSkills: () => this._loadSkills(),
            uploadSkill: (fileName: string, fileData: string) =>
                this._uploadSkill(fileName, fileData),
            toggleSkill: (id: string, enabled: boolean) => this._toggleSkill(id, enabled),
            deleteSkill: (id: string) => this._deleteSkill(id),
            getSkillContent: (id: string) => this._getSkillContent(id),
            updateSkill: (id: string, name: string, description: string, content: string) =>
                this._updateSkill(id, name, description, content),
            resetBuiltInSkills: () => this._resetBuiltInSkills(),
        };
    }

    /**
     * Get current panel state
     */
    private _getState(): PanelState {
        return this._stateManager.getState();
    }

    /**
     * Update panel state
     */
    private _setState(updates: Partial<PanelState>): void {
        this._stateManager.setState(updates);
    }

    private _sendConversationList(): void {
        const indexEntries = this._conversationService.getConversationIndex();
        // Map to format expected by HistoryView
        // Sort by endTime (update time) in descending order
        const sortedEntries = [...indexEntries].sort((a, b) => {
            const timeA = new Date(a.endTime || a.startTime || 0).getTime();
            const timeB = new Date(b.endTime || b.startTime || 0).getTime();
            return timeB - timeA; // Descending order (newest first)
        });

        const conversations = sortedEntries.map((entry) => ({
            filename: entry.filename,
            timestamp: entry.endTime || entry.startTime, // Use endTime as primary timestamp
            preview: entry.firstUserMessage || entry.lastUserMessage || "No preview",
            messageCount: entry.messageCount,
            sessionId: entry.sessionId,
            totalCost: entry.totalCost,
            title: entry.title,
        }));
        this._postMessage({
            type: "conversationList",
            data: conversations,
            conversations,
        });
    }

    private async _sendPermissions(): Promise<void> {
        const permissions = await this._permissionService.getPermissions();
        this._postMessage({
            type: "permissionsData",
            data: permissions,
        });
    }

    private async _loadMCPServers(): Promise<void> {
        const servers = await this._mcpService.loadServers();
        this._postMessage({
            type: "mcpServers",
            data: servers,
        });
    }

    /**
     * Save the current conversation (used for interrupted/stopped conversations)
     */
    private async _saveConversation(): Promise<void> {
        const sessionId = this._claudeService.sessionId;
        if (sessionId) {
            await this._conversationService.saveCurrentConversation({
                sessionId,
                totalCost: this._stateManager.totalCost,
                totalTokens: {
                    input: this._stateManager.totalTokensInput,
                    output: this._stateManager.totalTokensOutput,
                },
            });
            console.log(
                "[PanelProvider] Saved interrupted conversation with sessionId:",
                sessionId,
            );
        } else {
            console.warn("[PanelProvider] Could not save conversation: no sessionId available");
        }
    }

    private async _updateSettings(settings: Record<string, unknown>): Promise<void> {
        // Handle model selection separately (needs state update)
        if (typeof settings.selectedModel === "string") {
            this._setSelectedModel(settings.selectedModel);
        }

        // Check if YOLO mode is being enabled
        const wasYoloEnabled = this._settingsManager.isYoloModeEnabled();
        const willBeYoloEnabled = settings.yoloMode === true;

        await this._settingsManager.updateSettings(settings);
        this._sendCurrentSettings();

        // If YOLO mode was just enabled, auto-approve pending permission requests
        if (!wasYoloEnabled && willBeYoloEnabled) {
            console.log(
                "[PanelProvider] YOLO mode enabled via settings, auto-approving pending requests",
            );
            this._claudeService.autoApproveAllPendingRequests();
        }
    }

    private _setSelectedModel(model: string): void {
        this._stateManager.selectedModel = model;
        this._context.workspaceState.update("claude.selectedModel", model);
        this._postMessage({
            type: "settingsUpdate",
            settings: { selectedModel: model },
        });
    }

    private async _openFileInEditor(
        filePath: string,
        line?: number,
        column?: number,
        preview?: boolean,
    ): Promise<void> {
        try {
            const document = await vscode.workspace.openTextDocument(filePath);
            const editor = await vscode.window.showTextDocument(document, {
                viewColumn: vscode.ViewColumn.One,
                preview: preview ?? true,
            });

            if (typeof line === "number" && line > 0) {
                const col = typeof column === "number" && column > 0 ? column : 1;
                const position = new vscode.Position(line - 1, col - 1);
                editor.selection = new vscode.Selection(position, position);
                editor.revealRange(new vscode.Range(position, position));
            }
        } catch (error) {
            vscode.window.showErrorMessage(`Failed to open file: ${filePath}`);
        }
    }

    private async _openDiffEditor(
        oldContent: string,
        newContent: string,
        filePath: string,
    ): Promise<void> {
        try {
            const { storeDiffContent } = await import("../extension");

            const timestamp = Date.now();
            const oldUri = vscode.Uri.parse(`claude-diff:${filePath}.old.${timestamp}`);
            const newUri = vscode.Uri.parse(`claude-diff:${filePath}.new.${timestamp}`);

            storeDiffContent(oldUri.path, oldContent);
            storeDiffContent(newUri.path, newContent);

            await vscode.commands.executeCommand(
                "vscode.diff",
                oldUri,
                newUri,
                `Changes: ${filePath}`,
            );
        } catch (error) {
            console.error("Error opening diff editor:", error);
        }
    }

    private async _openMarkdownPreview(content: string, title?: string): Promise<void> {
        try {
            if (!content) {
                return;
            }

            const doc = await vscode.workspace.openTextDocument({
                content,
                language: "markdown",
            });

            await vscode.window.showTextDocument(doc, {
                viewColumn: vscode.ViewColumn.Beside,
                preview: true,
                preserveFocus: true,
            });

            await vscode.commands.executeCommand("markdown.showPreviewToSide", doc.uri);

            if (title) {
                console.log("[PanelProvider] Opened markdown preview:", title);
            }
        } catch (error) {
            console.error("Error opening markdown preview:", error);
        }
    }

    private async _enableYoloMode(): Promise<void> {
        await this._settingsManager.enableYoloMode();
        this._sendCurrentSettings();

        // Auto-approve any pending permission requests
        this._claudeService.autoApproveAllPendingRequests();

        vscode.window.showInformationMessage("AUTO模式已启用！所有权限将被自动批准。", "OK");
    }

    private async _getClipboardText(): Promise<void> {
        try {
            const text = await vscode.env.clipboard.readText();
            this._postMessage({
                type: "clipboardText",
                data: text,
            });
        } catch (error) {
            console.error("Failed to read clipboard:", error);
            this._postMessage({
                type: "clipboardText",
                data: "",
            });
        }
    }

    // ==================== Skills Management Methods ====================

    /**
     * Phase 4: 获取或创建指定 workspace 的 SkillsService 实例。
     *
     * SkillsService 是有状态服务（持有 workspaceRoot/skillsDir 等路径），
     * 多 workspace 下不能复用单例，必须 per-workspace 实例。
     *
     * 单 workspace 场景：传入 `workspaceFolders[0]` 的 URI，向后兼容。
     */
    private _getSkillsServiceForWorkspace(workspaceUri: string): SkillsService | null {
        const existing = this._skillsServices.get(workspaceUri);
        if (existing) {
            return existing;
        }

        const folder = vscode.workspace.workspaceFolders?.find(
            (f) => f.uri.toString() === workspaceUri,
        );
        if (!folder) {
            return null;
        }

        const service = new SkillsService(folder.uri.fsPath);
        this._skillsServices.set(workspaceUri, service);
        return service;
    }

    /**
     * Phase 4: 获取或创建指定 workspace 的 MarketplaceService 实例。
     *
     * MarketplaceService 虽然有缓存但 workspaceRoot 影响 fallback 路径解析
     *（`.cannbot-skills/` 和 workspace 内快照），因此也按 workspace 隔离。
     */
    private _getMarketplaceServiceForWorkspace(workspaceUri: string): MarketplaceService | null {
        const existing = this._marketplaceServices.get(workspaceUri);
        if (existing) {
            return existing;
        }

        const folder = vscode.workspace.workspaceFolders?.find(
            (f) => f.uri.toString() === workspaceUri,
        );
        const workspaceRoot = folder?.uri.fsPath;

        const service = new MarketplaceService(this._extensionUri.fsPath, workspaceRoot);
        this._marketplaceServices.set(workspaceUri, service);

        // 注册失效监听
        const disposable = service.onInvalidated(() => {
            this._postMessage({ type: "marketplaceInvalidated" });
        });
        this._marketplaceInvalidationDisposables.set(workspaceUri, disposable);
        return service;
    }

    /**
     * 获取默认 workspace 的 SkillsService（单 workspace 场景下的向后兼容）。
     * 多 workspace 场景下应使用 `_getSkillsServiceForWorkspace(uri)`。
     */
    private _getDefaultSkillsService(): SkillsService | null {
        const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
        if (!workspaceFolder) {
            return null;
        }
        return this._getSkillsServiceForWorkspace(workspaceFolder.uri.toString());
    }

    /**
     * 获取默认 workspace 的 MarketplaceService（单 workspace 场景下的向后兼容）。
     */
    private _getDefaultMarketplaceService(): MarketplaceService | null {
        const workspaceFolder = vscode.workspace.workspaceFolders?.[0];
        const workspaceRoot = workspaceFolder?.uri.fsPath;
        // MarketplaceService 允许 workspaceRoot 为 undefined（fallback 到 bundled）
        const uri = workspaceFolder?.uri.toString() || "__no_workspace__";
        return this._getMarketplaceServiceForWorkspace(uri);
    }

    /**
     * Phase 4: 通过 sessionId 路由到正确的 SkillsService。
     *
     * 用于 MessageHandlerContext.getSkillsServiceForSession(sessionId)。
     * 单 workspace 场景下回退到默认实例。
     */
    private _getSkillsServiceForSession(sessionId: string): SkillsService | null {
        const entry = this._workspaceManager.getEntryForSession(sessionId);
        if (entry) {
            const uri = entry.workspaceFolder.uri.toString();
            const service = this._getSkillsServiceForWorkspace(uri);
            if (service) return service;
        }
        // 单 workspace 回退
        return this._getDefaultSkillsService();
    }

    /**
     * Phase 4: 通过 sessionId 路由到正确的 MarketplaceService。
     *
     * 用于 MessageHandlerContext.getMarketplaceServiceForSession(sessionId)。
     * 单 workspace 场景下回退到默认实例。
     */
    private _getMarketplaceServiceForSession(sessionId: string): MarketplaceService | null {
        const entry = this._workspaceManager.getEntryForSession(sessionId);
        if (entry) {
            const uri = entry.workspaceFolder.uri.toString();
            const service = this._getMarketplaceServiceForWorkspace(uri);
            if (service) return service;
        }
        // 单 workspace 回退
        return this._getDefaultMarketplaceService();
    }

    /**
     * Sync built-in skills (called on webview initialization)
     */
    private async _syncBuiltInSkills(): Promise<void> {
        // Claude Code 模式：下载到 .claude/skills/
        const skillsService = this._getDefaultSkillsService();
        if (skillsService) {
            try {
                const skills = await skillsService.syncBuiltInSkills();
                if (skills.length > 0) {
                    console.log(`[PanelProvider] Synced ${skills.length} Claude Code built-in skill(s)`);
                    await this._loadSkills();
                }
            } catch (error) {
                console.error("[PanelProvider] Failed to sync Claude Code skills:", error);
            }
        }
        // OpenCode 模式：下载到 ~/.config/opencode/skills/
        if (this._openCodeBuiltInSkillsService) {
            try {
                const result = await this._openCodeBuiltInSkillsService.syncBuiltInSkills();
                if (result.skills.length > 0) {
                    console.log(`[PanelProvider] Synced ${result.skills.length} OpenCode built-in skill(s)`);
                }
                if (result.error) {
                    console.warn("[PanelProvider] OpenCode built-in skills sync warning:", result.error);
                }
            } catch (error) {
                console.error("[PanelProvider] Failed to sync OpenCode skills:", error);
            }
        }
    }

    /**
     * Load all skills and send to webview
     */
    private async _loadSkills(): Promise<void> {
        const skillsService = this._getDefaultSkillsService();
        if (!skillsService) {
            this._postMessage({ type: "skillsData", skills: [] });
            return;
        }
        const skills = await skillsService.loadSkills();
        this._postMessage({
            type: "skillsData",
            skills,
        });
    }

    /**
     * Upload a new skill from a .zip file
     */
    private async _uploadSkill(fileName: string, fileData: string): Promise<SkillConfig> {
        const skillsService = this._getDefaultSkillsService();
        if (!skillsService) throw new Error("No workspace available");
        const skill = await skillsService.uploadSkill(fileName, fileData);
        // Reload skills list after upload
        await this._loadSkills();
        return skill;
    }

    /**
     * Toggle a skill's enabled state
     */
    private async _toggleSkill(id: string, enabled: boolean): Promise<SkillConfig> {
        const skillsService = this._getDefaultSkillsService();
        if (!skillsService) throw new Error("No workspace available");
        const skill = await skillsService.toggleSkill(id, enabled);
        // Send updated skills list
        await this._loadSkills();
        return skill;
    }

    /**
     * Delete a skill
     */
    private async _deleteSkill(id: string): Promise<void> {
        const skillsService = this._getDefaultSkillsService();
        if (!skillsService) throw new Error("No workspace available");
        await skillsService.deleteSkill(id);
        // Reload skills list after deletion
        await this._loadSkills();
    }

    /**
     * Get content of a skill
     */
    private async _getSkillContent(id: string): Promise<SkillContent> {
        const skillsService = this._getDefaultSkillsService();
        if (!skillsService) throw new Error("No workspace available");
        return await skillsService.getSkillContent(id);
    }

    /**
     * Update a skill's metadata and content
     */
    private async _updateSkill(
        id: string,
        name: string,
        description: string,
        content: string,
    ): Promise<SkillConfig> {
        const skillsService = this._getDefaultSkillsService();
        if (!skillsService) throw new Error("No workspace available");
        const skill = await skillsService.updateSkill(id, name, description, content);
        // Reload skills list after update
        await this._loadSkills();
        return skill;
    }

    /**
     * Reset built-in skills to default state
     */
    private async _resetBuiltInSkills(): Promise<void> {
        const skillsService = this._getDefaultSkillsService();
        if (!skillsService) {
            this._postMessage({ type: "skillError", error: "No workspace available" });
            return;
        }
        try {
            const skills = await skillsService.resetBuiltInSkills();
            console.log(`[PanelProvider] Reset ${skills.length} built-in skill(s)`);
            // Reload all skills (both built-in and user-uploaded) from disk
            await this._loadSkills();
            this._postMessage({
                type: "showInfo",
                message: `内置Skills已重置 (${skills.length}个)`,
            });
        } catch (error) {
            console.error("[PanelProvider] Failed to reset built-in skills:", error);
            this._postMessage({
                type: "skillError",
                error: error instanceof Error ? error.message : "Failed to reset built-in skills",
            });
        }
    }

    /**
     * Show notification when Claude finishes processing
     */
    private _showCompletionNotification(): void {
        const config = vscode.workspace.getConfiguration("claudeCodeGui");
        if (!config.get<boolean>("notifications.onComplete", true)) {
            return;
        }

        // Only notify if webview is not visible/focused
        const isPanelVisible = this._panel?.visible ?? false;
        const isWebviewVisible = this._webviewView?.visible ?? false;

        if (!isPanelVisible && !isWebviewVisible) {
            vscode.window
                .showInformationMessage("CANNBot已处理完成您的请求", "Show")
                .then((selection) => {
                    if (selection === "Show") {
                        this.show();
                    }
                });
        }
    }

    /**
     * Show notification when Claude requires permission
     */
    private _showPermissionNotification(toolName: string): void {
        const config = vscode.workspace.getConfiguration("claudeCodeGui");
        if (!config.get<boolean>("notifications.onPermission", true)) {
            return;
        }

        vscode.window
            .showWarningMessage(`CANNBot需要使用权限：${toolName}`, "Review")
            .then((selection) => {
                if (selection === "Review") {
                    this.show();
                }
            });
    }

    /**
     * Phase 1: 迁移旧 SessionBinding 以补全 workspaceUri。
     *
     * 对没有 workspaceUri 的 binding，通过 sessionDirectory 的最长前缀匹配
     * 判断归属的 workspace folder，自动补全。
     */
    private async _migrateBindingsForWorkspace(): Promise<void> {
        const store = this._openCodeService.sessionBindings;
        if (!store.loaded) {
            store.loadFromGlobalState();
        }

        const folders = vscode.workspace.workspaceFolders ?? [];
        if (folders.length === 0) {
            return;
        }

        const bindings = store.listBindings();
        let migrated = 0;
        for (const binding of bindings) {
            if (!binding.workspaceUri) {
                const matched = WorkspaceManager.matchWorkspace(binding.sessionDirectory, folders);
                if (matched) {
                    binding.workspaceUri = matched.uri.toString();
                    try {
                        await store.setBinding(binding.sessionId, binding);
                        migrated++;
                    } catch (err) {
                        console.warn(
                            `[PanelProvider] 迁移 binding ${binding.sessionId} 失败:`,
                            err,
                        );
                    }
                }
            }
        }
        if (migrated > 0) {
            console.log(`[PanelProvider] 迁移了 ${migrated} 个旧 binding，补全 workspaceUri`);
        }
    }

    // ========================================================================
    // Phase 1-4 调试日志
    // ========================================================================

    /**
     * 打印当前 workspace 状态的调试信息。
     * 初始化完成后调用，帮助用户确认多项目是否正确接入。
     */
}
