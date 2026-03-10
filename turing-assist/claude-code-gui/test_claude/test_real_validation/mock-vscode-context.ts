// test_real_validation/mock-vscode-context.ts
import * as vscode from 'vscode';

/**
 * Mock VS Code Extension Context for testing ClaudeService
 */
export class MockExtensionContext implements vscode.ExtensionContext {
    private _workspaceState: Map<string, any> = new Map();
    
    // Required properties
    extensionUri: vscode.Uri = vscode.Uri.file('d:\\project\\claude_code_gui');
    extensionPath: string = 'd:\\project\\claude_code_gui';
    environmentVariableCollection: vscode.EnvironmentVariableCollection = {} as any;
    globalState: vscode.Memento = {
        get: <T>(key: string, defaultValue?: T) => {
            return this._workspaceState.get(key) ?? defaultValue;
        },
        update: async (key: string, value: any) => {
            this._workspaceState.set(key, value);
            return undefined;
        }
    };
    logUri: vscode.Uri = vscode.Uri.file('d:\\project\\claude_code_gui\\logs');
    logPath: string = 'd:\\project\\claude_code_gui\\logs';
    storageUri: vscode.Uri | undefined = vscode.Uri.file('d:\\project\\claude_code_gui\\.vscode');
    storagePath: string | undefined = 'd:\\project\\claude_code_gui\\.vscode';
    subscriptions: { dispose(): any }[] = [];
    workspaceState: vscode.Memento = {
        get: <T>(key: string, defaultValue?: T) => {
            return this._workspaceState.get(key) ?? defaultValue;
        },
        update: async (key: string, value: any) => {
            this._workspaceState.set(key, value);
            return undefined;
        }
    };
    
    // Required methods
    asAbsolutePath(relativePath: string): string {
        return 'd:\\project\\claude_code_gui\\' + relativePath;
    }
    
    storageUriPromise: Promise<vscode.Uri | undefined> = Promise.resolve(this.storageUri);
}