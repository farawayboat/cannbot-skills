import * as vscode from 'vscode';
import { AgentManager } from '../agents/AgentManager';

export class SessionModeDialog {
    private static instance: SessionModeDialog;
    
    private constructor() {}
    
    public static getInstance(): SessionModeDialog {
        if (!SessionModeDialog.instance) {
            SessionModeDialog.instance = new SessionModeDialog();
        }
        return SessionModeDialog.instance;
    }
    
    /**
     * 显示会话模式选择对话框
     * @param forceShow 是否强制显示对话框，忽略已记住的选择
     * @returns 选择的模式ID，如果用户取消则返回undefined
     */
    public async showSessionModeDialog(forceShow = true): Promise<string | undefined> {
        // 检查用户是否已记住选择
        if (!forceShow) {
            const rememberedMode = this.getRememberedMode();
            if (rememberedMode) {
                return rememberedMode;
            }
        }
        
        const agentManager = AgentManager.getInstance();
        const agents = agentManager.getAllAgents();
        const activeAgent = agentManager.getActiveAgent();
        
        // 创建快速选择项
        const quickPickItems = agents.map(agent => ({
            label: `${agent.icon} ${agent.name}`,
            description: agent.description,
            detail: agent.id === activeAgent.id ? "当前默认模式" : undefined,
            id: agent.id
        }));
        
        // 添加"记住选择"选项
        quickPickItems.push({
            label: "$(gear) 设置默认模式",
            description: "设置默认使用的会话模式",
            detail: undefined,
            id: "settings"
        });
        
        const selected = await vscode.window.showQuickPick(quickPickItems, {
            placeHolder: "选择会话模式",
            title: "新建对话 - 选择会话模式"
        });
        
        if (!selected) {
            return undefined; // 用户取消
        }
        
        if (selected.id === "settings") {
            // 显示设置默认模式的对话框
            return this.showDefaultModeDialog();
        }
        
        // 询问是否记住选择
        const rememberChoice = await vscode.window.showQuickPick([
            { label: "记住我的选择", id: "remember" },
            { label: "每次都询问", id: "always-ask" }
        ], {
            placeHolder: "是否记住您的选择？"
        });
        
        if (rememberChoice?.id === "remember") {
            // 保存用户选择
            this.rememberMode(selected.id as string);
        }
        
        return selected.id as string;
    }
    
    /**
     * 显示设置默认模式的对话框
     */
    private async showDefaultModeDialog(): Promise<string | undefined> {
        const agentManager = AgentManager.getInstance();
        const agents = agentManager.getAllAgents();
        
        const quickPickItems = agents.map(agent => ({
            label: `${agent.icon} ${agent.name}`,
            description: agent.description,
            id: agent.id
        }));
        
        const selected = await vscode.window.showQuickPick(quickPickItems, {
            placeHolder: "选择默认会话模式",
            title: "设置默认会话模式"
        });
        
        if (selected) {
            this.rememberMode(selected.id as string);
            vscode.window.showInformationMessage(`已设置默认模式为: ${selected.label}`);
            return selected.id as string;
        }
        
        return undefined;
    }
    
    /**
     * 记住用户选择的模式
     */
    private rememberMode(modeId: string): void {
        const context = vscode.workspace.getConfiguration('cann-assist');
        context.update('defaultSessionMode', modeId, true);
    }
    
    /**
     * 获取记住的模式
     */
    private getRememberedMode(): string | undefined {
        const context = vscode.workspace.getConfiguration('cann-assist');
        return context.get<string>('defaultSessionMode');
    }
    
    /**
     * 重置记住的模式
     */
    public resetRememberedMode(): void {
        const context = vscode.workspace.getConfiguration('cann-assist');
        context.update('defaultSessionMode', undefined, true);
    }
}