import * as vscode from "vscode";
import { CannDoc } from "./cli";

class DocGenManager {
    private static instance: DocGenManager | null = null;
    private currentCLI: CannDoc | null = null;
    private isRunning: boolean = false;
    
    private constructor() {}
    
    public static getInstance(): DocGenManager {
        if (!DocGenManager.instance) {
            DocGenManager.instance = new DocGenManager();
        }
        return DocGenManager.instance;
    }
    
    public async runCLI(filePath: string): Promise<void> {
        if (this.isRunning) {
            const choice = await vscode.window.showWarningMessage(
                '文档生成中，请等待当前文档生成，退出后重试！'
            );

            return;
        }
        
        try {
            this.isRunning = true;
            const cli = new CannDoc();
            this.currentCLI = cli;
            await cli.run(filePath);
        } finally {
            this.currentCLI = null;
            this.isRunning = false;
        }
    }
    
    public async stopCurrentCLI(): Promise<void> {
        if (this.currentCLI) {
            this.currentCLI.exit = true;
            this.currentCLI = null;
        }
        this.isRunning = false;
    }
    
    public getIsRunning(): boolean {
        return this.isRunning;
    }
}

export async function execDocGen(filePath: string): Promise<any> {
    const docGenManager = DocGenManager.getInstance();
    
    if (docGenManager.getIsRunning()) {
        const choice = await vscode.window.showWarningMessage(
            '文档生成中，请等待当前文档生成，退出后重试！'
        );
        
        return;
    }
    
    await docGenManager.runCLI(filePath);
}