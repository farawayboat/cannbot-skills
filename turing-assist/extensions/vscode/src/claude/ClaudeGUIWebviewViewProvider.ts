import type { FileEdit } from "core";
import { ConfigHandler } from "core/config/ConfigHandler";
import * as vscode from "vscode";

import { getTheme } from "../util/getTheme";
import { getExtensionUri, getNonce } from "../util/vscode";
import { VsCodeWebviewProtocol } from "../webviewProtocol";
import { SharedStateManager } from "./SharedStateManage";

export type ClaudeMessageType = `claude-${string}`;

/**
 * Claude GUI Webview 提供者
 * 适配 claude-code-gui 资源路径：开发环境 5174 / 生产环境 dist/webview/main.js/main.css
 */
export class ClaudeGUIWebviewViewProvider implements vscode.WebviewViewProvider {
  // 统一命名空间 + 视图 ID
  public static readonly viewType = "cann-assist.ClaudeGUIView";
  // 集成 Webview 通信协议
  public webviewProtocol: VsCodeWebviewProtocol;

  // 核心状态属性
  private _webview?: vscode.Webview;
  private _webviewView?: vscode.WebviewView;

  private _isWebviewReady = false;

  public get isReady(): boolean {
    return this._isWebviewReady && !!this._webview;
  }

  get isVisible() {
    return this._webviewView?.visible ?? false;
  }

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
      async () => {
        const configHandler = await this.configHandlerPromise;
        return configHandler.reloadConfig();
      }
    );
    this.webviewProtocol.onClaudeMessage((msg) => {
      console.log("[ClaudeProtocol] 收到前端Claude消息:", msg);
      // 处理Claude回复
      if (msg.messageType === "claude-response") {
        if (msg.status === "success") {
          console.log("[ClaudeProtocol] Claude回复内容:", msg.data?.content);
          // 可在这里添加业务逻辑（如更新UI/存储回复）
        } else {
          console.error("[ClaudeProtocol] Claude回复错误:", msg);
          vscode.window.showErrorMessage(`Claude错误: ${msg}`);
        }
      }
    });
  }

  // 对标 Continue：重置 Webview 协议绑定
  public resetWebviewProtocolWebview(): void {
    if (this._webview) {
      this.webviewProtocol.webview = this._webview;
    } else {
      console.warn("no webview found during reset (Claude GUI)");
    }
  }

  /**
   * 发送用户输入到Claude GUI（对外暴露的核心方法）
   * @param input 用户输入内容
   */
  public async sendUserInputToClaude(input: string): Promise<boolean> {
    if (!this.isReady) {
      vscode.window.showWarningMessage("Claude GUI未加载完成，请稍后再试");
      return false;
    }

    try {
      // 使用协议类的sendClaudeMessage发送（自动补全格式）
      const messageId = this.webviewProtocol.sendClaudeMessage(
        "claude-user-input" as ClaudeMessageType,
        {
          message: input,
          planMode: false,
          thinkingMode: true,
          windowId: this.windowId,
          timestamp: Date.now()
        }
      );

      console.log(`[ClaudeProvider] 发送用户输入成功，messageId: ${messageId}`);
      
      // 可选：等待前端确认收到
      const ack = await this.webviewProtocol.requestClaude(
        "claude-user-input-ack" as ClaudeMessageType,
        { messageId },
        false
      );
      
      return !!ack?.success;
    } catch (err) {
      const error = err instanceof Error ? err : new Error(String(err));
      console.error("[ClaudeProvider] 发送消息失败:", error);
      vscode.window.showErrorMessage(`发送消息失败: ${error.message}`);
      return false;
    }
  }

  // 对标 Continue：核心视图解析方法
  resolveWebviewView(
    webviewView: vscode.WebviewView,
    _context: vscode.WebviewViewResolveContext,
    _token: vscode.CancellationToken,
  ): void | Thenable<void> {
    this._webviewView = webviewView;
    this._webview = webviewView.webview;

    this.webviewProtocol.webview = webviewView.webview;

    // 加载 Claude GUI 核心内容
    webviewView.webview.html = this.getClaudeGUIContent(
      webviewView,
      undefined, // page 参数（对标 Continue）
      undefined, // edits 参数（对标 Continue）
      false      // isFullScreen 参数（对标 Continue）
    );

    // 监听主题变化（仅同步主题，不干预其他逻辑）
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (e.affectsConfiguration("workbench.colorTheme")) {
        this.webviewProtocol?.request("setTheme", { theme: getTheme() })
          .catch(err => console.warn("同步主题失败:", err));
      }
    });

    // 共享状态透传（仅同步登录/配置，不干预问答逻辑）
    webviewView.webview.onDidReceiveMessage((message) => {
      try {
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
          // 关键：其他消息（比如问答）完全透传，不拦截/修改
          default:
            // 不做任何处理，让 claude-code-gui 自身处理
            break;
        }
      } catch (err) {
        console.error("处理共享状态消息失败:", err);
      }
    });
  }

  // 核心内容生成方法（适配 claude-code-gui 资源路径）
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
      const viteClientUri = "http://localhost:5174/@vite/client";
      scriptUri = `http://localhost:5174/src/webview/main.ts`;
      styleMainUri = "http://localhost:5174/src/webview/styles/globals.css";
      // 拼接 Vite 客户端（开发环境必需）
      scriptUri = `${viteClientUri}</script><script type="module" nonce="${getNonce()}" src="${scriptUri}"`;
    }

    // 4. Webview 配置（完全对标 Continue，包含所有权限）
    panel.webview.options = {
      enableScripts: true,
      localResourceRoots: [
        // 包含 claude-code-gui 生产资源目录
        vscode.Uri.joinPath(claudeCodeGuiRoot, "dist/webview"),
        vscode.Uri.parse("http://localhost:5174"),
        claudeCodeGuiRoot
      ],
      enableCommandUris: true,
      // 对标 Continue：保留 portMapping（若 claude-code-gui 需要）
      portMapping: [
        { webviewPort: 65433, extensionHostPort: 65433 },
        { webviewPort: 5174, extensionHostPort: 5174 }, 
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
        <meta http-equiv="Content-Security-Policy" content="
          default-src 'self' http://localhost:5174 https://open.bigmodel.cn/api/anthropic;
          script-src 'nonce-${nonce}' 'unsafe-eval' ${panel.webview.cspSource} http://localhost:5174;
          style-src 'nonce-${nonce}' 'unsafe-inline' ${panel.webview.cspSource} http://localhost:5174;
          img-src ${panel.webview.cspSource} data:;
          connect-src 'self' http://localhost:5174 https://open.bigmodel.cn/api/anthropic;
          font-src ${panel.webview.cspSource};
        ">
        <script nonce="${nonce}">
          window.vscode = acquireVsCodeApi();
          window.skipWSLConfig = true;
          window.disableWSLCheck = true;
          window.isWSL = false; // 强制标记为非 WSL 环境
          window.sharedLoginInfo = ${JSON.stringify(stateManager.getLoginInfo() || {})};
          window.sharedConfig = ${JSON.stringify(stateManager.getConfig() || {})};
          window.ide = "vscode";
          window.fullColorTheme = ${JSON.stringify(currentTheme)};
        </script>
        ${styleMainUri ? `<link nonce="${nonce}" href="${styleMainUri}" rel="stylesheet">` : ""}
        <title>Claude Code GUI</title>
      </head>
      <body>
        <div id="root"></div>
        ${
          inDevelopmentMode
            ? `<script type="module" nonce="${nonce}">
          import RefreshRuntime from "http://localhost:5174/@react-refresh"
          RefreshRuntime.injectIntoGlobalHook(window)
          window.$RefreshReg$ = () => {}
          window.$RefreshSig$ = () => (type) => type
          window.__vite_plugin_react_preamble_installed__ = true
          </script>`
            : ""
        }
        <script type="module" nonce="${nonce}" src="${scriptUri}"></script>
      </body>
    </html>`;
  }

  // 补充：GUI 切换必需的显示/隐藏方法
  public show(): void {
    if (this._webviewView) {
      this._webviewView.show();
    } else {
      vscode.commands.executeCommand("workbench.action.toggleSidebarVisibility");
    }
  }

  public hide(): void {
    try {
      vscode.commands.executeCommand(
        "workbench.view.cann-assist-sidebar.cann-assist.GUIView"
      );
    } catch (err: unknown) {
      console.warn("切换到 Continue GUI 失败，降级隐藏侧边栏:", err);
      vscode.commands.executeCommand("workbench.action.toggleSidebarVisibility");
    }
  }
}