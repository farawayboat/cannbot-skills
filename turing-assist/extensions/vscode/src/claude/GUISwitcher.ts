import { spawn } from "child_process";
import { ConfigHandler } from "core/config/ConfigHandler";
import type { ControlPlaneSessionInfo } from "core/control-plane/client.js";
import type { IdeSettings } from "core/index.js";
import {
  ExtensionContext,
  StatusBarAlignment,
  StatusBarItem,
  Uri,
  commands,
  window,
  workspace
} from "vscode";
import { ClaudeGUIWebviewViewProvider } from "./ClaudeGUIWebviewViewProvider";
import { SharedStateManager } from "./SharedStateManage";

/**
 * GUI 切换管理器
 * 非侵入式：独立注册状态栏按钮，不修改 Continue 原有 UI 逻辑
 */
const createVSCodeIDEInstance = () => {
  return {
    // ConfigHandler 必需的方法：获取工作区目录
    getWorkspaceDirs: async () => {
      return workspace.workspaceFolders?.map(folder => folder.uri.fsPath) || [];
    },
    // ConfigHandler 必需的方法：获取 IDE 信息
    getIdeInfo: async () => {
      return {
        ideType: "vscode",
        version: "1.89.0", // 可动态获取：vscode.version
        extensionVersion: "0.1.0"
      };
    },
    // ConfigHandler 必需的方法：打开文件
    openFile: async (uri: string) => {
      await window.showTextDocument(Uri.parse(uri));
    },
    // ConfigHandler 必需的方法：打开 URL
    openUrl: async (url: string) => {
      await commands.executeCommand("vscode.open", Uri.parse(url));
    },
    // ConfigHandler 必需的方法：获取 IDE 设置
    getIdeSettings: async () => {
      return {
        remoteConfigServerUrl: undefined,
        remoteConfigSyncPeriod: 300,
        userToken: "",
        enableControlServerBeta: false,
        continueTestEnvironment: "none",
        pauseCodebaseIndexOnStart: false
      };
    },
    // 其他可选方法（避免 ConfigHandler 调用时报错）
    showErrorMessage: async (msg: string) => {
      window.showErrorMessage(msg);
    },
    showInformationMessage: async (msg: string) => {
      window.showInformationMessage(msg);
    }
  };
};

export class GUISwitcher {
  private static instance: GUISwitcher;
  private _statusBarItem: StatusBarItem; // 切换按钮
  private _claudeProvider: ClaudeGUIWebviewViewProvider;
  private _context: ExtensionContext;

  private constructor(context: ExtensionContext) {
    this._context = context;
    
    const ideInstance = createVSCodeIDEInstance();

    // 2. 严格匹配你提供的 IdeSettings 结构体定义
    const ideSettings: IdeSettings = {
      remoteConfigServerUrl: undefined,
      remoteConfigSyncPeriod: 300, // 默认值：5 分钟同步一次
      userToken: "",
      enableControlServerBeta: false,
      continueTestEnvironment: "none", // 默认值：none
      pauseCodebaseIndexOnStart: false
    };
    const ideSettingsPromise = Promise.resolve(ideSettings);

    // 3. 参数3：writeLog（空日志函数，不影响核心功能）
    const writeLog = async (text: string): Promise<void> => {
      console.log("[Claude GUI] " + text); // 仅打印到控制台，不写入文件
    };

    // 4. 参数4：sessionInfoPromise（空会话信息）
    const sessionInfoPromise: Promise<ControlPlaneSessionInfo | undefined> = Promise.resolve(undefined);

    // 5. 正确实例化 ConfigHandler（4 个参数完整传递）
    const configHandler = new ConfigHandler(
      ideInstance as any,
      ideSettingsPromise,
      writeLog,
      sessionInfoPromise
    );
    // 转为 Promise（匹配 ClaudeGUIWebviewViewProvider 的参数要求）
    const configHandlerPromise = Promise.resolve(configHandler);
    // 生成 windowId（和 Continue 保持一致）
    const windowId = Date.now().toString();
    
    // 初始化 ClaudeGUIWebviewViewProvider
    this._claudeProvider = new ClaudeGUIWebviewViewProvider(
      configHandlerPromise,
      windowId,
      context
    );
    this._statusBarItem = window.createStatusBarItem(StatusBarAlignment.Right, 100); // 优先级高于 Open settings
    this.init();
  }

  /** 单例初始化 */
  public static init(context: ExtensionContext): GUISwitcher {
    if (!this.instance) {
      this.instance = new GUISwitcher(context);
    }
    return this.instance;
  }

  /** 初始化：注册命令、按钮、Webview */
  private init(): void {
    const stateManager = SharedStateManager.getInstance();

    this._context.subscriptions.push(
      // 注册 cann-assist.show 命令
      commands.registerCommand("cann-assist.show", async () => {
        window.showInformationMessage("Cann-Assist GUI is show");
      }),
      // 注册 cann-assist.hide 命令
      commands.registerCommand("cann-assist.hide", async () => {
        window.showInformationMessage("Cann-Assist GUI is hidden");
      })
    );
    // 1. 注册 Claude GUI 的 Webview Provider
    this._context.subscriptions.push(
      window.registerWebviewViewProvider(
        ClaudeGUIWebviewViewProvider.viewType,
        this._claudeProvider
      )
    );

    // 2. 注册切换 GUI 的命令
    this._context.subscriptions.push(
      commands.registerCommand("cann-assist.switchGUI", async () => {
        const currentGUI = stateManager.getActiveGUI() || "cann-assist";
        if (currentGUI === "cann-assist") {
          // 切换到 Claude GUI
          await this.switchToClaudeGUI();
        } else {
          // 切换到 Continue GUI
          await this.switchToContinueGUI();
        }
      })
    );

    // 3. 初始化切换按钮
    this._statusBarItem.text = `$(switch) ${stateManager.getActiveGUI() || "cann-assist"}`;
    this._statusBarItem.tooltip = "Switch GUI";
    this._statusBarItem.command = "cann-assist.switchGUI";
    this._statusBarItem.show();

    // 4. 初始激活默认 GUI
    const activeGUI = stateManager.getActiveGUI() || "cann-assist";
    if (activeGUI === "claude") {
      this.switchToClaudeGUI();
    } else {
      this.switchToContinueGUI();
    }
  }

  /** 切换到 Claude GUI */
  private async switchToClaudeGUI(): Promise<void> {
    const stateManager = SharedStateManager.getInstance();
    
    // 1. 检查并启动 Claude GUI 的 5174 端口服务
    await this.startClaudeGuiService();

    // 2. 隐藏 Continue GUI（调用 Continue 原有隐藏命令，无侵入）
    await commands.executeCommand("cann-assist.hide"); // 假设 Continue 暴露了 hide 命令，若无则通过 Webview 可见性控制

    // 3. 显示 Claude GUI
    this._claudeProvider.show();

    // 4. 更新状态和按钮文本
    stateManager.setActiveGUI("claude");
    this._statusBarItem.text = "$(switch) claude";
  }

  /** 切换到 Continue GUI */
  private async switchToContinueGUI(): Promise<void> {
    const stateManager = SharedStateManager.getInstance();

    // 1. 隐藏 Claude GUI
    this._claudeProvider.hide();

    // 2. 显示 Continue GUI（调用 Continue 原有显示命令）
    await commands.executeCommand("cann-assist.show"); // 假设 Continue 暴露了 show 命令

    // 3. 更新状态和按钮文本
    stateManager.setActiveGUI("cann-assist");
    this._statusBarItem.text = "$(switch) cann-assist";
  }

  /** 启动 Claude GUI 的 5174 端口服务（非侵入式：独立启动） */
  private async startClaudeGuiService(): Promise<void> {
    const claudeGuiRoot = Uri.joinPath(
      this._context.extensionUri,
      "../../../../claude-code-gui" // 对应 continue 根目录下的 claude-code-gui
    ).fsPath;

    // 启动 claude-code-gui 服务（需确保已安装依赖）
    try {
      const child = spawn("npm", ["run", "dev"], {
        cwd: claudeGuiRoot,
        stdio: "ignore",
        detached: true
      });
      child.unref();
      window.showInformationMessage("Claude GUI service started on port 5174");
    } catch (err) {
      window.showErrorMessage(`Failed to start Claude GUI: ${(err as Error).message}`);
    }
  }
}