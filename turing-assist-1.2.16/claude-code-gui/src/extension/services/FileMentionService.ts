import * as vscode from "vscode";
import * as fs from "fs";
import * as path from "path";
import { glob } from "glob";
import type { FileItem } from "../../shared/types";

/**
 * 文件读取结果
 */
export interface FileContentResult {
    path: string;
    content: string;
    error?: string;
}

export class FileMentionService {
    private static instance: FileMentionService | null = null;
    private fileCache: Map<string, { files: FileItem[]; timestamp: number }> = new Map();
    private readonly CACHE_TIMEOUT = 30000;
    private readonly MAX_FILES = 50;
    private readonly EXCLUDE_PATTERNS = [
        "**/node_modules/**",
        "**/.git/**",
        "**/dist/**",
        "**/build/**",
        "**/.next/**",
        "**/coverage/**",
        "**/.vscode/**",
        "**/.idea/**",
        "**/*.log",
        "**/package-lock.json",
        "**/yarn.lock",
        "**/pnpm-lock.yaml",
    ];

    private constructor() {}

    public static getInstance(): FileMentionService {
        if (!FileMentionService.instance) {
            FileMentionService.instance = new FileMentionService();
        }
        return FileMentionService.instance;
    }

    public async getFiles(query?: string, directory?: string): Promise<FileItem[]> {
        const workspaceFolder = directory
            ? vscode.workspace.workspaceFolders?.find(f => f.uri.fsPath === directory)
                ?? vscode.workspace.workspaceFolders?.[0]
            : vscode.workspace.workspaceFolders?.[0];
        if (!workspaceFolder) {
            return [];
        }

        const cacheKey = workspaceFolder.uri.toString();
        const cached = this.fileCache.get(cacheKey);

        if (cached && Date.now() - cached.timestamp < this.CACHE_TIMEOUT) {
            if (query) {
                return this.filterFiles(cached.files, query).slice(0, this.MAX_FILES);
            }
            return cached.files.slice(0, this.MAX_FILES);
        }

        const files = await this.loadFiles(workspaceFolder.uri.fsPath);

        this.fileCache.set(cacheKey, {
            files,
            timestamp: Date.now(),
        });

        if (query) {
            return this.filterFiles(files, query).slice(0, this.MAX_FILES);
        }

        return files.slice(0, this.MAX_FILES);
    }

    private async loadFiles(workspacePath: string): Promise<FileItem[]> {
        const files = await glob("**/*", {
            cwd: workspacePath,
            ignore: this.EXCLUDE_PATTERNS,
            nodir: false,
            dot: false,
            absolute: false,
        });

        const fileItems: FileItem[] = files
            .slice(0, 500)
            .map((filePath: string) => {
                const name = filePath.split("/").pop() || filePath;
                const extension = name.includes(".") ? name.split(".").pop() : undefined;
                const isDir = !name.includes(".");

                return {
                    path: filePath,
                    name,
                    type: isDir ? ("directory" as const) : ("file" as const),
                    extension,
                };
            })
            .sort((a, b) => {
                if (a.type === "directory" && b.type !== "directory") return -1;
                if (a.type !== "directory" && b.type === "directory") return 1;
                return a.name.localeCompare(b.name);
            });

        return fileItems;
    }

    private filterFiles(files: FileItem[], query: string): FileItem[] {
        const lowerQuery = query.toLowerCase();
        return files.filter(
            (file) =>
                file.name.toLowerCase().includes(lowerQuery) ||
                file.path.toLowerCase().includes(lowerQuery)
        );
    }

    /**
     * 读取指定文件的内容
     * @param filePath 相对于工作区的文件路径
     * @returns 文件内容结果
     */
    public async readFileContent(filePath: string, directory?: string): Promise<FileContentResult> {
        const workspaceFolder = directory
            ? vscode.workspace.workspaceFolders?.find(f => f.uri.fsPath === directory)
                ?? vscode.workspace.workspaceFolders?.[0]
            : vscode.workspace.workspaceFolders?.[0];
        if (!workspaceFolder) {
            return {
                path: filePath,
                content: "",
                error: "没有找到工作区文件夹",
            };
        }

        const absolutePath = path.join(workspaceFolder.uri.fsPath, filePath);

        try {
            // 检查文件是否存在
            if (!fs.existsSync(absolutePath)) {
                return {
                    path: filePath,
                    content: "",
                    error: "文件不存在",
                };
            }

            // 检查是否是目录
            const stats = fs.statSync(absolutePath);
            if (stats.isDirectory()) {
                return {
                    path: filePath,
                    content: "",
                    error: "这是一个目录，不是文件",
                };
            }

            // 读取文件内容
            const content = fs.readFileSync(absolutePath, "utf-8");
            return {
                path: filePath,
                content,
            };
        } catch (error) {
            return {
                path: filePath,
                content: "",
                error: error instanceof Error ? error.message : String(error),
            };
        }
    }

    /**
     * 批量读取多个文件的内容
     * @param filePaths 相对于工作区的文件路径数组
     * @returns 文件内容结果数组
     */
    public async readFilesContent(filePaths: string[]): Promise<FileContentResult[]> {
        return Promise.all(filePaths.map((path) => this.readFileContent(path)));
    }

    public clearCache(): void {
        this.fileCache.clear();
    }

    public registerFileWatcher(
        callback: (uri: vscode.Uri) => void
    ): vscode.Disposable {
        const watcher = vscode.workspace.createFileSystemWatcher("**/*");

        watcher.onDidChange(callback);
        watcher.onDidCreate(callback);
        watcher.onDidDelete(callback);

        watcher.onDidChange(() => this.clearCache());
        watcher.onDidCreate(() => this.clearCache());
        watcher.onDidDelete(() => this.clearCache());

        return watcher;
    }
}

export default FileMentionService;
