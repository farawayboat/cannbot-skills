export const PRESET_MODEL_TITLES = new Set([
    "DeepSeek-R1",
    "DeepSeek-V3",
    "codeReviewModel",
    "docGenerateModel",
    // Claude Code GUI 预设模型（用于 Claude Code GUI 的 opus、sonnet、haiku 角色）
    "opus",
    "sonnet",
    "haiku"
]);

// 明文 API Key 格式模式（用于判断是否需要加密存储）
export const PLAINTEXT_API_KEY_PATTERNS = [
    'sk-',           // DeepSeek、OpenAI 等
    'sess-',         // 某些会话格式
    'sk-proj-',      // OpenAI 项目密钥
    // 智谱 GLM 格式: {32位hex}.{签名}
];

/**
 * 检查是否为明文 API Key
 */
export function isPlaintextApiKey(apiKey: string | undefined): boolean {
    if (!apiKey || apiKey === 'None' || apiKey === '<API Key>') {
        return false;
    }

    // 检查标准前缀
    for (const prefix of PLAINTEXT_API_KEY_PATTERNS) {
        if (apiKey.startsWith(prefix)) {
            return true;
        }
    }

    // 检查智谱 GLM 格式: hex.hex (至少20位hex + 点 + 至少10位)
    const glmPattern = /^[a-f0-9]{20,}\.[a-zA-Z0-9]{10,}$/;
    if (glmPattern.test(apiKey)) {
        return true;
    }

    return false;
}

export function getModelSecretKey(modelTitle: string): string {
    return `model_${modelTitle.replace(/\s+/g, '_')}_api_key`;
}

export function getSecretKeyForModel(modelTitle: string): string {
    return getModelSecretKey(modelTitle);
}

export function isPresetModel(title: string | undefined): boolean {
    return title ? PRESET_MODEL_TITLES.has(title) : false;
}

export function isPresetApiKeyPlaceholder(apiKey: string | undefined): boolean {
    return apiKey === '<API Key>' || false;
}

export function getPresetSecretKeyFromApiKey(
    apiKey: string,
    modelTitle?: string
): string | undefined {
    if (apiKey === '<API Key>' && modelTitle) {
        return getSecretKeyForModel(modelTitle);
    }
    return undefined;
}