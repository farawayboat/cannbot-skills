import * as fs from "fs";
import * as path from "path";
import { codeReviewPipeline } from "./reviewLLMClient";
import { logger } from "./utils/reviewOutputLogger";
import { TimestampManager } from "./utils/timeStampManager";

function saveRespFiles(response: any, fileName: string, baseFilePath: string) {
    const savedFileName: string = `${path.parse(fileName).name}_${TimestampManager.getFormattedTimestamp()}`;
    const savedFilePath = path.resolve(baseFilePath, `${savedFileName}.json`);

    if (response.hasReviewComment) {
        const respContent: string = response.reviewComments;
        fs.writeFileSync(savedFilePath, respContent);
    }
    return savedFilePath;
}

// async function callHWModelartsReview(basePath: string, fileName: string, codeFragment: string) {
//     const url = "http://10.23.146.120:8080/v1";
//     const apiKey = "dummy_api_key";

//     const headers = {
//         "Content-Type": "application/json",
//         "Authorization": `Bearer ${apiKey}`,
//     }

//     const model: string = "qwen3_30b";
//     const message: any = [
//         {
//             role: "system",
//             content: systemPrompt,
//         },
//         {
//             role: "user",
//             content: tempGeneFunc(userQuesTempGenePrefix, codeFragment),
//         }
//     ];

//     const body = {
//         "model": model,
//         "messages": message,
//     };

//     const options = {
//         url: url,
//         method: "POST",
//         headers: headers,
//         body: body,
//         strictSSL: false,
//         verify: false,
//     };

//     try {
//         request(options, (error: any, response, body: string) => {
//             if (response.statusCode !== 200) {
//                 console.log(`请求失败：\n状态码：${response.statusCode}`);
//                 console.log(`返回内容：${response.statusMessage}`);
//             }

//             const jsonFormat = JSON.parse(JSON.stringify(body));
//             saveRespFiles(jsonFormat, fileName, basePath);
//         });
//     } catch (error: any) {
//         console.error(`[ERROR] ${error.message}`);
//     }
// }

function logResults(fileName: string, savedPath: string, timeCost: number, flag: boolean): void {
    const displayFileName = fileName.replace("-", ".");
    const message = `${displayFileName} 检视耗时: ${timeCost}ms${!flag ? '，无检视意见' : `，保存位置：${savedPath}`}`;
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
    const timeCost = Date.now() - startTime;
    const fullSavedPath = saveRespFiles(response, fileName.replace(".", "-"), savedPath);
    logResults(fileName, fullSavedPath, timeCost, response.hasReviewComment);
}