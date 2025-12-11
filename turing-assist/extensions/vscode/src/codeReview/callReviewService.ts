import * as fs from "fs";
import * as path from "path";
import { codeReviewPipeline } from "./reviewLLMClient";
import { logger } from "./utils/reviewOutputLogger";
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
    const message = `${displayFileName} 检视耗时: ${timeCost}ms${reviewCnt === 0 ? '，无检视意见' : `，共有${reviewCnt}条检视意见保存位置：${savedPath}`}`;
    logger.info(message);
}

export async function callReviewService(fullFilePath: string, codeFragment: string): Promise<any> {
    const filePath = path.dirname(fullFilePath);
    const fileName = path.basename(fullFilePath);
    const savedPath = path.resolve(filePath, "out");

    if (!fs.existsSync(savedPath)) {
        fs.mkdirSync(savedPath);
    }

    logger.info(`正在检视文件${fileName}...`);

    const startTime = Date.now();
    const response = await codeReviewPipeline(codeFragment);

    let reviewCnt: number = 0;
    if (response.reviewComments) {
        reviewCnt = countReviewComments(response.reviewComments);
    } else {
        reviewCnt = 0;
    }
    
    const timeCost = Date.now() - startTime;
    const fullSavedPath = saveRespFiles(response, fileName.replace(".", "-"), savedPath);
    logResults(fileName, reviewCnt, fullSavedPath, timeCost);
}