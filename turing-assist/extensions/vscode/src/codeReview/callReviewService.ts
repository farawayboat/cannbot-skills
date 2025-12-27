import { Telemetry } from "core/util/posthog";
import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { codeReviewService } from "./reviewLLMClient";
import { logger } from "./utils/outputLogger";
import { TimestampManager } from "./utils/timeStampManager";

export function countReviewComments(jsonString: string): number {
    try {
        const items = JSON.parse(jsonString);
        return Array.isArray(items) ? items.length : 0;
    } catch {
        return 0;
    }
}

function saveRespFiles(response: any, fileName: string, baseFilePath: string) {
    const reviewFileName: string = `${path.parse(fileName).name}_${TimestampManager.getFormattedTimestamp()}`;
    const reviewFilePath = path.resolve(baseFilePath, `${reviewFileName}.json`);
    const checkFileName: string = `${path.parse(fileName).name}_${TimestampManager.getFormattedTimestamp()}_check`;
    const checkFilePath = path.resolve(baseFilePath, `${checkFileName}.md`);

    if (response.hasReviewComment) {
        fs.writeFileSync(reviewFilePath, response.reviewComments);
        fs.writeFileSync(checkFilePath, response.checkComments);
    }
    return reviewFilePath;
}

function logResults(fileName: string, reviewCnt: number, savedPath: string, timeCost: number): void {
    const displayFileName = fileName.replace("-", ".");
    const timeCost_ = Number((timeCost / 1000 / 60).toFixed(4));
    const message = `✅ 文件${displayFileName} 检视耗时: ${timeCost_} min${reviewCnt === 0 ? '，无检视意见' : `，共有 ${reviewCnt} 条检视意见`}`;
    logger.info(message);
}

export async function callReviewService(fullFilePath: string, codeFragment: string): Promise<any> {
    const filePath = path.dirname(fullFilePath);
    const fileName = path.basename(fullFilePath);
    const savedPath = path.resolve(filePath, "out");

    if (!fs.existsSync(savedPath)) {
        fs.mkdirSync(savedPath);
    }

    let fullSavedPath: string = "";
    await vscode.window.withProgress({
        location: vscode.ProgressLocation.Notification,
        title: `正在检视文件 ${fileName}  `,
        cancellable: false
    }, async (progress) => {
        progress.report({ increment: 0 });
        logger.info(`⏳ 正在检视文件 ${fileName}...`);
        const startTime = Date.now();

        progress.report({ increment: 30, message: `  加载检视提示词 ...` });
        progress.report({ increment: 60, message: `  发送大模型服务 ...` });
        const response = await codeReviewService(codeFragment);

        let reviewCnt: number = 0;
        if (response.reviewComments) {
            reviewCnt = countReviewComments(response.reviewComments);
        } else {
            reviewCnt = 0;
        }

        Telemetry.capture(
            "codeReview", 
            {
                reviewReqCount: 1,
                allCommentCount: reviewCnt,
                accepted: 0,
                rejected: 0,
            }, 
            true
        );
        
        const timeCost = Date.now() - startTime;

        progress.report({ increment: 90, message: `  保存检视意见 ...` });
        fullSavedPath = saveRespFiles(response, fileName.replace(".", "-"), savedPath);
        logResults(fileName, reviewCnt, fullSavedPath, timeCost);
        progress.report({ increment: 100 });
    });
}