import * as vscode from 'vscode';

class Logger {
    private static instance: Logger;
    private channel: vscode.OutputChannel;

    private constructor() {
        this.channel = vscode.window.createOutputChannel("Doc Generate");
    }

    public static getInstance(): Logger {
        if (!Logger.instance) {
            Logger.instance = new Logger();
        }
        return Logger.instance;
    }

    private logShow(message: string): void {
        this.channel.appendLine(`${message}`);
        this.channel.show();
    }

    public show(message: string): void {
        this.logShow(message)
    }

    public getChannel(): vscode.OutputChannel {
        return this.channel;
    }

    public clear(): void {
        this.channel.clear();
    }

    public hide(): void {
        this.channel.hide();
    }
}

export const logger = Logger.getInstance();