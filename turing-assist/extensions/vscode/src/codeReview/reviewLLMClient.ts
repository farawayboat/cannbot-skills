import { DEFAULT_CODE_REVIEW_MODEL_CONFIG } from "core/config/default";
import OpenAI from "openai";
import {
    ANALYSIS_AGENT_PROMPT,
    CHECK_AGENT_PROMPT,
    REVIEW_AGENT_PROMPT,
    USER_CODE_MARKER,
} from "./prompt/prompt";

import * as fs from "fs";
import { logger } from "./utils/reviewOutputLogger";



interface AnalysisResult {
    hasReviewStart: boolean;
    analysisReport: string;
}

interface ReviewResult {
    hasReviewComment: boolean;
    reviewComments?: string;
}


function parseAndCleanJSONResponse(response: string): any {
    let newResponse = response.trim();
    newResponse = newResponse.replace(/```json\s*/g, '');
    newResponse = newResponse.replace(/```\s*/g, '');
    
    try {
        const parsedResponse = JSON.parse(newResponse) as any;
        
        const result: ReviewResult = {
            hasReviewComment: parsedResponse.has_review_comment,
            ...(parsedResponse.has_review_comment && {
                reviewComments: parsedResponse.review_comments.map((comment: any) => ({
                    line: comment.line,
                    review_comment: comment.review_comment || comment.comment || '',
                    severity: comment.severity,
                    categories: Array.isArray(comment.categories) 
                                ? comment.categories.join(', ') 
                                : (comment.categories || '')
                }))
            })
        };
        return result;
    } catch (error) {
        console.error(`JSON解析失败 - 原始响应:\n, ${response}`);
        console.error(`处理后响应:\n, ${newResponse}`);
        throw new Error(`无法解析检视结果:\n ${(error as Error).message}`);
    }
}

function splitResponse(response: string): { response_1: string; response_2: string } {
    const separatorIndex = response.indexOf('```json');
    
    if (separatorIndex === -1) {
        return { response_1: "", response_2: response.trim() };
    }
    
    const response_1 = response.substring(0, separatorIndex).trim();
    const response_2 = response.substring(separatorIndex).trim();
    
    return { response_1, response_2 };
}
  
export async function codeReviewPipeline(codeFragment: string): Promise<ReviewResult> {
    const CODE = `${USER_CODE_MARKER}\n\`\`\`\n${codeFragment}\n\`\`\``;
    try {
        console.log("开始分析...")
        const analysisContent: string = `${CODE}`
        const analysisResult: AnalysisResult = await callAnalysisAgent(analysisContent);
        
        if (!analysisResult.hasReviewStart) {
            throw new Error('分析报告缺少review_start标志');
        }
        
        console.log("开始检视...")
        const reviewContent: string = `# AnalysisReport: \n${analysisResult.analysisReport}\n\n\n${CODE}`
        const reviewResult: ReviewResult = await callReviewAgent(reviewContent);

        if (!reviewResult.hasReviewComment) {
            console.log('未提出代码检视意见');
            return reviewResult;
        }

        // return reviewResult;
        
        console.log("开始校验...")
        const checkContent: string = `reviewResult:${reviewResult.reviewComments}\n\n\n${CODE}`
        const checkResult: ReviewResult = await callCheckAgent(checkContent);
        
        return checkResult;
    } catch (error) {
        console.error('代码检视失败:', error);
        throw error;
    }
}
  
async function callAnalysisAgent(userPrompt: string): Promise<AnalysisResult> {
    const response = await callLLMClient(ANALYSIS_AGENT_PROMPT, userPrompt);

    return {
        hasReviewStart: response.includes('review_start'),
        analysisReport: response
    };
}

async function callReviewAgent(userPrompt: string): Promise<ReviewResult> {   
    const response = await callLLMClient(REVIEW_AGENT_PROMPT, userPrompt);
    const parsedResponse = parseAndCleanJSONResponse(response);

    let newResponse = response.trim();
    newResponse = newResponse.replace(/```json\s*/g, '');
    newResponse = newResponse.replace(/```\s*/g, '');
    fs.writeFileSync("D:\\scx\\ai_assistant\\turing-assist\\manual-testing-sandbox\\test\\out_review\\review.json", newResponse);
    logger.info("检视意见review保存成功");

    return {
        hasReviewComment: parsedResponse.hasReviewComment,
        ...(parsedResponse.hasReviewComment && {
            reviewComments: JSON.stringify(parsedResponse.reviewComments, null, 2)
        })
    }
}
  
async function callCheckAgent(userPrompt: string): Promise<ReviewResult> {
    const response = await callLLMClient(CHECK_AGENT_PROMPT, userPrompt);
    const { response_1, response_2 } =  splitResponse(response);
    const parsedResponse = parseAndCleanJSONResponse(response_2);
    
    return {
        hasReviewComment: parsedResponse.hasReviewComment,
        ...(parsedResponse.hasReviewComment && {
            reviewComments: JSON.stringify(parsedResponse.reviewComments, null, 2)
        })
    }
}

async function callLLMClient(systemPrompt: string, userPrompt: string): Promise<any>  {
    const url = DEFAULT_CODE_REVIEW_MODEL_CONFIG.url;
    const apiKey = DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey;
    const model = DEFAULT_CODE_REVIEW_MODEL_CONFIG.model;

    const client = new OpenAI({
        baseURL: url,
        apiKey: apiKey,
    });

    const message: any = [
        {
            role: "system",
            content: systemPrompt,
        },
        {
            role: "user",
            content: userPrompt,
        }
    ];

    try {
        const response = await client.chat.completions.create({
            model: model,
            messages: message,
        });

        if (!response) {
            console.error('No response received from LLM');
            throw new Error('No response received from LLM');
        }

        const content = response.choices[0]?.message?.content;
        if (!content) {
            throw new Error('No content in LLM response');
        }

        return content
    } catch (error: any) {
        console.log(`状态码：${error.code}`);
        console.error(`[ERROR] ${error.message}`);
        throw error;
    }
}