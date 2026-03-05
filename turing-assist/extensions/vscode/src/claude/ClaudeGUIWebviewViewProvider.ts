import { ConfigHandler } from "core/config/ConfigHandler";
import * as fs from "fs";
import * as vscode from "vscode";

import { getTheme } from "../util/getTheme";
import { getExtensionUri, getNonce } from "../util/vscode";
import { VsCodeWebviewProtocol } from "../webviewProtocol";
import { SharedStateManager } from "./SharedStateManage";
import { getControlPlaneSessionInfo } from "../stubs/WorkOsAuthProvider";

// 定义本地消息类型，避免从claude-code-gui直接导入导致的类型冲突
export enum LocalMessageType {
  User = "user",
  Assistant = "assistant",
  ToolUse = "tool_use",
  ToolResult = "tool_result",
  Thinking = "thinking",
  Error = "error",
  System = "system"
}

export interface LocalUserMessage {
  id: string;
  type: LocalMessageType.User;
  content: string;
  timestamp: number;
}

export interface LocalAssistantMessage {
  id: string;
  type: LocalMessageType.Assistant;
  content: string;
  timestamp: number;
  usage?: {
    inputTokens: number;
    outputTokens: number;
    totalTokens: number;
  };
  model?: string;
}

export type LocalChatMessage = LocalUserMessage | LocalAssistantMessage;

// 使用接口定义claude-code-gui服务的方法签名
interface IClaudeService {
  setSessionId(sessionId: string): void;
  readonly sessionId: string | undefined;
  sendMessage(message: string, options: any): Promise<void>;
  stopProcess(): Promise<void>;
}

interface IConversationService {
  addMessage(message: any): void;
  saveCurrentConversation(data: any): void;
}

interface IPanelProvider {
  showInWebview(webview: vscode.Webview, webviewView: vscode.WebviewView): void;
  getHtml(webview: vscode.Webview): string;
  getStateManager(): any;
  showMainPanel(): void;
  closeMainPanel(): void;
}

interface IMessageProcessor {
  processMessage(message: any): Promise<void>;
}

export type ClaudeMessageType = `claude-${string}`;

/**
 * Claude GUI Webview 提供者
 * 复用 claude-code-gui 原生通信协议架构
 */
export class ClaudeGUIWebviewViewProvider implements vscode.WebviewViewProvider {
  // 统一命名空间 + 视图 ID
  public static readonly viewType = "cann-assist.ClaudeGUIView";
  
  // 使用适配器模式，避免直接依赖claude-code-gui的具体实现
  private _claudeService: IClaudeService;
  private _conversationService: IConversationService;
  private _panelProvider: IPanelProvider;
  private _messageProcessor: IMessageProcessor;
  
  // 添加VsCodeWebviewProtocol支持，保持向后兼容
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

  // 轻量级构造函数，避免直接依赖claude-code-gui
  constructor(
    private readonly configHandlerPromise: Promise<ConfigHandler>,
    private readonly windowId: string,
    private readonly extensionContext: vscode.ExtensionContext,
  ) {
    // 初始化VsCodeWebviewProtocol，保持向后兼容
    this.webviewProtocol = new VsCodeWebviewProtocol(
      async () => {
        const configHandler = await this.configHandlerPromise;
        return configHandler.reloadConfig();
      }
    );
    
    // 创建轻量级的服务适配器
    this._claudeService = this._createClaudeServiceAdapter();
    this._conversationService = this._createConversationServiceAdapter();
    this._panelProvider = this._createPanelProviderAdapter();
    this._messageProcessor = this._createMessageProcessorAdapter();
  }
  
  // 创建ClaudeService适配器 - 使用claude-code-gui原生协议
  private _createClaudeServiceAdapter(): IClaudeService {
    let sessionId: string | undefined;
    return {
      setSessionId: (id: string) => {
        sessionId = id;
        console.log("[ClaudeService] Session ID set:", id);
      },
      get sessionId() {
        return sessionId;
      },
      sendMessage: async (message: string, options: any) => {
        console.log("[ClaudeService] Processing message:", message, "with options:", options);
        
        // 使用claude-code-gui原生协议发送用户输入
        if (this._webview) {
          this._webview.postMessage({
            type: "userInput",
            data: message
          });
        }
        
        // 模拟处理延迟，然后发送回复
        setTimeout(() => {
          this._sendAssistantReply(message, options?.planMode, options?.thinkingMode);
        }, 1000);
      },
      stopProcess: async () => {
        console.log("[ClaudeService] Stopping process");
        if (this._webview) {
          this._webview.postMessage({ type: "stopGeneration" });
        }
      }
    };
  }
  
  // 创建对话服务适配器
  private _createConversationServiceAdapter(): IConversationService {
    const messages: any[] = [];
    return {
      addMessage: (message: any) => {
        messages.push(message);
        console.log("[ConversationService] Message added:", message);
      },
      saveCurrentConversation: (data: any) => {
        console.log("[ConversationService] Saving conversation:", data);
        // 可以保存到全局状态或文件
        this.extensionContext.globalState.update("claude.conversation", data);
      }
    };
  }

  // 创建面板提供程序适配器
  private _createPanelProviderAdapter(): IPanelProvider {
    return {
      showInWebview: (webview: vscode.Webview, webviewView: vscode.WebviewView): void => {
        console.log("[PanelProvider] Showing in webview");
        // 实际的显示逻辑在resolveWebviewView中处理
      },
      getHtml: (webview: vscode.Webview): string => {
        return this._getClaudeGUIHtml(webview);
      },
      getStateManager: () => {
        return {
          selectedModel: "claude-3-sonnet-20240229",
          totalCost: 0,
          totalTokensInput: 0,
          totalTokensOutput: 0,
          subscriptionType: undefined
        };
      },
      showMainPanel: () => {
        if (this._webviewView) {
          this._webviewView.show();
        }
      },
      closeMainPanel: () => {
        // VS Code中无法真正关闭webview，只能隐藏
        vscode.commands.executeCommand("workbench.action.closeSidebar");
      }
    };
  }

  // 创建消息处理器适配器
  private _createMessageProcessorAdapter(): IMessageProcessor {
    return {
      processMessage: async (message: any) => {
        console.log("[MessageProcessor] Processing message:", message);
        
        // 根据消息类型处理
        switch (message.type) {
          case LocalMessageType.User:
            await this._handleUserMessage(message as LocalUserMessage);
            break;
          case LocalMessageType.Assistant:
            await this._handleAssistantMessage(message as LocalAssistantMessage);
            break;
          case "sendMessage":
            // 处理前端发送的用户消息（sendMessage类型）
            if (message.message) {
              await this._handleFrontendMessage(message.message, message.planMode, message.thinkingMode);
            }
            break;
          default:
            console.log("[MessageProcessor] Unknown message type:", message.type);
        }
      }
    };
  }

  // 消息发送辅助方法
  private _postMessage(message: Record<string, unknown>): void {
    if (this._webview) {
      this._webview.postMessage(message);
    }
  }

  private _sendAndSaveMessage(message: any): void {
    this._postMessage(message);
    // 保存消息到对话历史
    this._conversationService.addMessage(message);
  }

  // 处理接收到的消息
  private async _handleMessage(message: any): Promise<void> {
    // 使用claude-code-gui的原生消息处理器
    if (message.type) {
      await this._messageProcessor.processMessage(message);
    }
  }

  // 生成消息ID的辅助方法
  private _generateMessageId(): string {
    return `msg-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
  }

  // 重置Webview协议绑定（保持向后兼容）
  public resetWebviewProtocolWebview(): void {
    if (this._webview) {
      this.webviewProtocol.webview = this._webview;
    } else {
      console.warn("[ClaudeProvider] no webview found during reset");
    }
  }

  /**
   * 处理用户消息 - 使用claude-code-gui原生协议
   */
  private async _handleUserMessage(message: LocalUserMessage): Promise<void> {
    console.log("[ClaudeProvider] Handling user message:", message.content);
    
    // 使用claude-code-gui的原生协议格式发送用户输入
    if (this._webview) {
      this._webview.postMessage({
        type: "userInput",
        data: message.content
      });
    }
  }

  /**
   * 处理助手消息 - 使用claude-code-gui原生协议
   */
  private async _handleAssistantMessage(message: LocalAssistantMessage): Promise<void> {
    console.log("[ClaudeProvider] Handling assistant message:", message.content);
    
    // 使用claude-code-gui的原生协议格式发送助手输出
    if (this._webview) {
      this._webview.postMessage({
        type: "output",
        text: message.content,
        isFinal: true
      });
    }
  }

  /**
   * 处理前端发送的用户消息（sendMessage类型）- 使用claude-code-gui原生协议
   */
  private async _handleFrontendMessage(content: string, planMode?: boolean, thinkingMode?: boolean): Promise<void> {
    console.log("[ClaudeProvider] Handling frontend message:", content, "planMode:", planMode, "thinkingMode:", thinkingMode);
    
    // 直接发送用户输入到前端（使用claude-code-gui协议）
    if (this._webview) {
      this._webview.postMessage({
        type: "userInput",
        data: content
      });
    }
    
    // 模拟处理延迟，然后发送回复
    setTimeout(() => {
      this._sendAssistantReply(content, planMode, thinkingMode);
    }, 1000);
  }

  /**
   * 发送助手回复 - 使用claude-code-gui原生协议格式（简化版本）
   */
  private async _sendAssistantReply(userContent: string, planMode?: boolean, thinkingMode?: boolean): Promise<void> {
    console.log("[ClaudeProvider] Sending assistant reply for:", userContent);
    
    // 根据是否启用思考模式来构建回复
    let replyContent = "";
    
    if (thinkingMode) {
      replyContent = `让我思考一下... 您的问题是：\"${userContent}\"。这是一个很好的问题，我需要仔细分析。`;
    } else {
      replyContent = `您说：\"${userContent}\"。我来帮您处理这个问题。`;
    }
    
    if (planMode) {
      replyContent += "\n\n我将为您制定一个详细的计划来解决这个问题。";
    }
    
    // 使用claude-code-gui的原生协议格式发送消息
    if (this._webview) {
      this._webview.postMessage({
        type: "userInput",
        data: userContent
      });
      
      // 直接发送助手回复
      this._webview.postMessage({
        type: "output",
        text: replyContent,
        isFinal: true
      });
    }
  }

  /**
   * 发送用户输入到Claude GUI（使用本地协议）
   * @param input 用户输入内容
   */
  public async sendUserInputToClaude(input: string): Promise<boolean> {
    if (!this.isReady) {
      vscode.window.showWarningMessage("Claude GUI未加载完成，请稍后再试");
      return false;
    }

    try {
      // 直接调用ClaudeService发送消息
      await this._claudeService.sendMessage(input, {
        cwd: vscode.workspace.workspaceFolders?.[0]?.uri.fsPath || process.cwd(),
        planMode: false,
        yoloMode: false,
        model: this._panelProvider.getStateManager().selectedModel || undefined,
        mcpConfigPath: undefined // 简化处理，不传递MCP配置
      });

      console.log(`[ClaudeProvider] 发送用户输入成功: ${input}`);
      return true;
    } catch (err) {
      const error = err instanceof Error ? err : new Error(String(err));
      console.error("[ClaudeProvider] 发送消息失败:", error);
      vscode.window.showErrorMessage(`发送消息失败: ${error.message}`);
      return false;
    }
  }

  // 轻量级的视图解析方法
  resolveWebviewView(
    webviewView: vscode.WebviewView,
    _context: vscode.WebviewViewResolveContext,
    _token: vscode.CancellationToken,
  ): void | Thenable<void> {
    this._webviewView = webviewView;
    this._webview = webviewView.webview;

    console.log("[ClaudeProvider] 开始解析webview视图");
    
    // 绑定webview到协议
    this.webviewProtocol.webview = webviewView.webview;

    // 使用PanelProvider适配器
    this._panelProvider.showInWebview(webviewView.webview, webviewView);

    // 设置webview选项（简化版本，只使用生产环境配置）
    const webviewOptions = {
      enableScripts: true,
      localResourceRoots: [
        this.extensionContext.extensionUri,
        vscode.Uri.joinPath(this.extensionContext.extensionUri, "claude-gui")
      ],
      enableCommandUris: true
    };
    
    webviewView.webview.options = webviewOptions;
    console.log("[ClaudeProvider] Webview选项设置完成:", webviewOptions);

    // 监听主题变化
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (e.affectsConfiguration("workbench.colorTheme")) {
        this._postMessage({ type: "setTheme", theme: getTheme() });
      }
    });

    // 设置消息监听器 - 处理来自claude-code-gui前端的消息
    webviewView.webview.onDidReceiveMessage(async (message) => {
      try {
        console.log("[ClaudeProvider] 收到前端消息:", message);
        
        // 首先处理共享状态消息
        const stateManager = SharedStateManager.getInstance();
        switch (message.type) {
          case "getLoginInfo":
            webviewView.webview.postMessage({
              type: "loginInfo",
              data: stateManager.getLoginInfo()
            });
            return;
          case "getConfig":
            webviewView.webview.postMessage({
              type: "config",
              data: stateManager.getConfig()
            });
            return;
          case "setLoginInfo":
            stateManager.setLoginInfo(message.data);
            return;
          case "setConfig":
            stateManager.setConfig(message.data);
            return;
          case "sendMessage":
            // 处理前端发送的用户消息（来自claude-code-gui原生协议）
            if (message.message) {
              console.log("[ClaudeProvider] 处理前端sendMessage，内容:", message.message);
              
              // 使用原生协议格式处理
              await this._handleFrontendMessage(
                message.message, 
                message.planMode, 
                message.thinkingMode
              );
            }
            return;
          case "stopGeneration":
            // 处理停止生成的请求
            await this._claudeService.stopProcess();
            return;
          case "ready":
            // 前端准备就绪
            console.log("[ClaudeProvider] 前端已准备就绪");
            this._isWebviewReady = true;
            return;
          case "error":
            console.error("[ClaudeProvider] 前端错误:", message.error);
            return;
          case "log":
            console.log("[ClaudeProvider] 前端日志:", message.data);
            return;
        }

        // 使用本地消息处理器处理其他消息
        await this._handleMessage(message);
      } catch (err) {
        console.error("[ClaudeProvider] 处理消息失败:", err);
      }
    });

    // 加载内容
    const htmlContent = this._getClaudeGUIHtml(webviewView.webview);
    console.log("[ClaudeProvider] 设置HTML内容，长度:", htmlContent.length);
    webviewView.webview.html = htmlContent;
    
    // 延迟设置就绪状态，确保前端有足够时间加载
    setTimeout(() => {
      this._isWebviewReady = true;
      console.log("[ClaudeProvider] Webview准备就绪");
    }, 2000);
  }

  // 生成Claude GUI的HTML内容（简化版本，只使用生产环境）
  private _getClaudeGUIHtml(webview: vscode.Webview): string {
    const extensionUri = getExtensionUri();
    const claudeCodeGuiRoot = vscode.Uri.joinPath(extensionUri, "claude-gui");
    
    console.log("[ClaudeProvider] 生成HTML内容");
    console.log("[ClaudeProvider] claude-code-gui路径:", claudeCodeGuiRoot.fsPath);
    
    const nonce = getNonce();
    
    try {
      const scriptPath = vscode.Uri.joinPath(claudeCodeGuiRoot, "webview/main.js");
      const stylePath = vscode.Uri.joinPath(claudeCodeGuiRoot, "webview/main.css");
      
      // 检查文件是否存在
      const scriptExists = fs.existsSync(scriptPath.fsPath);
      const styleExists = fs.existsSync(stylePath.fsPath);
      
      console.log("[ClaudeProvider] 生产环境资源检查:");
      console.log("[ClaudeProvider] - script存在:", scriptExists, scriptPath.fsPath);
      console.log("[ClaudeProvider] - style存在:", styleExists, stylePath.fsPath);
      
      if (!scriptExists) {
        console.error("[ClaudeProvider] script文件不存在，使用备用方案");
        // 返回一个错误提示页面
        return `<!DOCTYPE html>
        <html lang="en">
          <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Claude Code GUI - 错误</title>
          </head>
          <body>
            <div style="padding: 20px; font-family: Arial, sans-serif;">
              <h2>Claude Code GUI 加载失败</h2>
              <p>找不到构建文件，请确保已运行构建命令：</p>
              <pre>cd claude-code-gui && npm run build</pre>
              <p>或者检查文件路径是否正确。</p>
            </div>
          </body>
        </html>`;
      }
      
      const scriptUri = webview.asWebviewUri(scriptPath).toString();
      const styleUri = styleExists ? webview.asWebviewUri(stylePath).toString() : "";
      
      const stateManager = SharedStateManager.getInstance();
      
      const prodHtml = `<!DOCTYPE html>
      <html lang="en">
        <head>
          <meta charset="UTF-8">
          <meta name="viewport" content="width=device-width, initial-scale=1.0">
          <meta http-equiv="Content-Security-Policy" content="
            default-src 'self';
            script-src 'nonce-${nonce}' 'unsafe-eval' ${webview.cspSource};
            style-src 'nonce-${nonce}' 'unsafe-inline' ${webview.cspSource};
            img-src ${webview.cspSource} data:;
            connect-src 'self' https://open.bigmodel.cn/api/anthropic;
            font-src ${webview.cspSource};
          ">
          <script nonce="${nonce}">
            window.vscode = acquireVsCodeApi();
            window.skipWSLConfig = true;
            window.disableWSLCheck = true;
            window.isWSL = false;
            window.sharedLoginInfo = ${JSON.stringify(stateManager.getLoginInfo() || {})};
            window.sharedConfig = ${JSON.stringify(stateManager.getConfig() || {})};
            window.ide = "vscode";
            window.fullColorTheme = ${JSON.stringify(getTheme())};
            window.claudeMode = true;
          </script>
          ${styleUri ? `<link nonce="${nonce}" href="${styleUri}" rel="stylesheet">` : ""}
          <title>Claude Code GUI</title>
        </head>
        <body>
          <div id="root"></div>
          <script type="module" nonce="${nonce}" src="${scriptUri}"></script>
        </body>
      </html>`;
      
      return prodHtml;
      
    } catch (error) {
      console.error("[ClaudeProvider] 生成HTML时出错:", error);
      return `<!DOCTYPE html>
      <html lang="en">
        <head>
          <meta charset="UTF-8">
          <meta name="viewport" content="width=device-width, initial-scale=1.0">
          <title>Claude Code GUI - 错误</title>
        </head>
        <body>
          <div style="padding: 20px; font-family: Arial, sans-serif;">
            <h2>Claude Code GUI 加载失败</h2>
            <p>生成HTML时发生错误: ${error}</p>
          </div>
        </body>
      </html>`;
    }
  }

  /**
   * 检查用户是否已登录
   */
  private async isLoggedIn(): Promise<boolean> {
    try {
      const sessionInfo = await getControlPlaneSessionInfo(true, false);
      return !!sessionInfo;
    } catch (error) {
      console.error("[ClaudeGUIProvider] 检查登录状态失败:", error);
      return false;
    }
  }

  public async show(): Promise<void> {
    // 检查登录状态
    const loggedIn = await this.isLoggedIn();
    if (!loggedIn) {
      console.log("[ClaudeGUIProvider] 用户未登录，拒绝显示 Claude Code GUI");
      // 静默处理，不显示 GUI
      return;
    }

    if (this._webviewView) {
      this._webviewView.show();
    } else {
      vscode.commands.executeCommand("workbench.view.extension.cann-assist-claude");
    }
  }

  public hide(): void {
    vscode.commands.executeCommand("workbench.action.closeSidebar");
  }
}