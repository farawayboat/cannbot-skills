import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { execDocsGen } from "../docGenerate/docGenerate";
import { callReviewService } from "./callReviewService";
import { folderReview } from "./reviewTraverse";
import { logger } from "./utils/reviewOutputLogger";


export class HandleModeSet {
    protected uri: vscode.Uri | undefined;
    protected editor: vscode.TextEditor | undefined;
    constructor(uri: vscode.Uri, editor: vscode.TextEditor | undefined) {
        this.uri = uri;
        this.editor = editor;
    }

    public static async codeReview(uri: vscode.Uri, editor: vscode.TextEditor | undefined) {
        logger.info(`${path.basename(uri.fsPath)}检视任务已创建...`);
        await this.codeProcess(uri, editor, 'Code Review');
    }

    public static async docsGen(uri: vscode.Uri, editor: vscode.TextEditor | undefined) {
        logger.info(`${path.basename(uri.fsPath)}文档生成任务已创建...`);
        await this.codeProcess(uri, editor, 'Docs Generate');
    }

    private static async codeProcess(
        uri: vscode.Uri,
        editor: vscode.TextEditor | undefined,
        mode: string
    ) {
        const stat = fs.statSync(uri.fsPath);
        if (stat.isFile()) {
            if (editor && editor.document.uri.toString() === uri.toString()) {
                const selection = editor.selection;
                const document = editor.document;
                const filePath = uri.fsPath;
                
                if (!selection.isEmpty) {  // 选中了部分代码
                    const content = document.getText(selection);
                    this.processor(mode, filePath, content);
                } else {  // 右键任意位置
                    const content = document.getText();
                    this.processor(mode, filePath, content);
                }
            } else {  // 单个文件
                const filePath = uri.fsPath;
                const content = fs.readFileSync(filePath, "utf-8");
                this.processor(mode, filePath, content);
            }
        } else {
            if (mode === 'Code Review') {
                folderReview(uri);  // 对文件夹中的所有文件进行处理
            } else if (mode === 'Docs Generate') {
                this.processor(mode, uri.fsPath, "");
            } 
        }
    }

    private static async processor(mode: string, filePath: string, content: string) {
        if (mode === 'Code Review') {
            callReviewService(filePath, content);
        } else if (mode === 'Docs Generate') {
            execDocsGen(filePath);
        } else {
            logger.error(`未知命令: ${mode}` );
        }
    }
}
