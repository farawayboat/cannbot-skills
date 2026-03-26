import request from "request";
import { ModelDescription } from "..";
import {
    DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
    DEFAULT_CHAT_MODEL_CONFIGS,
    DEFAULT_CODE_REVIEW_MODEL_CONFIG,
    DEFAULT_DOC_GENERATE_MODEL_CONFIG,
    DEFAULT_LANGUAGE_BANNED,
    defaultAutoCompleteOpts,
    setClaudeConfig,
    setUtVal
} from "./default";


export function getServerConfigJson(version?: string) {
    const url = 'https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/config.encrypted.json';

    const headers: Record<string, string> = {"Content-Type": "application/json"};
    if (version) {
        headers["X-Plugin-Version"] = version;
    }
    const options = {
        url: url,
        method: 'GET',
        headers,
        strictSSL: false,
        timeout: 10000, // 添加 10 秒超时
    };

    return new Promise<void>((resolve, reject) => {
        try {
            request(options, (error, response, body) => {
                console.log('[getServerConfigJson] Loading config from:', url);

                // 处理网络错误
                if (error) {
                    console.error(`[getServerConfigJson] 网络请求错误: ${error.message}`);
                    // 网络错误时也要 resolve，不阻塞扩展激活
                    resolve();
                    return;
                }

                // 处理非 200 响应
                if (response && response.statusCode !== 200) {
                    console.error(`[getServerConfigJson] 请求失败，状态码${response.statusCode}，状态消息：${response.statusMessage}`);
                    // 请求失败时也要 resolve，不阻塞扩展激活
                    resolve();
                    return;
                }

                try {
                    const jsonData = JSON.parse(body);

                    console.log('[getServerConfigJson] claudeConfig:', JSON.stringify(jsonData.claudeConfig, null, 2));

                    setUtVal(jsonData.utWorkFlowUrl);
                    defaultAutoCompleteOpts.push(...jsonData.defaultAutoCompleteOpt);
                    DEFAULT_CHAT_MODEL_CONFIGS.push(...jsonData.models as ModelDescription[]);
                    DEFAULT_LANGUAGE_BANNED.push(...jsonData.defaultLanguageBanned);
                    DEFAULT_AUTOCOMPLETE_MODEL_CONFIG.push(...jsonData.tabAutocompleteModel as ModelDescription[]);
                    DEFAULT_CODE_REVIEW_MODEL_CONFIG.url = jsonData.codeReviewModel.url;
                    DEFAULT_CODE_REVIEW_MODEL_CONFIG.model = jsonData.codeReviewModel.model;
                    DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey = jsonData.codeReviewModel.apiKey;
                    DEFAULT_DOC_GENERATE_MODEL_CONFIG.url = jsonData.docGenerateModel.url;
                    DEFAULT_DOC_GENERATE_MODEL_CONFIG.model = jsonData.docGenerateModel.model;
                    DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey = jsonData.docGenerateModel.apiKey;

                    if (jsonData.claudeConfig) {
                        setClaudeConfig(jsonData.claudeConfig);
                        console.log('[getServerConfigJson] claudeConfig set to memory');
                    }
                } catch (parseError: any) {
                    console.error(`[getServerConfigJson] JSON 解析错误: ${parseError.message}`);
                }

                resolve();
            });
        } catch (error: any) {
            console.error(`[getServerConfigJson] ERROR: ${error.message}`);
            // 即使发生异常也要 resolve，不阻塞扩展激活
            resolve();
        }
    });
}