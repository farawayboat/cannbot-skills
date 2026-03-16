import request from "request";
import { ModelDescription } from "..";
import {
    DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
    DEFAULT_CHAT_MODEL_CONFIGS,
    DEFAULT_CODE_REVIEW_MODEL_CONFIG,
    DEFAULT_DOC_GENERATE_MODEL_CONFIG,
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

                setUtVal(jsonData.utWorkFlowUrl);
                DEFAULT_CHAT_MODEL_CONFIGS.push(...jsonData.models as ModelDescription[]);
                DEFAULT_AUTOCOMPLETE_MODEL_CONFIG.push(...jsonData.tabAutocompleteModel as ModelDescription[]);
                DEFAULT_CODE_REVIEW_MODEL_CONFIG.url = jsonData.codeReviewModel.url;
                DEFAULT_CODE_REVIEW_MODEL_CONFIG.model = jsonData.codeReviewModel.model;
                DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey = jsonData.codeReviewModel.apiKey;
                DEFAULT_DOC_GENERATE_MODEL_CONFIG.url = jsonData.docGenerateModel.url;
                DEFAULT_DOC_GENERATE_MODEL_CONFIG.model = jsonData.docGenerateModel.model;
                DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey = jsonData.docGenerateModel.apiKey;

                resolve();
            });
        } catch (error: any) {
            console.error(`ERROR: ${error.message}`);
            reject(error);
        }
    });
}