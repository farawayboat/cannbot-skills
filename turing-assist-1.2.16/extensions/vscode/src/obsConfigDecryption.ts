import {
    DEFAULT_CHAT_MODEL_CONFIGS,
    DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
    DEFAULT_CODE_REVIEW_MODEL_CONFIG,
    DEFAULT_DOC_GENERATE_MODEL_CONFIG
} from "core/config/default";
import { SecretStorage } from "./stubs/SecretStorage";
import { isPlaintextApiKey } from "core/config/presetKeys";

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
    } catch (error) {
        console.error("解密云端配置预设API Key失败:", error);
    }
}