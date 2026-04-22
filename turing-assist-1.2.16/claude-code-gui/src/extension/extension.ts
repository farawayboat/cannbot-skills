import * as vscode from "vscode";
import { ClaudeService } from "./services/ClaudeService";
import { ConversationService } from "./services/ConversationService";
import { MCPService } from "./services/MCPService";
import { PermissionService } from "./services/PermissionService";
import { PanelProvider } from "./webview/PanelProvider";
import { WebviewProvider } from "./webview/WebviewProvider";
import type { OpenCodeService } from "./services/OpenCodeService";

/**
 * 模块级 OpenCodeService 引用
 *
 * VS Code 的 deactivate() 不 await 异步函数，所以正常 dispose() 链路
 * （SIGTERM→SIGKILL）来不及完成。这里保留一个引用，deactivate 里直接发
 * 同步 SIGTERM 让 server 进程尽早开始退出，真正的清理交给异步 disposable。
 */
let openCodeServiceRef: OpenCodeService | null = null;
// import { UsageService } from "./services/UsageService";  // 禁用 API 速率限制功能
import { FileMentionService } from "./services/FileMentionService";

import { COMMAND_IDS, CONFIG_KEYS, VIEW_IDS } from "../shared/constants";
import {
    DIFF_URI_SCHEME,
    DiffContentProvider,
    getDiffContent,
    storeDiffContent,
} from "./providers/DiffContentProvider";

// Re-export for external use (maintains backward compatibility)
export { getDiffContent, storeDiffContent };

/**
 * Main extension activation point
 */
export function activate(context: vscode.ExtensionContext): void {
    // Create output channel FIRST and show it immediately
    // const outputChannel = vscode.window.createOutputChannel("Claude Code GUI");
    // outputChannel.show(true); // Show to output channel immediately
    // outputChannel.appendLine("╔══════════════════════════════════════════╗");
    // outputChannel.appendLine("║   CLAUDE CODE GUI EXTENSION ACTIVATED      ║");
    // outputChannel.appendLine("╚══════════════════════════════════════════╝");
    // outputChannel.appendLine(`Timestamp: ${new Date().toISOString()}`);
    // outputChannel.appendLine("");

    console.log("=== CLAUDE CODE GUI EXTENSION ACTIVATING ===");
    console.log("[Extension] Timestamp:", new Date().toISOString());

    const mcpService = new MCPService(context);

    // 检查配置是否存在
    const allConfig = vscode.workspace.getConfiguration();
    const claudeCodeGuiConfig = allConfig.get("claudeCodeGui");

    console.log("[Extension] Claude Code GUI 配置是否存在:", !!claudeCodeGuiConfig);
    if (claudeCodeGuiConfig) {
        console.log(
            "[Extension] Claude Code GUI 全部配置:",
            JSON.stringify(claudeCodeGuiConfig, null, 2),
        );
    }

    // Check and log performance configuration
    const perfConfig = vscode.workspace.getConfiguration("claudeCodeGui.performance");
    const enableProcessPool = perfConfig.get<boolean>("enableProcessPool", false);
    const processPoolSize = perfConfig.get<number>("processPoolSize", 3);
    const enableContextCompression = perfConfig.get<boolean>("enableContextCompression", false);
    const sessionSyncEnabled = perfConfig.get<boolean>("sessionSyncEnabled", false);

    console.log("[Extension] ========== PERFORMANCE CONFIGURATION ==========");
    console.log("[Extension] Process Pool Enabled:", enableProcessPool);
    console.log("[Extension] Process Pool Size:", processPoolSize);
    console.log("[Extension] Context Compression Enabled:", enableContextCompression);
    console.log("[Extension] Session Sync Enabled:", sessionSyncEnabled);
    console.log("[Extension] ================================================");

    // outputChannel.appendLine("[Extension] ========== PERFORMANCE CONFIGURATION ==========");
    // outputChannel.appendLine(`[Extension] Process Pool Enabled: ${enableProcessPool}`);
    // outputChannel.appendLine(`[Extension] Process Pool Size: ${processPoolSize}`);
    // outputChannel.appendLine(
    //     `[Extension] Context Compression Enabled: ${enableContextCompression}`,
    // );
    // outputChannel.appendLine(`[Extension] Session Sync Enabled: ${sessionSyncEnabled}`);
    // outputChannel.appendLine("[Extension] ================================================");

    // Initialize services
    // outputChannel.appendLine("[Extension] Initializing ConversationService...");
    const conversationService = new ConversationService(context);

    // outputChannel.appendLine("[Extension] Initializing ClaudeService...");
    console.log("[Extension] Initializing ClaudeService...");
    const claudeService = new ClaudeService(context, conversationService, mcpService);

    // outputChannel.appendLine("[Extension] Initializing PermissionService...");
    const permissionService = new PermissionService(context);

    // outputChannel.appendLine("[Extension] Initializing UsageService...");  // 禁用 API 速率限制功能
    // const usageService = new UsageService(outputChannel);  // 禁用 API 速率限制功能

    // outputChannel.appendLine("[Extension] Initializing FileMentionService...");
    const fileMentionService = FileMentionService.getInstance();

    const panelProvider = new PanelProvider(
        context.extensionUri,
        context,
        claudeService,
        conversationService,
        permissionService,
        mcpService,
        // usageService,  // 禁用 API 速率限制功能
    );
    openCodeServiceRef = panelProvider.openCodeService;

    // Create sidebar webview provider (shares state with panel provider)
    const webviewProvider = new WebviewProvider(context.extensionUri, context, panelProvider);

    // Register command to open chat in main editor area
    const openChatCommand = vscode.commands.registerCommand(
        COMMAND_IDS.OPEN_CHAT,
        (column?: vscode.ViewColumn) => {
            console.log("Claude Code GUI command executed!");
            panelProvider.show(column);
        },
    );

    // Register command to focus sidebar chat view
    const focusSidebarCommand = vscode.commands.registerCommand(
        "claude-code-gui.focusSidebar",
        () => {
            console.log("Claude Code GUI focus sidebar command executed!");
            // 确保侧边栏是打开的
            vscode.commands.executeCommand("workbench.view.extension.cannbot", true);
            // 延迟一点时间让视图完全加载
            setTimeout(() => {
                // 尝试执行focusSidebar命令来激活Claude Code视图
                vscode.commands.executeCommand("workbench.view.extension.cannbot", true);
            }, 500);
        },
    );

    // Register command to load a specific conversation
    const loadConversationCommand = vscode.commands.registerCommand(
        COMMAND_IDS.LOAD_CONVERSATION,
        (filename: string) => {
            panelProvider.loadConversation(filename);
        },
    );

    // Register command to start a new session
    const newSessionCommand = vscode.commands.registerCommand(COMMAND_IDS.NEW_SESSION, () => {
        panelProvider.newSession();
    });

    // Register command to stop current request
    const stopRequestCommand = vscode.commands.registerCommand(COMMAND_IDS.STOP_REQUEST, () => {
        claudeService.stopProcess();
    });

    // Register command to set target mode (synchronous, called before focusing webview)
    const setTargetModeCommand = vscode.commands.registerCommand(
        "claude-code-gui.setTargetMode",
        (mode: "claude" | "opencode") => {
            panelProvider.setTargetMode(mode);
        },
    );

    // Register command to switch to OpenCode mode
    const switchToOpenCodeCommand = vscode.commands.registerCommand(
        "claude-code-gui.switchToOpenCode",
        async () => {
            console.log("Claude Code GUI switch to OpenCode command executed!");

            // 设置目标模式，用于 webview 重新加载时初始化
            panelProvider.setTargetMode("opencode");

            // 尝试等待 webview 就绪
            const isReady = await panelProvider.waitForWebviewReady(2000);

            if (isReady) {
                // Webview 已就绪，直接发送消息切换模式
                panelProvider.postMessage({
                    type: "switchMode",
                    mode: "opencode",
                });
            } else {
                // Webview 未就绪，重新加载 webview 并设置目标模式
                console.log("[Extension] Webview not ready, reloading with target mode...");
                panelProvider.reloadWebviewWithMode("opencode");
            }
        },
    );

    // Register command to switch to ClaudeCode mode
    const switchToClaudeCodeCommand = vscode.commands.registerCommand(
        "claude-code-gui.switchToClaudeCode",
        async () => {
            console.log("Claude Code GUI switch to ClaudeCode command executed!");

            // 设置目标模式为 claude，覆盖之前可能设置的 opencode
            panelProvider.setTargetMode("claude");

            // 尝试等待 webview 就绪
            const isReady = await panelProvider.waitForWebviewReady(2000);

            if (isReady) {
                // Webview 已就绪，直接发送消息切换模式
                panelProvider.postMessage({
                    type: "switchToClaudeGui",
                });
            } else {
                // Webview 未就绪，重新加载 webview 并设置目标模式
                console.log("[Extension] Webview not ready, reloading with target mode...");
                panelProvider.reloadWebviewWithMode("claude");
            }
        },
    );

    // Initialize isProcessing context to false (buttons enabled by default)
    vscode.commands.executeCommand("setContext", "claude-code-gui.isProcessing", false);

    // Register command for VSCode title bar - View History
    const viewHistoryCommand = vscode.commands.registerCommand(
        "claude-code-gui.viewHistory",
        () => {
            console.log("[Extension] viewHistory command executed");
            panelProvider.postMessage({ type: "toggleHistory" });
        },
    );

    // Register command for VSCode title bar - New Session (for chatView)
    const newChatCommand = vscode.commands.registerCommand("claude-code-gui.newChat", () => {
        console.log("[Extension] newChat command executed");
        panelProvider.postMessage({ type: "newChat" });
    });

    // Register webview view provider for sidebar chat
    const webviewProviderRegistration = vscode.window.registerWebviewViewProvider(
        VIEW_IDS.CHAT_VIEW,
        webviewProvider,
        {
            webviewOptions: {
                retainContextWhenHidden: true, // 保持上下文，提高切换性能
            },
        },
    );

    // Register custom content provider for read-only diff views
    const diffProvider = new DiffContentProvider();
    const diffProviderRegistration = vscode.workspace.registerTextDocumentContentProvider(
        DIFF_URI_SCHEME,
        diffProvider,
    );

    // Listen for configuration changes
    const configChangeDisposable = vscode.workspace.onDidChangeConfiguration((event) => {
        // Check for WSL configuration changes using CONFIG_KEYS prefix
        const wslConfigPrefix = CONFIG_KEYS.WSL_ENABLED.replace(".enabled", "");
        if (event.affectsConfiguration(wslConfigPrefix)) {
            console.log("WSL configuration changed, starting new session");
            panelProvider.newSessionOnConfigChange();
        }
    });

    // Register all disposables
    context.subscriptions.push(
        openChatCommand,
        focusSidebarCommand,
        loadConversationCommand,
        newSessionCommand,
        stopRequestCommand,
        setTargetModeCommand,
        switchToOpenCodeCommand,
        switchToClaudeCodeCommand,
        viewHistoryCommand,
        newChatCommand,
        webviewProviderRegistration,
        diffProviderRegistration,
        configChangeDisposable,
        claudeService,
        conversationService,
        permissionService,
        mcpService,
        // usageService,  // 禁用 API 速率限制功能
        // PanelProvider wrapper to dispose all resources including global subscriptions.
        // 返回 Promise，VS Code 会 await；结合 deactivate() 的同步 SIGTERM 共同保证
        // OpenCode server 在宿主退出前干净终止。
        {
            dispose: (): Promise<void> => {
                openCodeServiceRef = null;
                return panelProvider.disposeAll();
            },
        },
    );

    // outputChannel.appendLine("");
    // outputChannel.appendLine("[Extension] ✅ All services initialized");
    // outputChannel.appendLine("[Extension] ✅ Commands registered");
    // outputChannel.appendLine("[Extension] ✅ Extension ready!");
    // outputChannel.appendLine("");

    console.log("Claude Code GUI extension activation completed successfully!");

    // Create status bar item to show Claude Code GUI status and allow quick access
    // const statusBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
    // statusBar.command = COMMAND_IDS.OPEN_CHAT; // Reuse the existing command
    // statusBar.text = "$(comment-discussion) Claude";
    // statusBar.tooltip = "Open Claude Code GUI";
    // statusBar.show();

    // // Register status bar item for disposal
    // context.subscriptions.push(statusBar);

    // 异步启动 OpenCode 服务器（不阻塞插件激活）
    panelProvider.connectOpenCode().catch((error) => {
        console.error("[Extension] Failed to connect OpenCode server:", error);
    });
}

// Global variables to store the getters provided by the main extension
let secretStorageGetter: ((key: string) => Promise<string | undefined>) | null = null;
let claudePathGetter: (() => Promise<string>) | null = null;

/**
 * Sets the getter function for retrieving stored secrets
 */
export function setSecretStorageGetter(getter: (key: string) => Promise<string | undefined>): void {
    secretStorageGetter = getter;
    console.log("[Claude Code GUI] SecretStorage getter registered");
}

/**
 * Sets the getter function for retrieving Claude path
 */
export function setClaudePathGetter(getter: () => Promise<string>): void {
    claudePathGetter = getter;
    console.log("[Claude Code GUI] ClaudePath getter registered");
}

/**
 * Gets a stored secret using the registered getter
 */
export async function getSecret(key: string): Promise<string | undefined> {
    if (secretStorageGetter) {
        return await secretStorageGetter(key);
    }
    console.warn(
        `[Claude Code GUI] SecretStorage getter not registered, unable to retrieve key: ${key}`,
    );
    return undefined;
}

/**
 * Gets the Claude path using the registered getter
 */
export async function getClaudePath(): Promise<string> {
    if (claudePathGetter) {
        return await claudePathGetter();
    }
    console.warn("[Claude Code GUI] ClaudePath getter not registered, returning default");
    return "claude"; // default fallback
}

/**
 * Extension deactivation
 *
 * VS Code 不会 await 这里返回的 Promise/值，所以必须用同步的方式尽快触发
 * server 进程的退出信号。真正的清理由 context.subscriptions 里的异步
 * disposable（panelProvider.disposeAll → openCodeService.dispose）完成。
 */
export function deactivate(): void {
    console.log("Claude Code GUI extension is being deactivated");
    try {
        openCodeServiceRef?.killServerSync();
    } catch (err) {
        console.warn("[Extension] deactivate SIGTERM 失败:", err);
    }
}
