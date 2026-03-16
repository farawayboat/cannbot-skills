import { DEFAULT_CODE_REVIEW_MODEL_CONFIG } from "core/config/default";
import OpenAI from "openai";
import { SecretStorageManager } from "../stubs/SecretStorage";
import {
    ANALYSIS_AGENT_PROMPT,
    CHECK_AGENT_PROMPT,
    REVIEW_AGENT_PROMPT,
    USER_CODE_MARKER,
} from "./prompt/prompt";
import { logger } from "./utils/outputLogger";

interface AnalysisResult {
    hasReviewStart: boolean;
    analysisReport: string;
}

interface ReviewResult {
    hasReviewComment: boolean;
    reviewComments?: string;
    checkComments?: string;
}


function parseJSONResponse(response: string): any {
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
  
export async function codeReviewService(codeFragment: string): Promise<ReviewResult> {
    const CODE = `${USER_CODE_MARKER}\n\`\`\`\n${codeFragment}\n\`\`\``;
    try {
        console.log("分析中...")
        const analysisContent: string = `${CODE}`
        const analysisResult: AnalysisResult = await callAnalysisAgent(analysisContent);
        
        if (!analysisResult.hasReviewStart) {
            throw new Error('分析报告缺少review_start标志');
        }
        
        console.log("检视中...")
        const reviewContent: string = `# AnalysisReport: \n${analysisResult.analysisReport}\n\n\n${CODE}`
        const reviewResult: ReviewResult = await callReviewAgent(reviewContent);

        if (!reviewResult.hasReviewComment) {
            console.log('未提出代码检视意见');
            return reviewResult;
        }
        
        console.log("反思中...")
        const checkContent: string = `reviewResult:${reviewResult.reviewComments}\n\n\n${CODE}`
        const checkResult: ReviewResult = await callCheckAgent(checkContent);
        
        console.log("检视结束!")
        return checkResult;
    } catch (error) {
        console.error('代码检视失败:', error);
        logger.error(`代码检视失败:${error}`);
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
    const parsedResponse = parseJSONResponse(response);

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
    const parsedResponse = parseJSONResponse(response_2);

    const checkComments = response_1.split('\n').slice(0, -1).join('\n');

    return {
        hasReviewComment: parsedResponse.hasReviewComment,
        ...(parsedResponse.hasReviewComment && {
            reviewComments: JSON.stringify(parsedResponse.reviewComments, null, 2)
        }),
        checkComments: checkComments
    }
}

async function callLLMClient(systemPrompt: string, userPrompt: string): Promise<any>  {
    const url = DEFAULT_CODE_REVIEW_MODEL_CONFIG.url;
    const model = DEFAULT_CODE_REVIEW_MODEL_CONFIG.model;

    if (!model) {
        throw new Error('DEFAULT_CODE_REVIEW_MODEL_CONFIG.model is not configured');
    }

    let apiKey = DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey;

    if (apiKey === '<API Key>' || !apiKey) {
        const realApiKey = await SecretStorageManager.getPresetApiKey('codeReviewModel');
        if (!realApiKey) {
            throw new Error('无法获取 codeReviewModel 的 API Key，请检查配置');
        }
        apiKey = realApiKey;
    }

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
            model: model as string,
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
        logger.error(`状态码：${error.code}, 错误信息：${error}`);
        throw error;
    }
}