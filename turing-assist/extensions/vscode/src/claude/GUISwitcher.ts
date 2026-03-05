import { ConfigHandler } from "core/config/ConfigHandler";
import type { ControlPlaneSessionInfo } from "core/control-plane/client.js";
import type { IdeSettings } from "core/index.js";
import * as vscode from "vscode";
import { getExtensionVersion } from "../util/util";
import { ClaudeGUIWebviewViewProvider } from "./ClaudeGUIWebviewViewProvider";
import { SharedStateManager } from "./SharedStateManage";
import { getControlPlaneSessionInfo } from "../stubs/WorkOsAuthProvider";

/**
 * GUI 切换管理器
 * 非侵入式：独立注册状态栏按钮，不修改 Continue 原有 UI 逻辑
 */
const createVSCodeIDEInstance = () => {
  return {
    // ConfigHandler 必需的方法：获取工作区目录
    getWorkspaceDirs: async () => {
      return vscode.workspace.workspaceFolders?.map(folder => folder.uri.fsPath) || [];
    },
    // ConfigHandler 必需的方法：获取 IDE 信息
    getIdeInfo: async () => {
      return {
        ideType: "vscode",
        version: vscode.version, // 可动态获取：vscode.version
        extensionVersion: getExtensionVersion()
      };
    },
    // ConfigHandler 必需的方法：打开文件
    openFile: async (uri: string) => {
      await vscode.window.showTextDocument(vscode.Uri.parse(uri));
    },
    // ConfigHandler 必需的方法：打开 URL
    openUrl: async (url: string) => {
      await vscode.commands.executeCommand("vscode.open", vscode.Uri.parse(url));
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
      vscode.window.showErrorMessage(msg);
    },
    showInformationMessage: async (msg: string) => {
      vscode.window.showInformationMessage(msg);
    }
  };
};

export class GUISwitcher {
  private static instance: GUISwitcher;
  private _statusBarItem: vscode.StatusBarItem; // 切换按钮
  private _claudeProvider: ClaudeGUIWebviewViewProvider;
  private _context: vscode.ExtensionContext;

  private constructor(context: vscode.ExtensionContext) {
    this._context = context;
    
    const ideInstance = createVSCodeIDEInstance();
    const ideSettings: IdeSettings = {
      remoteConfigServerUrl: undefined,
      remoteConfigSyncPeriod: 300, // 默认值：5 分钟同步一次
      userToken: "",
      enableControlServerBeta: false,
      continueTestEnvironment: "none", // 默认值：none
      pauseCodebaseIndexOnStart: false
    };
    const ideSettingsPromise = Promise.resolve(ideSettings);

    const writeLog = async (text: string): Promise<void> => {
      console.log("[Claude GUI] " + text); // 仅打印到控制台，不写入文件
    };
    const sessionInfoPromise: Promise<ControlPlaneSessionInfo | undefined> = Promise.resolve(undefined);

    // 正确实例化 ConfigHandler（4 个参数完整传递）
    const configHandler = new ConfigHandler(
      ideInstance as any,
      ideSettingsPromise,
      writeLog,
      sessionInfoPromise
    );
    const configHandlerPromise = Promise.resolve(configHandler);
    const windowId = Date.now().toString();
    
    // 初始化 ClaudeGUIWebviewViewProvider
    this._claudeProvider = new ClaudeGUIWebviewViewProvider(
      configHandlerPromise,
      windowId,
      context
    );
    this._statusBarItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
    this.init();
  }

  /** 单例初始化 */
  public static init(context: vscode.ExtensionContext): GUISwitcher {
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
      vscode.commands.registerCommand("cann-assist.show", async () => {
        vscode.window.showInformationMessage("Cann-Assist GUI is shown");
      }),
      // 注册 cann-assist.hide 命令
      vscode.commands.registerCommand("cann-assist.hide", async () => {
        vscode.window.showInformationMessage("Cann-Assist GUI is hidden");
      })
    );
    // 1. 注册 Claude GUI 的 Webview Provider
    this._context.subscriptions.push(
      vscode.window.registerWebviewViewProvider(
        ClaudeGUIWebviewViewProvider.viewType,
        this._claudeProvider
      )
    );

    // 2. 注册切换 GUI 的命令
    this._context.subscriptions.push(
      vscode.commands.registerCommand("cann-assist.switchGUI", async () => {
        const currentGUI = stateManager.getActiveGUI() || "cann-assist";
        if (currentGUI === "cann-assist") {
          // 切换到 Claude GUI
          console.log("切换到 Claude GUI");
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
    console.log("初始激活 GUI:", activeGUI);
    if (activeGUI === "claude") {
      this.switchToClaudeGUI();
    } else {
      this.switchToContinueGUI();
    }
  }

  /** 检查用户是否已登录 */
  private async isLoggedIn(): Promise<boolean> {
    try {
      const sessionInfo = await getControlPlaneSessionInfo(true, false);
      return !!sessionInfo;
    } catch (error) {
      console.error("[GUISwitcher] 检查登录状态失败:", error);
      return false;
    }
  }

  /** 切换到 Claude GUI */
  private async switchToClaudeGUI(): Promise<void> {
    // 检查登录状态
    const loggedIn = await this.isLoggedIn();
    if (!loggedIn) {
      console.log("[GUISwitcher] 用户未登录，拒绝切换到 Claude GUI");
      // 静默处理，不执行切换
      return;
    }

    const stateManager = SharedStateManager.getInstance();

    try {
      await Promise.resolve(vscode.commands.executeCommand("cann-assist.hide"));
    } catch (err: unknown) {
      console.warn("隐藏 Continue GUI 失败:", err);
    }
    await vscode.commands.executeCommand("workbench.view.extension.cann-assist-claude");
    this._claudeProvider.show();

    // 更新状态和按钮文本
    stateManager.setActiveGUI("claude");
    this._statusBarItem.text = "$(switch) Claude GUI";
  }

  /** 切换到 Continue GUI */
  private async switchToContinueGUI(): Promise<void> {
    const stateManager = SharedStateManager.getInstance();
    this._claudeProvider.hide();
    try {
      await vscode.commands.executeCommand("cann-assist.show");
      await vscode.commands.executeCommand("workbench.view.extension.cann-assist");
    } catch (err: unknown) {
      console.warn("显示 Continue GUI 失败:", err);
    }

    // 更新状态和按钮文本
    stateManager.setActiveGUI("cann-assist");
    this._statusBarItem.text = "$(switch) cann-assist GUI";
  }
}