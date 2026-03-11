import * as vscode from "vscode";
import { SharedStateManager } from "../claude/SharedStateManage";

export interface Agent {
  id: string;
  name: string;
  icon: string;
  description: string;
  commands?: string[]; 
}

export interface AgentConfig {
  id: string;
  name: string;
  icon: string;
  description: string;
  commands: string[];
}

/**
 * 代理管理器 - 管理不同AI代理的切换和状态
 */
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
      commands: [
        "cann-assist.focusCANNASSISTInput",
        "cann-assist.codeReview",
        "cann-assist.docGenerate"
      ]
    },
    {
      id: "claude-code",
      name: "Claude Code",
      icon: "$(comment-discussion)",
      description: "Modern AI-Powered GUI Interface for Claude Code",
      commands: [
        "claude-code-gui.openChat",
        "claude-code-gui.focusSidebar"
      ]
    }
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
    this.agentConfigs.forEach(config => {
      this.agents.set(config.id, {
        id: config.id,
        name: config.name,
        icon: config.icon,
        description: config.description,
        commands: config.commands
      });
    });
  }
  /**
   * ✅ 注册代理（现在只需要ID和基本信息，不需要实际实例）
   */
  public registerAgent(agent: Agent): void {
    // 只需要保存基本信息，不需要实际功能
    this.agents.set(agent.id, {
      id: agent.id,
      name: agent.name,
      icon: agent.icon,
      description: agent.description,
      commands: agent.commands || []
    });
    console.log(`Registered agent: ${agent.name} (${agent.id})`);
  }

  private loadActiveAgent(): void {
    const stateManager = SharedStateManager.getInstance();
    const savedAgent = stateManager.getActiveGUI();
    if (savedAgent && this.agents.has(savedAgent)) {
      this.activeAgent = savedAgent;
    }
  }

  public getActiveAgent(): Agent {
    return this.agents.get(this.activeAgent)!;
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
      // 如果已经是当前agent，直接创建新会话
      await this.createNewSessionForAgent(agentId);
      return true;
    }

    try {
      console.log(`[AgentManager] 开始切换到代理: ${agentId}`);
      
      // 隐藏当前代理的视图
      await this.hideCurrentAgent();
      
      // 添加短暂延迟，确保视图完全隐藏
      await new Promise(resolve => setTimeout(resolve, 300));

      // 切换代理
      this.activeAgent = agentId;
      
      // 保存状态
      const stateManager = SharedStateManager.getInstance();
      stateManager.setActiveGUI(agentId as "cann-assist" | "claude");

      // 显示新代理的视图
      await this.showAgent(agentId);
      
      // 等待GUI完全加载
      await new Promise(resolve => setTimeout(resolve, 800));
      
      // 创建新会话
      await this.createNewSessionForAgent(agentId);

      // 触发事件
      this._onDidChangeAgent.fire(agentId);

      console.log(`[AgentManager] 成功切换到代理: ${agentId}`);
      return true;
    } catch (error) {
      console.error(`[AgentManager] 切换到代理 ${agentId} 失败:`, error);
      vscode.window.showErrorMessage(`切换到 ${this.agents.get(agentId)?.name} 失败: ${error instanceof Error ? error.message : String(error)}`);
      return false;
    }
  }

  /**
   * 为指定agent创建新会话
   */
  private async createNewSessionForAgent(agentId: string): Promise<void> {
    try {
      if (agentId === "cann-assist") {
        // 确保CANN-ASSIST视图是激活的
        await vscode.commands.executeCommand("workbench.view.extension.cann-assist");
        await new Promise(resolve => setTimeout(resolve, 500));
        
        // 尝试创建新会话
        try {
          await vscode.commands.executeCommand("cann-assist.newSession");
        } catch (error) {
          console.warn("[AgentManager] CANN-ASSIST newSession命令失败:", error);
          // 如果命令失败，记录错误但不中断流程
        }
        
      } else if (agentId === "claude-code") {
        // 确保Claude Code视图是激活的
        try {
          await vscode.commands.executeCommand("claude-code-gui.focusSidebar");
          await new Promise(resolve => setTimeout(resolve, 500));
          
          // 尝试创建新会话
          await vscode.commands.executeCommand("claude-code-gui.newSession");
        } catch (error) {
          console.warn("[AgentManager] Claude Code newSession命令失败，尝试openChat:", error);
          await vscode.commands.executeCommand("claude-code-gui.openChat");
          await new Promise(resolve => setTimeout(resolve, 1000));
          await vscode.commands.executeCommand("claude-code-gui.newSession");
        }
      }
      
      console.log(`[AgentManager] 成功为代理 ${agentId} 创建新会话`);
      
    } catch (error) {
      console.error(`[AgentManager] 为代理 ${agentId} 创建新会话失败:`, error);
      vscode.window.showErrorMessage(`创建新会话失败: ${error instanceof Error ? error.message : String(error)}`);
    }
  }

  private async hideCurrentAgent(): Promise<void> {
    const currentAgent = this.getActiveAgent();
    
    // 隐藏当前视图 - 使用正确的命令名称
    if (currentAgent.id === "cann-assist") {
      // 隐藏 CANN-ASSIST 视图
      await vscode.commands.executeCommand("workbench.action.closeSidebar");
    } else if (currentAgent.id === "claude-code") {
      // 隐藏 Claude Code 视图
      await vscode.commands.executeCommand("workbench.action.closeSidebar");
    }
  }

  private async showAgent(agentId: string): Promise<void> {
    const agent = this.agents.get(agentId);
    if (!agent) {
      throw new Error(`Agent ${agentId} not found`);
    }

    // 显示对应的视图
    if (agentId === "cann-assist") {
      // 显示 CANN-ASSIST 视图
      await vscode.commands.executeCommand("workbench.view.extension.cann-assist");
    } else if (agentId === "claude-code") {
      // 显示Claude Code GUI
      console.log("[AgentManager] 显示Claude Code GUI");
      
      // 首先确保侧边栏是打开的
      await vscode.commands.executeCommand("workbench.view.extension.cann-assist", true);
      
      // 然后尝试激活Claude Code视图
      try {
        await vscode.commands.executeCommand("claude-code-gui.focusSidebar");
      } catch (error) {
        console.warn("[AgentManager] Claude Code focusSidebar命令失败，尝试openChat:", error);
        await vscode.commands.executeCommand("claude-code-gui.openChat");
      }
    }

    // 显示切换成功的通知
    vscode.window.showInformationMessage(
      `Switched to ${agent.name}`,
      "Switch Again"
    ).then(selection => {
      if (selection === "Switch Again") {
        this.showQuickPick();
      }
    });
  }

  public async showQuickPick(): Promise<void> {
    const agents = this.getAllAgents();
    const currentAgent = this.getActiveAgent();

    const items = agents.map(agent => ({
      label: `${agent.icon} ${agent.name}`,
      description: agent.description,
      detail: agent.id === currentAgent.id ? "当前激活 (点击创建新会话)" : "点击切换到该AI助手",
      id: agent.id
    }));

    const selected = await vscode.window.showQuickPick(items, {
      placeHolder: "选择AI助手 (当前: " + currentAgent.name + ")",
      title: "切换AI助手"
    });

    if (selected) {
      if (selected.id !== currentAgent.id) {
        const success = await this.switchAgent(selected.id);
        if (success) {
          vscode.window.showInformationMessage(`已切换到 ${selected.label}`);
        }
      } else {
        // 如果选择的是当前agent，直接创建新会话
        await this.createNewSessionForAgent(selected.id);
        vscode.window.showInformationMessage(`已为 ${selected.label} 创建新会话`);
      }
    }
  }

  public getActiveAgentConfig(): AgentConfig | undefined {
    return this.agentConfigs.find(config => config.id === this.activeAgent);
  }

  /**
   * 根据会话模式创建新对话
   * @param sessionMode 会话模式ID
   * @returns 是否成功创建新对话
   */
  public async newSessionWithMode(sessionMode?: string): Promise<boolean> {
    let targetMode = sessionMode;
    
    // 如果没有指定模式，显示选择对话框
    if (!targetMode) {
      const { SessionModeDialog } = await import('../dialogs/SessionModeDialog');
      const dialog = SessionModeDialog.getInstance();
      // 强制显示选择对话框，即使已记住选择
      targetMode = await dialog.showSessionModeDialog(true);
      
      if (!targetMode) {
        return false; // 用户取消
      }
    }
    
    // 如果目标模式与当前模式不同，先切换模式
    if (targetMode !== this.activeAgent) {
      const switchSuccess = await this.switchAgent(targetMode);
      if (!switchSuccess) {
        return false;
      }
    }
    
    // 创建新对话（无论模式是否相同都执行）
    try {
      await this.createNewSessionForAgent(targetMode);
      return true;
    } catch (error) {
      console.error(`Failed to create new session with mode ${targetMode}:`, error);
      vscode.window.showErrorMessage(`创建新对话失败: ${error instanceof Error ? error.message : String(error)}`);
      return false;
    }
  }

  /**
   * 重置会话模式选择
   */
  public async resetSessionModeChoice(): Promise<void> {
    const { SessionModeDialog } = await import('../dialogs/SessionModeDialog');
    const dialog = SessionModeDialog.getInstance();
    dialog.resetRememberedMode();
    vscode.window.showInformationMessage("已重置会话模式选择，下次新建对话时将重新询问");
  }

  public dispose(): void {
    this._onDidChangeAgent.dispose();
  }
}