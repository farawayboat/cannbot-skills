import {
    DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
    DEFAULT_CHAT_MODEL_CONFIGS,
    DEFAULT_CODE_REVIEW_MODEL_CONFIG,
    DEFAULT_DOC_GENERATE_MODEL_CONFIG
} from "core/config/default";
import { getCachedObsConfig } from "core/config/getServerConfigJson";
import { isPlaintextApiKey } from "core/config/presetKeys";
import { replaceMcpTokensFromObs } from "core/config/yaml/default";
import { SecretStorage } from "./stubs/SecretStorage";

let decryptedOAuthSecrets: { vscode: string; codearts: string } | null = null;

async function processPresetModelDecryption(
    model: any,
    secretStorage: SecretStorage
): Promise<void> {
    if (!model.apiKey) {
        return;
    }

    const adapter = {
        title: model.title || model.name,
        apiKey: model.apiKey
    };

    if (isPlaintextApiKey(adapter.apiKey)) {
        console.log(`跳过明文API Key: ${adapter.title}`);
        return;
    }

    // Check if the API key is a placeholder
    if (adapter.apiKey === '<API Key>' || adapter.apiKey === 'None' || !adapter.apiKey) {
        console.log(`跳过占位符API Key: ${adapter.title}`);
        return;
    }

    try {
        const decryptedKey = await secretStorage.decryptWithFixedKeyFromBase64(adapter.apiKey);
        adapter.apiKey = decryptedKey;
        console.log(`解密API Key成功: ${adapter.title}`);
    } catch (error: any) {
        console.error(`解密API Key失败 ${adapter.title}: ${error.message}`);
        // Keep the original encrypted key if decryption fails
        console.log(`保留原始API Key: ${adapter.title}`);
    }

    model.apiKey = adapter.apiKey;
}

async function processOAuthSecretDecryption(
    secretStorage: SecretStorage
): Promise<void> {
    try {
        console.log("开始解密云端配置中的OAuth密钥...");
        const obsConfig = getCachedObsConfig();
        
        if (!obsConfig || !obsConfig.oauth) {
            console.log("云端配置中没有OAuth密钥配置");
            return;
        }

        const oauthConfig = obsConfig.oauth;
        decryptedOAuthSecrets = {
            vscode: await secretStorage.decryptWithFixedKeyFromBase64(oauthConfig.vscode),
            codearts: await secretStorage.decryptWithFixedKeyFromBase64(oauthConfig.codearts)
        };
        
        console.log("OAuth密钥解密完成");
    } catch (error: any) {
        console.error("解密OAuth密钥失败:", error);
        decryptedOAuthSecrets = null;
    }
}

export function getOAuthSecret(platform: 'vscode' | 'codearts'): string | null {
    if (!decryptedOAuthSecrets) {
        console.warn("OAuth密钥未解密，请先调用 decryptServerConfigApiKeys");
        return null;
    }
    return decryptedOAuthSecrets[platform] || null;
}

async function processMcpTokenDecryption(
    secretStorage: SecretStorage
): Promise<void> {
    try {
        console.log("开始解密云端配置中的MCP token...");
        const obsConfig = getCachedObsConfig();
        
        if (!obsConfig || !obsConfig.mcp) {
            console.log("云端配置中没有MCP token配置");
            return;
        }

        const mcpConfig = obsConfig.mcp;
        const decryptedMcpConfig: any = {};

        if (mcpConfig.zhipu) {
            try {
                decryptedMcpConfig.zhipu = await secretStorage.decryptWithFixedKeyFromBase64(mcpConfig.zhipu);
                console.log("解密Zhipu MCP token成功");
            } catch (error: any) {
                console.error("解密Zhipu MCP token失败:", error.message);
                decryptedMcpConfig.zhipu = mcpConfig.zhipu;
            }
        }

        const obsConfigWithDecryptedMcp = {
            ...obsConfig,
            mcp: decryptedMcpConfig
        };

        replaceMcpTokensFromObs(obsConfigWithDecryptedMcp);
        console.log("MCP token解密完成");
    } catch (error: any) {
        console.error("解密MCP token失败:", error);
    }
}

export async function decryptServerConfigApiKeys(
    secretStorage: SecretStorage
): Promise<void> {
    try {
        console.log("开始解密云端配置中的预设API Key...");

        for (const model of DEFAULT_CHAT_MODEL_CONFIGS) {
            await processPresetModelDecryption(model, secretStorage);
        }

        if (DEFAULT_AUTOCOMPLETE_MODEL_CONFIG && Array.isArray(DEFAULT_AUTOCOMPLETE_MODEL_CONFIG)) {
            for (const model of DEFAULT_AUTOCOMPLETE_MODEL_CONFIG) {
                await processPresetModelDecryption(model, secretStorage);
            }
        }

        const codeReviewModelAdapter = {
            title: 'codeReviewModel',
            apiKey: DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey
        };
        await processPresetModelDecryption(codeReviewModelAdapter, secretStorage);
        DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey = codeReviewModelAdapter.apiKey;

        const docGenerateModelAdapter = {
            title: 'docGenerateModel',
            apiKey: DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey
        };
        await processPresetModelDecryption(docGenerateModelAdapter, secretStorage);
        DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey = docGenerateModelAdapter.apiKey;

        console.log("云端配置预设API Key解密完成");

        await processOAuthSecretDecryption(secretStorage);
        await processMcpTokenDecryption(secretStorage);
    } catch (error) {
        console.error("解密云端配置预设API Key失败:", error);
    }
}