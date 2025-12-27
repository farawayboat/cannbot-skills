import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { execDocGen } from "../docGenerate/docGenerate";
import * as logger_ from "../docGenerate/docGenOutputLogger";
import { addLineNumber } from "./addCodeLines";
import { callReviewService } from "./callReviewService";
import { getServerPrompt } from "./prompt/getServerPrompt";
import { folderReview } from "./reviewTraverse";
import { logger } from "./utils/outputLogger";


export class HandleModeSet {
    protected uri: vscode.Uri | undefined;
    protected editor: vscode.TextEditor | undefined;
    constructor(uri: vscode.Uri, editor: vscode.TextEditor | undefined) {
        this.uri = uri;
        this.editor = editor;
    }

    public static async codeReview(uri: vscode.Uri, editor: vscode.TextEditor | undefined): Promise<any> {
        logger.info(`🚀 ${path.basename(uri.fsPath)}检视任务已创建...`);
        await getServerPrompt();
        // await getPrompt();
        const jsonFilePath = await this.codeProcess(uri, editor, 'Code Review');
        return jsonFilePath;
    }

    public static async docsGen(uri: vscode.Uri, editor: vscode.TextEditor | undefined) {
        logger_.logger.show(`🚀 ${path.basename(uri.fsPath)}文档生成任务已创建...`);
        await this.codeProcess(uri, editor, 'Doc Generate');
    }

    private static async codeProcess(
        uri: vscode.Uri,
        editor: vscode.TextEditor | undefined,
        mode: string
    ): Promise<any> {
        let lineRange: number[] = [];
        const stat = fs.statSync(uri.fsPath);
        if (stat.isFile()) {
            if (editor && editor.document.uri.toString() === uri.toString()) {
                const selection = editor.selection;
                const document = editor.document;
                const filePath = uri.fsPath;
                
                if (!selection.isEmpty) {  // 选中了部分代码
                    const content = document.getText(selection);
                    lineRange = [selection.start.line + 1, selection.end.line + 1];
                    const content_ = addLineNumber(content, lineRange);
                    await this.processor(mode, filePath, content_);
                } else {  // 右键任意位置
                    const content = document.getText();
                    const lineCount = content.split(/\r\n|\n/).length;
                    lineRange = [1, lineCount];
                    const content_ = addLineNumber(content, lineRange);
                    await this.processor(mode, filePath, content_);
                }
            } else {  // 单个文件
                const filePath = uri.fsPath;
                const content = fs.readFileSync(filePath, "utf-8");
                const lineCount = content.split(/\r\n|\n/).length;
                lineRange = [1, lineCount];
                const content_ = addLineNumber(content, lineRange);
                await this.processor(mode, filePath, content_);
            }
        } else {
            if (mode === 'Code Review') {
                await folderReview(uri);  // 对文件夹中的所有文件进行处理
            } else if (mode === 'Doc Generate') {
                await this.processor(mode, uri.fsPath, "");
            } 
        }
    }

    private static async processor(mode: string, filePath: string, content: string): Promise<any> {
        if (mode === 'Code Review') {
            await callReviewService(filePath, content);
        } else if (mode === 'Doc Generate') {
            await execDocGen(filePath);
        } else {
            logger.error(`未知命令: ${mode}` );
        }
    }
}
