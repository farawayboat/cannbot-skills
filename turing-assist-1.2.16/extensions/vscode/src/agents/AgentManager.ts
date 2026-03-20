import * as vscode from "vscode";
import { SharedStateManager } from "../claude/SharedStateManage";

export interface Agent {
  id: string;
  name: string;
  icon: string;
  description: string;
  viewId: string;
}

export interface AgentConfig {
  id: string;
  name: string;
  icon: string;
  description: string;
  viewId: string;
}

export class AgentManager {
  private static instance: AgentManager;
  private agents: Map<string, Agent> = new Map();
  private activeAgent: string = "cann-assist";
  private _onDidChangeAgent = new vscode.EventEmitter<string>();
  public readonly onDidChangeAgent = this._onDidChangeAgent.event;

  private readonly agentConfigs: AgentConfig[] = [
    {
      id: "cann-assist",
      name: "CANN-ASSIST",
      icon: "$(rocket)",
      description: "AI assistant for CANN development",
      viewId: "cann-assist.GUIView",
    },
    {
      id: "claude-code",
      name: "Claude Code",
      icon: "$(comment-discussion)",
      description: "Modern AI-Powered GUI Interface for Claude Code",
      viewId: "claude-code-gui.chatView",
    },
  ];

  private constructor() {
    this.initializeAgents();
    this.loadActiveAgent();
  }

  public static getInstance(): AgentManager {
    if (!AgentManager.instance) {
      AgentManager.instance = new AgentManager();
    }
    return AgentManager.instance;
  }

  private initializeAgents(): void {
    for (const config of this.agentConfigs) {
      this.agents.set(config.id, {
        id: config.id,
        name: config.name,
        icon: config.icon,
        description: config.description,
        viewId: config.viewId,
      });
    }
  }

  public registerAgent(agent: Agent): void {
    this.agents.set(agent.id, agent);
    console.log(`Registered agent: ${agent.name} (${agent.id})`);
  }

  private loadActiveAgent(): void {
    this.activeAgent = "cann-assist";
    const stateManager = SharedStateManager.getInstance();
    stateManager.setActiveGUI("cann-assist");
    vscode.commands.executeCommand(
      "setContext",
      "cann-assist.activeGUI",
      "cann-assist",
    );
  }

  public getActiveAgent(): Agent {
    const agent = this.agents.get(this.activeAgent);
    if (!agent) {
      throw new Error(`Active agent ${this.activeAgent} not found`);
    }
    return agent;
  }

  public getAllAgents(): Agent[] {
    return Array.from(this.agents.values());
  }

  public getAgentById(id: string): Agent | undefined {
    return this.agents.get(id);
  }

  public async switchAgent(agentId: string): Promise<boolean> {
    if (!this.agents.has(agentId)) {
      console.error(`Agent ${agentId} not found`);
      return false;
    }

    if (this.activeAgent === agentId) {
      console.log(`Already on agent ${agentId}, creating new session`);
      await this.createNewSessionForAgent(agentId);
      return true;
    }

    try {
      console.log(`[AgentManager] 开始切换到代理: ${agentId}`);

      this.activeAgent = agentId;

      const stateManager = SharedStateManager.getInstance();
      stateManager.setActiveGUI(agentId as "cann-assist" | "claude-code");

      await vscode.commands.executeCommand(
        "setContext",
        "cann-assist.activeGUI",
        agentId,
      );

      await this.showAgent(agentId);

      this._onDidChangeAgent.fire(agentId);

      console.log(`[AgentManager] 成功切换到代理: ${agentId}`);
      return true;
    } catch (error) {
      console.error(`[AgentManager] 切换到代理 ${agentId} 失败:`, error);
      vscode.window.showErrorMessage(
        `切换到 ${this.agents.get(agentId)?.name} 失败: ${error instanceof Error ? error.message : String(error)}`,
      );
      return false;
    }
  }

  private async createNewSessionForAgent(agentId: string): Promise<void> {
    const agent = this.agents.get(agentId);
    if (!agent) {
      console.error(`Agent ${agentId} not found`);
      return;
    }

    try {
      console.log(`[AgentManager] 为代理 ${agentId} 创建新会话...`);

      await this.focusView(agent.viewId);

      if (agentId === "cann-assist") {
        await new Promise((resolve) => setTimeout(resolve, 300));
        try {
          await vscode.commands.executeCommand("cann-assist.newSession");
        } catch (error) {
          console.warn("[AgentManager] CANN-ASSIST newSession命令失败:", error);
        }
      }

      console.log(`[AgentManager] 成功为代理 ${agentId} 创建新会话`);
    } catch (error) {
      console.error(`[AgentManager] 为代理 ${agentId} 创建新会话失败:`, error);
      vscode.window.showErrorMessage(
        `创建新会话失败: ${error instanceof Error ? error.message : String(error)}`,
      );
    }
  }

  private async showAgent(agentId: string): Promise<void> {
    const agent = this.agents.get(agentId);
    if (!agent) {
      throw new Error(`Agent ${agentId} not found`);
    }

    console.log(`[AgentManager] 显示代理: ${agentId}`);

    await vscode.commands.executeCommand(
      "workbench.view.extension.cann-assist",
      true,
    );

    await new Promise((resolve) => setTimeout(resolve, 300));

    await this.focusView(agent.viewId);

    vscode.window
      .showInformationMessage(`Switched to ${agent.name}`, "Switch Again")
      .then((selection) => {
        if (selection === "Switch Again") {
          this.showQuickPick();
        }
      });
  }

  private async focusView(viewId: string): Promise<void> {
    try {
      await vscode.commands.executeCommand(`${viewId}.focus`);
      console.log(`[AgentManager] 成功聚焦视图: ${viewId}`);
    } catch (error) {
      console.warn(
        `[AgentManager] 直接聚焦视图失败，尝试其他方式: ${viewId}`,
        error,
      );
      try {
        await vscode.commands.executeCommand("workbench.action.focusSideBar");
        console.log(`[AgentManager] 通过侧边栏聚焦成功`);
      } catch (error2) {
        console.error(`[AgentManager] 聚焦视图失败:`, error2);
      }
    }
  }

  public async showQuickPick(): Promise<void> {
    const agents = this.getAllAgents();
    const currentAgent = this.getActiveAgent();

    const items = agents.map((agent) => ({
      label: `${agent.icon} ${agent.name}`,
      description: agent.description,
      detail:
        agent.id === currentAgent.id
          ? "当前激活 (点击创建新会话)"
          : "点击切换到该AI助手",
      id: agent.id,
    }));

    const selected = await vscode.window.showQuickPick(items, {
      placeHolder: `选择AI助手 (当前: ${currentAgent.name})`,
      title: "切换AI助手",
    });

    if (selected) {
      if (selected.id !== currentAgent.id) {
        const success = await this.switchAgent(selected.id);
        if (success) {
          vscode.window.showInformationMessage(`已切换到 ${selected.label}`);
        }
      } else {
        await this.createNewSessionForAgent(selected.id);
        vscode.window.showInformationMessage(
          `已为 ${selected.label} 创建新会话`,
        );
      }
    }
  }

  public getActiveAgentConfig(): AgentConfig | undefined {
    return this.agentConfigs.find((config) => config.id === this.activeAgent);
  }

  public async newSessionWithMode(sessionMode?: string): Promise<boolean> {
    let targetMode = sessionMode;

    if (!targetMode) {
      const { SessionModeDialog } = await import(
        "../dialogs/SessionModeDialog"
      );
      const dialog = SessionModeDialog.getInstance();
      targetMode = await dialog.showSessionModeDialog(true);

      if (!targetMode) {
        return false;
      }
    }

    if (targetMode !== this.activeAgent) {
      const switchSuccess = await this.switchAgent(targetMode);
      if (!switchSuccess) {
        return false;
      }
    }

    try {
      await this.createNewSessionForAgent(targetMode);
      return true;
    } catch (error) {
      console.error(
        `Failed to create new session with mode ${targetMode}:`,
        error,
      );
      vscode.window.showErrorMessage(
        `创建新对话失败: ${error instanceof Error ? error.message : String(error)}`,
      );
      return false;
    }
  }

  public async resetSessionModeChoice(): Promise<void> {
    const { SessionModeDialog } = await import("../dialogs/SessionModeDialog");
    const dialog = SessionModeDialog.getInstance();
    dialog.resetRememberedMode();
    vscode.window.showInformationMessage(
      "已重置会话模式选择，下次新建对话时将重新询问",
    );
  }

  public dispose(): void {
    this._onDidChangeAgent.dispose();
  }
}