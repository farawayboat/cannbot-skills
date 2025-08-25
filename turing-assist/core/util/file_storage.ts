import * as fs from 'fs';
import * as path from 'path';
import * as vscode from 'vscode';
import { getContinueGlobalPath } from './paths';
export interface CompletionData {
    prompt: string;
    completion: string;
    model: string;
    accepted: boolean;
    id?: string;
}

export class FileDataStorage {
    private static instance: FileDataStorage | null = null;
    private storagePath: string;

    private constructor(context: vscode.ExtensionContext) {
        this.storagePath = path.join(getContinueGlobalPath(), 'completion_data.json');

        this.ensureStorageFile();
    }

    // 初始化单例
    public static initialize(context: vscode.ExtensionContext): FileDataStorage {
        if (!FileDataStorage.instance) {
            FileDataStorage.instance = new FileDataStorage(context);
        }
        return FileDataStorage.instance;
    }

    // 获取单例实例
    public static getInstance(): FileDataStorage {
        if (!FileDataStorage.instance) {
            throw new Error('FileDataStorage has not been initialized. Call initialize() first.');
        }
        return FileDataStorage.instance;
    }

    private ensureStorageFile(): void {
        const dir = path.dirname(this.storagePath);
        if (!fs.existsSync(dir)) {
            fs.mkdirSync(dir, { recursive: true });
        }
        if (!fs.existsSync(this.storagePath)) {
            fs.writeFileSync(this.storagePath, '[]', 'utf-8');
        }
    }

    async saveCompletionData(data: CompletionData): Promise<void> {
        const allData = this.loadData();
        allData.push({
            ...data,
            id: this.generateId()
        });

        await fs.promises.writeFile(
            this.storagePath, 
            JSON.stringify(allData, null, 2), 
            'utf-8'
        );
    }

    loadData(): CompletionData[] {
        try {
            const content = fs.readFileSync(this.storagePath, 'utf-8');
            return JSON.parse(content);
        } catch {
            return [];
        }
    }

    getStoragePath(): string {
        return this.storagePath;
    }

    async clearData(): Promise<void> {
        await fs.promises.writeFile(this.storagePath, '[]', 'utf-8');
    }

    private generateId(): string {
        return Date.now().toString(36) + Math.random().toString(36).substr(2);
    }
}