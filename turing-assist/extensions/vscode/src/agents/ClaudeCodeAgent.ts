import * as vscode from "vscode";
import { Agent } from "./AgentManager";

/**
 * Claude Code Agent
 */
export class ClaudeCodeAgent implements Agent {
  id = "claude-code";
  name = "Claude Code";
  icon = "$(code)";
  description = "Modern AI-Powered GUI Interface for Claude Code";
  viewId = "claude-code-gui.chatView";

  private _isActivated = false;
  private _originalActivate:
    | ((context: vscode.ExtensionContext) => void)
    | null = null;
  private _context?: vscode.ExtensionContext;

  constructor(private context: vscode.ExtensionContext) {}

  get commands(): string[] {
    return [];
  }

  public async initialize(): Promise<void> {
    console.log(
      "[ClaudeCodeAgent] Claude Code GUI 已在dynamicImportAndActivate中激活，这里不需要重复操作",
    );
    this._isActivated = true; // 直接标记为已激活
  }

  private async loadClaudeCodeGuiModule(): Promise<any> {
    console.log(
      "[ClaudeCodeAgent] 模块加载已在dynamicImportAndActivate中完成，这里返回空对象",
    );
    return {}; // 返回空对象，因为我们不需要实际加载
  }

  /**
   * 显示初始化错误信息
   */
  private showInitializationError(error: any): void {
    const errorMessage = error instanceof Error ? error.message : String(error);

    vscode.window
      .showErrorMessage(
        `Claude Code GUI 初始化失败: ${errorMessage}`,
        "查看日志",
        "重试",
      )
      .then((selection) => {
        if (selection === "查看日志") {
          vscode.commands.executeCommand("cann-assist.viewLogs");
        } else if (selection === "重试") {
          // 重新尝试初始化
          this.initialize();
        }
      });
  }

  /**
   * 获取代理状态
   */
  public getStatus(): { activated: boolean; error?: string } {
    return {
      activated: this._isActivated,
      error: this._isActivated ? undefined : "未激活",
    };
  }

  /**
   * 显示代理信息
   */
  public showInfo(): void {
    const status = this.getStatus();
    const message = status.activated
      ? `${this.name} 已激活并准备就绪 ✅`
      : `${this.name} 未激活 ❌`;

    vscode.window
      .showInformationMessage(message, "切换代理")
      .then((selection) => {
        if (selection === "切换代理") {
          vscode.commands.executeCommand("cann-assist.switchGUI");
        }
      });
  }
}
