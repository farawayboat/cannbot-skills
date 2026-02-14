import type { FileEdit } from "core";
import { ConfigHandler } from "core/config/ConfigHandler";
import * as vscode from "vscode";

import { getTheme } from "../util/getTheme";
import { getExtensionVersion } from "../util/util";
import { getExtensionUri, getNonce, getUniqueId } from "../util/vscode";
import { VsCodeWebviewProtocol } from "../webviewProtocol";
import { SharedStateManager } from "./SharedStateManage";

/**
 * Claude GUI Webview 提供者（完全对标 ContinueGUIWebviewViewProvider）
 * 适配 claude-code-gui 资源路径：开发环境 5174 / 生产环境 dist/webview/main.js/main.css
 */
export class ClaudeGUIWebviewViewProvider implements vscode.WebviewViewProvider {
  // 对标 Continue：统一命名空间 + 视图 ID
  public static readonly viewType = "cann-assist.ClaudeGUIView";
  // 对标 Continue：集成 Webview 通信协议
  public webviewProtocol: VsCodeWebviewProtocol;

  // 对标 Continue：核心状态属性
  private _webview?: vscode.Webview;
  private _webviewView?: vscode.WebviewView;

  // 对标 Continue：isReady 计算属性
  public get isReady(): boolean {
    return !!this.webview;
  }

  // 对标 Continue：isVisible 计算属性
  get isVisible() {
    return this._webviewView?.visible;
  }

  // 对标 Continue：webview 只读属性
  get webview() {
    return this._webview;
  }

  // 对标 Continue：构造函数（参数完全一致）
  constructor(
    private readonly configHandlerPromise: Promise<ConfigHandler>,
    private readonly windowId: string,
    private readonly extensionContext: vscode.ExtensionContext,
  ) {
    // 对标 Continue：初始化 Webview 通信协议
    this.webviewProtocol = new VsCodeWebviewProtocol(
      (async () => {
        const configHandler = await this.configHandlerPromise;
        return configHandler.reloadConfig();
      }).bind(this),
    );
  }

  // 对标 Continue：重置 Webview 协议绑定
  public resetWebviewProtocolWebview(): void {
    if (this._webview) {
      this.webviewProtocol.webview = this._webview;
    } else {
      console.warn("no webview found during reset (Claude GUI)");
    }
  }

  // 对标 Continue：发送用户输入消息
  sendMainUserInput(input: string) {
    this.webview?.postMessage({
      type: "userInput",
      input,
    });
  }

  // 对标 Continue：核心视图解析方法
  resolveWebviewView(
    webviewView: vscode.WebviewView,
    _context: vscode.WebviewViewResolveContext,
    _token: vscode.CancellationToken,
  ): void | Thenable<void> {
    this._webviewView = webviewView;
    this._webview = webviewView.webview;

    // 加载 Claude GUI 核心内容（对标 Continue 的 getSidebarContent）
    webviewView.webview.html = this.getClaudeGUIContent(
      webviewView,
      undefined, // page 参数（对标 Continue）
      undefined, // edits 参数（对标 Continue）
      false      // isFullScreen 参数（对标 Continue）
    );

    // 对标 Continue：监听主题配置变化，同步到 Claude GUI
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (
        e.affectsConfiguration("workbench.colorTheme") ||
        e.affectsConfiguration("window.autoDetectColorScheme") ||
        e.affectsConfiguration("window.autoDetectHighContrast") ||
        e.affectsConfiguration("workbench.preferredDarkColorTheme") ||
        e.affectsConfiguration("workbench.preferredLightColorTheme") ||
        e.affectsConfiguration("workbench.preferredHighContrastColorTheme") ||
        e.affectsConfiguration("workbench.preferredHighContrastLightColorTheme")
      ) {
        this.webviewProtocol?.request("setTheme", { theme: getTheme() });
      }
    });

    // 补充：共享状态通信（登录/配置同步）
    webviewView.webview.onDidReceiveMessage((message) => {
      const stateManager = SharedStateManager.getInstance();
      switch (message.type) {
        case "getLoginInfo":
          webviewView.webview.postMessage({
            type: "loginInfo",
            data: stateManager.getLoginInfo(),
          });
          break;
        case "getConfig":
          webviewView.webview.postMessage({
            type: "config",
            data: stateManager.getConfig(),
          });
          break;
        case "setLoginInfo":
          stateManager.setLoginInfo(message.data);
          break;
        case "setConfig":
          stateManager.setConfig(message.data);
          break;
        // 兼容 Continue 原有消息类型
        default:
          this._webview?.postMessage(message);
          break;
      }
    });
  }

  // 对标 Continue：核心内容生成方法（适配 claude-code-gui 资源路径）
  private getClaudeGUIContent(
    panel: vscode.WebviewPanel | vscode.WebviewView,
    page: string | undefined = undefined,
    edits: FileEdit[] | undefined = undefined,
    isFullScreen = false,
  ): string {
    // 1. 基础路径配置（对标 Continue）
    const extensionUri = getExtensionUri();
    // claude-code-gui 根路径（Continue 根目录下的 claude-code-gui 文件夹）
    const claudeCodeGuiRoot = vscode.Uri.joinPath(
      extensionUri,
      "../../claude-code-gui" // 从 extensions/vscode 到 continue 根目录，再到 claude-code-gui
    );

    // 2. 资源路径（适配 claude-code-gui：开发环境 5174 / 生产环境 dist/webview）
    let scriptUri: string;
    let styleMainUri: string;
    const vscMediaUrl: string = panel.webview
      .asWebviewUri(vscode.Uri.joinPath(claudeCodeGuiRoot, "gui"))
      .toString();

    // 3. 开发/生产环境区分（对标 Continue）
    const inDevelopmentMode =
      this.extensionContext.extensionMode === vscode.ExtensionMode.Production;
    
    if (!inDevelopmentMode) {
      // 生产环境：加载 claude-code-gui/dist/webview 下的 main.js/main.css
      scriptUri = panel.webview
        .asWebviewUri(vscode.Uri.joinPath(claudeCodeGuiRoot, "dist/webview/main.js"))
        .toString();
      styleMainUri = panel.webview
        .asWebviewUri(vscode.Uri.joinPath(claudeCodeGuiRoot, "dist/webview/main.css"))
        .toString();
    } else {
      // 开发环境：加载本地 5174 端口（claude-code-gui dev server）
      scriptUri = "http://localhost:5174/src/webview/main.tsx";
      styleMainUri = "http://localhost:5174/src/webview/styles/globals.css";
    }

    // 4. Webview 配置（完全对标 Continue，包含所有权限）
    panel.webview.options = {
      enableScripts: true,
      localResourceRoots: [
        // 包含 claude-code-gui 生产资源目录
        vscode.Uri.joinPath(claudeCodeGuiRoot, "dist/webview"),
        // 复用 Continue 原有资源目录
        vscode.Uri.joinPath(claudeCodeGuiRoot, "gui"),
        vscode.Uri.joinPath(claudeCodeGuiRoot, "assets"),
      ],
      enableCommandUris: true,
      // 对标 Continue：保留 portMapping（若 claude-code-gui 需要）
      portMapping: [
        {
          webviewPort: 65433,
          extensionHostPort: 65433,
        },
      ],
    };

    // 5. 核心变量（对标 Continue，全量注入）
    const nonce = getNonce();
    const currentTheme = getTheme();
    const stateManager = SharedStateManager.getInstance();

    // 6. 绑定 Webview 协议（对标 Continue）
    this.webviewProtocol.webview = panel.webview;

    // 7. HTML 内容（完全对标 Continue，适配 claude-code-gui 资源）
    return `<!DOCTYPE html>
    <html lang="en">
      <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <script>const vscode = acquireVsCodeApi();</script>
        <link href="${styleMainUri}" rel="stylesheet">
        <title>Claude Code GUI</title>
      </head>
      <body>
        <div id="root"></div>

        <!-- 开发环境热更新（对标 Continue，适配 5174 端口） -->
        ${
          inDevelopmentMode
            ? `<script type="module">
          import RefreshRuntime from "http://localhost:5174/@react-refresh"
          RefreshRuntime.injectIntoGlobalHook(window)
          window.$RefreshReg$ = () => {}
          window.$RefreshSig$ = () => (type) => type
          window.__vite_plugin_react_preamble_installed__ = true
          </script>`
            : ""
        }

        <!-- 加载 Claude GUI 核心脚本 -->
        <script type="module" nonce="${nonce}" src="${scriptUri}"></script>

        <!-- 对标 Continue：全量环境变量注入 -->
        <script>localStorage.setItem("ide", '"vscode"')</script>
        <script>localStorage.setItem("extensionVersion", '"${getExtensionVersion()}"')</script>
        <script>window.windowId = "${this.windowId}"</script>
        <script>window.vscMachineId = "${getUniqueId()}"</script>
        <script>window.vscMediaUrl = "${vscMediaUrl}"</script>
        <script>window.ide = "vscode"</script>
        <script>window.fullColorTheme = ${JSON.stringify(currentTheme)}</script>
        <script>window.colorThemeName = "dark-plus"</script>
        <script>window.workspacePaths = ${JSON.stringify(
          vscode.workspace.workspaceFolders?.map((folder) => folder.uri.toString()) || [],
        )}</script>
        <script>window.isFullScreen = ${isFullScreen}</script>

        <!-- 对标 Continue：可选变量注入 -->
        ${edits ? `<script>window.edits = ${JSON.stringify(edits)}</script>` : ""}
        ${page ? `<script>window.location.pathname = "${page}"</script>` : ""}

        <!-- Claude 专属：共享状态注入（登录/配置） -->
        <script>window.sharedLoginInfo = ${JSON.stringify(stateManager.getLoginInfo() || {})}</script>
        <script>window.sharedConfig = ${JSON.stringify(stateManager.getConfig() || {})}</script>
      </body>
    </html>`;
  }

  // 补充：GUI 切换必需的显示/隐藏方法
  public show(): void {
    if (this._webviewView) {
      this._webviewView.show();
    } else {
      vscode.commands.executeCommand(`${ClaudeGUIWebviewViewProvider.viewType}`);
    }
  }

  public hide(): void {
    if (this._webviewView) {
      vscode.commands.executeCommand("cann-assist.GUIView");
    }
  }
}