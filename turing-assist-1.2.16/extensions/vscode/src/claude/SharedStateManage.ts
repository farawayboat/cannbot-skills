import { ExtensionContext, Memento, workspace } from "vscode";

/**
 * 共享状态管理类（登录信息、配置文件）
 */
export class SharedStateManager {
  private static instance: SharedStateManager;
  private globalState: Memento;

  // 状态存储键名（统一命名空间避免冲突）
  private static readonly KEYS = {
    USER_LOGIN: "cann-assist:user-login",
    CONFIG: "cann-assist:config",
    ACTIVE_GUI: "cann-assist:active-gui", // 记录当前激活的GUI（cann-assist/claude-code）
  };

  private constructor(context: ExtensionContext) {
    this.globalState = context.globalState;
  }

  /** 单例初始化 */
  public static init(context: ExtensionContext): SharedStateManager {
    if (!this.instance) {
      this.instance = new SharedStateManager(context);
    }
    return this.instance;
  }

  /** 获取单例实例 */
  public static getInstance(): SharedStateManager {
    if (!this.instance) {
      throw new Error("SharedStateManager 未初始化，请先调用 init 方法");
    }
    return this.instance;
  }

  // ========== 登录信息共享 ==========
  public setLoginInfo(loginInfo: Record<string, any>): void {
    this.globalState.update(SharedStateManager.KEYS.USER_LOGIN, loginInfo);
  }

  public getLoginInfo(): Record<string, any> | undefined {
    return this.globalState.get(SharedStateManager.KEYS.USER_LOGIN);
  }

  // ========== 配置文件共享 ==========
  public setConfig(config: Record<string, any>): void {
    this.globalState.update(SharedStateManager.KEYS.CONFIG, config);
  }

  public getConfig(): Record<string, any> | undefined {
    return this.globalState.get(SharedStateManager.KEYS.CONFIG);
  }

  // ========== 激活的 GUI 状态 ==========
  public setActiveGUI(guiType: "cann-assist" | "claude-code"): void {
    this.globalState.update(SharedStateManager.KEYS.ACTIVE_GUI, guiType);
    Promise.resolve(
      workspace
        .getConfiguration("cann-assist")
        .update("activeGUI", guiType, true),
    ).catch((err: unknown) => console.warn("写入 activeGUI 配置失败:", err));
  }

  public getActiveGUI(): "cann-assist" | "claude-code" {
    console.log(
      "当前激活的 GUI:",
      this.globalState.get(SharedStateManager.KEYS.ACTIVE_GUI),
    );
    // 始终默认返回 CANN-ASSIST
    return this.globalState.get(SharedStateManager.KEYS.ACTIVE_GUI) === "claude-code"
      ? "claude-code"
      : "cann-assist";
  }

  // 重置为默认的 CANN-ASSIST GUI
  public resetToDefault(): void {
    this.globalState.update(SharedStateManager.KEYS.ACTIVE_GUI, "cann-assist");
  }
}