export const PRESET_MODEL_TITLES = new Set([
    "DeepSeek-R1",
    "DeepSeek-V3",
    "codeReviewModel",
    "docGenerateModel"
]);

export const PLAINTEXT_API_KEY_PATTERNS = [
    'sk-',
    'sess-',
    'sk-proj-',
];

export function isPlaintextApiKey(apiKey: string | undefined): boolean {
    if (!apiKey || apiKey === 'None' || apiKey === '<API Key>') {
        return false;
    }

    for (const prefix of PLAINTEXT_API_KEY_PATTERNS) {
        if (apiKey.startsWith(prefix)) {
            return true;
        }
    }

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