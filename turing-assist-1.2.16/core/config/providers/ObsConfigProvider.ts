import request from "request";
import {
    DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
    DEFAULT_CHAT_MODEL_CONFIGS,
    DEFAULT_CODE_REVIEW_MODEL_CONFIG,
    DEFAULT_DOC_GENERATE_MODEL_CONFIG,
    setQuota,
    setUtVal
} from "../default";

export interface ObsConfigResponse {
    models: any[];
    tabAutocompleteModel: any[];
    codeReviewModel: any;
    docGenerateModel: any;
    claudeConfig: any;
    defaultAutoCompleteOpt: any[];
    defaultLanguageBanned: any[];
    utWorkFlowUrl: string;
    quota?: number;
}

export class ObsConfigProvider {
    private obsUrl: string;
    private version?: string;
    private configCache: ObsConfigResponse | null = null;
    private lastSyncTime: number = 0;
    private readonly SYNC_INTERVAL = 24 * 60 * 60 * 1000; // 24小时

    constructor(obsUrl?: string, version?: string) {
        this.obsUrl = obsUrl || 'https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/config.encrypted.json';
        this.version = version;
    }

    async downloadConfig(): Promise<ObsConfigResponse> {
        const headers: Record<string, string> = {"Content-Type": "application/json"};
        if (this.version) {
            headers["X-Plugin-Version"] = this.version;
        }

        const options = {
            url: this.obsUrl,
            method: 'GET',
            headers,
            strictSSL: false,
            timeout: 10000,
        };

        return new Promise((resolve, reject) => {
            request(options, (error, response, body) => {
                if (error) {
                    console.error('[ObsConfigProvider] 下载失败:', error);
                    reject(error);
                    return;
                }

                if (response && response.statusCode !== 200) {
                    console.error(`[ObsConfigProvider] HTTP ${response.statusCode}`);
                    reject(new Error(`HTTP ${response.statusCode}`));
                    return;
                }

                try {
                    const jsonData = JSON.parse(body);
                    console.log('[ObsConfigProvider] 配置下载成功');
                    resolve(jsonData);
                } catch (parseError) {
                    console.error('[ObsConfigProvider] JSON解析失败:', parseError);
                    reject(parseError);
                }
            });
        });
    }

    async loadConfig(forceRefresh: boolean = false): Promise<ObsConfigResponse | null> {
        const now = Date.now();
        
        if (!forceRefresh && this.configCache && (now - this.lastSyncTime) < this.SYNC_INTERVAL) {
            console.log('[ObsConfigProvider] 使用缓存配置');
            return this.configCache;
        }

        try {
            const config = await this.downloadConfig();
            this.configCache = config;
            this.lastSyncTime = now;
            return config;
        } catch (error) {
            console.error('[ObsConfigProvider] 加载配置失败:', error);
            if (this.configCache) {
                console.log('[ObsConfigProvider] 使用缓存配置');
                return this.configCache;
            }
            return null;
        }
    }

    applyConfigToMemory(config: ObsConfigResponse): void {
        console.log('[ObsConfigProvider] 应用配置到内存...');

        if (config.models && Array.isArray(config.models)) {
            const builtInModels = config.models.map((model: any) => ({
                ...model,
                isBuiltIn: true
            }));
            DEFAULT_CHAT_MODEL_CONFIGS.push(...builtInModels);
            console.log(`[ObsConfigProvider] 已添加 ${config.models.length} 个内置聊天模型`);
        }

        if (config.tabAutocompleteModel && Array.isArray(config.tabAutocompleteModel)) {
            const builtInAutocompleteModels = config.tabAutocompleteModel.map((model: any) => ({
                ...model,
                isBuiltIn: true
            }));
            DEFAULT_AUTOCOMPLETE_MODEL_CONFIG.push(...builtInAutocompleteModels);
            console.log(`[ObsConfigProvider] 已添加 ${config.tabAutocompleteModel.length} 个内置自动完成模型`);
        }

        if (config.codeReviewModel) {
            DEFAULT_CODE_REVIEW_MODEL_CONFIG.url = config.codeReviewModel.url;
            DEFAULT_CODE_REVIEW_MODEL_CONFIG.model = config.codeReviewModel.model;
            DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey = config.codeReviewModel.apiKey;
            console.log('[ObsConfigProvider] 已更新代码审查模型');
        }

        if (config.docGenerateModel) {
            DEFAULT_DOC_GENERATE_MODEL_CONFIG.url = config.docGenerateModel.url;
            DEFAULT_DOC_GENERATE_MODEL_CONFIG.model = config.docGenerateModel.model;
            DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey = config.docGenerateModel.apiKey;
            console.log('[ObsConfigProvider] 已更新文档生成模型');
        }

        if (config.utWorkFlowUrl) {
            setUtVal(config.utWorkFlowUrl);
            console.log('[ObsConfigProvider] 已更新UT工作流URL');
        }

        if (config.quota) {
            setQuota(config.quota);
            console.log(`[ObsConfigProvider] 已设置每日token配额: ${config.quota}`);
        }

        console.log('[ObsConfigProvider] 配置应用完成');
    }

    async loadAndApplyConfig(forceRefresh: boolean = false): Promise<boolean> {
        const config = await this.loadConfig(forceRefresh);
        if (config) {
            this.applyConfigToMemory(config);
            return true;
        }
        return false;
    }

    clearCache(): void {
        this.configCache = null;
        this.lastSyncTime = 0;
        console.log('[ObsConfigProvider] 缓存已清除');
    }
}