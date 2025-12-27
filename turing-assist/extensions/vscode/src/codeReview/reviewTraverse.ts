import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { addLineNumber } from "./addCodeLines";
import { callReviewService } from "./callReviewService";
import { logger } from "./utils/outputLogger";

const EXCLUDE = new Set(['node_modules', '.git', 'dist', 'build', 'out', 'target']);
const MAX_DEPTH = 20;

async function traverseCodeReview(root: string): Promise<void> {
    let processed  = 0;
    let success = 0;
    let failed = 0;

    console.log(`正在检视文件夹: ${root}...`);
    logger.info(`⏳ 正在检视文件夹: ${root}...`);

    await traverseMain(root, 0);

    success = processed - failed;
    logger.info(`文件夹检视完成: 共处理 ${processed} 个文件，成功处理${success}个文件\n`);

    async function traverseMain(curPath: string, curDepth: number): Promise<void> {
        if (curDepth > MAX_DEPTH) return;

        const entries = await fs.promises.readdir(curPath, { withFileTypes: true });
        
        const files = entries
            .filter(entry => entry.isFile())
            .map(entry => path.join(curPath, entry.name));

        const dirs = entries
            .filter(entry => entry.isDirectory())
            .filter(entry => !EXCLUDE.has(entry.name) && !EXCLUDE.has(path.basename(curPath)))
            .map(entry => path.join(curPath, entry.name));

        await Promise.all([
            ...files.map(async filePath => {
                try {
                    const content = await fs.promises.readFile(filePath, 'utf-8');
                    const lineCount = content.split(/\r\n|\n/).length;
                    const lineRange = [1, lineCount];
                    const content_ = addLineNumber(content, lineRange);
                    await callReviewService(filePath, content_);
                } catch {
                    failed++;
                } finally {
                    processed++;
                }
            }),
            ...dirs.map(d => traverseMain(d, curDepth + 1))
        ]);
    }
}

export const folderReview = (uri: vscode.Uri): Promise<any> => traverseCodeReview(uri.fsPath);