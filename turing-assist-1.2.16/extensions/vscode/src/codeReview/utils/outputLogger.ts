import dayjs from 'dayjs';
import * as vscode from 'vscode';

class Logger {
    private static instance: Logger;
    private channel: vscode.OutputChannel;

    private constructor() {
        this.channel = vscode.window.createOutputChannel("Code Review");
    }
    
    private static getLogTime(): string {
        return dayjs(new Date()).format('YYYY-MM-DD HH:mm:ss.SSS');
    }

    public static getInstance(): Logger {
        if (!Logger.instance) {
            Logger.instance = new Logger();
        }
        return Logger.instance;
    }

    private log(level: string, message: string): void {
        const timestamp = Logger.getLogTime();
        this.channel.appendLine(`[${timestamp}] [${level}] ${message}`);
        this.channel.show();
    }

    public info(message: string): void {
        this.log('INFO', message);
    }

    public error(message: string): void {
        this.log('ERROR', message);
    }

    public warn(message: string): void {
        this.log('WARN', message);
    }

    public debug(message: string): void {
        this.log('DEBUG', message);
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