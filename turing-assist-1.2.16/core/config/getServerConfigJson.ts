import { ModelDescription } from "..";
import {
    DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
    DEFAULT_CHAT_MODEL_CONFIGS,
    DEFAULT_CODE_REVIEW_MODEL_CONFIG,
    DEFAULT_DOC_GENERATE_MODEL_CONFIG,
    setQuota,
    setUtVal
} from "./default";

export interface ObsServerConfig {
    utWorkFlowUrl: string;
    models: ModelDescription[];
    tabAutocompleteModel: ModelDescription[];
    codeReviewModel: { url: string; model: string; apiKey: string };
    docGenerateModel: { url: string; model: string; apiKey: string };
    quota?: number;
}

let cachedObsConfig: ObsServerConfig | null = null;

function isBrowser(): boolean {
    return typeof window !== 'undefined' && typeof window.fetch !== 'undefined';
}

export async function getServerConfigJson(version?: string): Promise<ObsServerConfig> {
    const url = 'https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/config.encrypted.json';
    
    try {
        console.log('[getServerConfigJson] Loading config from:', url);
        
        let jsonData: any;
        
        if (isBrowser()) {
            const headers: Record<string, string> = {"Content-Type": "application/json"};
            if (version) {
                headers["X-Plugin-Version"] = version;
            }
            
            const response = await fetch(url, {
                method: 'GET',
                headers,
            });
            
            if (!response.ok) {
                const statusCode = response.status;
                const statusMessage = response.statusText || 'unknown';
                console.error(`请求失败，状态码${statusCode}，状态消息：${statusMessage}`);
                throw new Error(`HTTP ${statusCode}: ${statusMessage}`);
            }
            
            const body = await response.text();
            if (!body) {
                console.error('响应体为空');
                throw new Error('响应体为空');
            }
            
            jsonData = JSON.parse(body);
        } else {
            const request = await import('request');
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
            
            jsonData = await new Promise<any>((resolve, reject) => {
                request.default(options, (error: any, response: any, body: string) => {
                    if (error) {
                        console.error(`网络请求失败: ${error.message}`);
                        reject(error);
                        return;
                    }

                    if (!response || response.statusCode !== 200) {
                        const statusCode = response?.statusCode || 'unknown';
                        const statusMessage = response?.statusMessage || 'unknown';
                        console.error(`请求失败，状态码${statusCode}，状态消息：${statusMessage}`);
                        reject(new Error(`HTTP ${statusCode}: ${statusMessage}`));
                        return;
                    }

                    if (!body) {
                        console.error('响应体为空');
                        reject(new Error('响应体为空'));
                        return;
                    }

                    resolve(JSON.parse(body));
                });
            });
        }

        setUtVal(jsonData.utWorkFlowUrl);
        DEFAULT_CHAT_MODEL_CONFIGS.push(...jsonData.models as ModelDescription[]);
        DEFAULT_AUTOCOMPLETE_MODEL_CONFIG.push(...jsonData.tabAutocompleteModel as ModelDescription[]);
        DEFAULT_CODE_REVIEW_MODEL_CONFIG.url = jsonData.codeReviewModel.url;
        DEFAULT_CODE_REVIEW_MODEL_CONFIG.model = jsonData.codeReviewModel.model;
        DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey = jsonData.codeReviewModel.apiKey;
        DEFAULT_DOC_GENERATE_MODEL_CONFIG.url = jsonData.docGenerateModel.url;
        DEFAULT_DOC_GENERATE_MODEL_CONFIG.model = jsonData.docGenerateModel.model;
        DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey = jsonData.docGenerateModel.apiKey;
        if (jsonData.quota) {
            setQuota(jsonData.quota);
            console.log(`[getServerConfigJson] 已设置每日token配额: ${jsonData.quota}`);
        }

        cachedObsConfig = jsonData as ObsServerConfig;
        console.log('[getServerConfigJson] Config loaded successfully:', cachedObsConfig);
        return cachedObsConfig;
    } catch (error: any) {
        console.error(`ERROR: ${error.message}`);
        throw error;
    }
}

export function getCachedObsConfig(): ObsServerConfig | null {
    return cachedObsConfig;
}