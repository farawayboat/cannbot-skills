import request from "request";
import { ModelDescription } from "..";
import {
    DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
    DEFAULT_CHAT_MODEL_CONFIGS,
    DEFAULT_CODE_REVIEW_MODEL_CONFIG,
    DEFAULT_DOC_GENERATE_MODEL_CONFIG,
    DEFAULT_LANGUAGE_BANNED,
    DEFAULT_CLAUDE_GUI_CONFIG,
    setClaudeConfig,
    // UTGEN_CONFIG,
    defaultAutoCompleteOpts,
    setUtVal,
    setValue
} from "./default";


export function getServerConfigJson() {
    const url = 'https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/config.json';

    const options = {
        url: url,
        method: 'GET',
        headers: {"Content-Type": "application/json"},
        strictSSL: false,
    };

    return new Promise<void>((resolve, reject) => {
        try {
            request(options, (error, response, body) => {
                console.log('[getServerConfigJson] Loading config from:', url);

                if (response && response.statusCode !== 200) {
                    console.error(`请求失败，状态码${response.statusCode}，状态消息：${response.statusMessage}`);
                    return;
                }

                const jsonData = JSON.parse(body);

                console.log('[getServerConfigJson] claudeConfig:', JSON.stringify(jsonData.claudeConfig, null, 2));

                // UTGEN_CONFIG.url = jsonData.utGen[0].url;
                // UTGEN_CONFIG.model = jsonData.utGen[0].model;
                setValue(jsonData.utGenMaxTokens);
                setUtVal(jsonData.utWorkFlowUrl);
                defaultAutoCompleteOpts.push(...jsonData.defaultAutoCompleteOpt);
                DEFAULT_CHAT_MODEL_CONFIGS.push(...jsonData.models as ModelDescription[]);
                DEFAULT_LANGUAGE_BANNED.push(...jsonData.defaultLanguageBanned)
                DEFAULT_AUTOCOMPLETE_MODEL_CONFIG.push(...jsonData.tabAutocompleteModel as ModelDescription[]);
                DEFAULT_CODE_REVIEW_MODEL_CONFIG.url = jsonData.codeReviewModel.url;
                DEFAULT_CODE_REVIEW_MODEL_CONFIG.model = jsonData.codeReviewModel.model;
                DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey = jsonData.codeReviewModel.apiKey;
                DEFAULT_DOC_GENERATE_MODEL_CONFIG.url = jsonData.docGenerateModel.url;
                DEFAULT_DOC_GENERATE_MODEL_CONFIG.model = jsonData.docGenerateModel.model;
                DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey = jsonData.docGenerateModel.apiKey;

                // 处理 Claude GUI 配置
                if (jsonData.claudeConfig) {
                    setClaudeConfig(jsonData.claudeConfig);
                    console.log('[getServerConfigJson] claudeConfig set to memory');
                }

                resolve();
            });
        } catch (error: any) {
            console.error(`ERROR: ${error.message}`);
            reject(error);
        }
    });
}