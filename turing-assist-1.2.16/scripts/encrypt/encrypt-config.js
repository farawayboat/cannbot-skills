const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

// 固定密钥（与SecretStorage.ts中的getFixedEncryptionKey相同）
const FIXED_KEY_HEX = '14da1dd57d87f67c286b6eae8f6c841ae19370cc1c86b5bc6c3dd22dec777022';
const FIXED_KEY = Buffer.from(FIXED_KEY_HEX, 'hex');

// 加密参数（与SecretStorage.ts相同）
const ALGORITHM = 'aes-256-gcm';
const KEY_LENGTH = 32; // 256 bits
const IV_LENGTH = 16; // 128 bits
const SALT_LENGTH = 64;
const TAG_LENGTH = 16;

// 明文 API Key 格式模式（与core/config/presetKeys.ts保持一致）
const PLAINTEXT_API_KEY_PATTERNS = [
    'sk-',           // DeepSeek、OpenAI 等
    'sess-',         // 某些会话格式
    'sk-proj-',      // OpenAI 项目密钥
];

/**
 * 检查是否为明文 API Key
 * 支持多种 API Key 格式，包括：
 * - sk- 开头 (DeepSeek, OpenAI 等)
 * - sk-proj- 开头 (OpenAI 项目密钥)
 * - 智谱 GLM 格式 (32位hex.签名)
 * @param {string} apiKey - 要检查的 API Key
 * @returns {boolean} 是否为明文 API Key
 */
function isPlaintextApiKey(apiKey) {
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

/**
 * 使用固定密钥进行AES-256-GCM加密
 * @param {string} plaintext - 明文数据
 * @returns {string} base64编码的加密数据（salt + iv + tag + encrypted）
 */
function encryptWithFixedKey(plaintext) {
    // 生成随机salt和iv
    const salt = crypto.randomBytes(SALT_LENGTH);
    const iv = crypto.randomBytes(IV_LENGTH);

    // 创建cipher
    const cipher = crypto.createCipheriv(ALGORITHM, FIXED_KEY, iv);

    // 加密数据
    const encrypted = Buffer.concat([
        cipher.update(plaintext, 'utf8'),
        cipher.final()
    ]);

    // 获取认证标签
    const tag = cipher.getAuthTag();

    // 拼接：salt + iv + tag + encrypted
    const result = Buffer.concat([salt, iv, tag, encrypted]);

    // 返回base64编码
    return result.toString('base64');
}

/**
 * 递归处理对象中的apiKey字段
 * @param {object} obj - 要处理的对象
 * @param {string} keyPath - 当前键的路径（用于日志）
 */
function processApiKeys(obj, keyPath = '') {
    if (!obj || typeof obj !== 'object') {
        return;
    }

    // 如果是数组，遍历每个元素
    if (Array.isArray(obj)) {
        for (let i = 0; i < obj.length; i++) {
            processApiKeys(obj[i], `${keyPath}[${i}]`);
        }
        return;
    }

    // 检查当前对象是否有apiKey字段
    if (obj.apiKey !== undefined && obj.apiKey !== null && obj.apiKey !== '') {
        const originalValue = obj.apiKey;

        // 跳过占位符或None
        if (originalValue === 'None' || originalValue === '<API Key>') {
            console.log(`跳过 ${keyPath}.apiKey: "${originalValue}"`);
            return;
        }

        // 检查是否为明文 API Key（支持多种格式）
        if (isPlaintextApiKey(originalValue)) {
            try {
                const encrypted = encryptWithFixedKey(originalValue);
                obj.apiKey = encrypted;
                console.log(`加密 ${keyPath}.apiKey: "${originalValue.substring(0, 10)}..." → "${encrypted.substring(0, 30)}..."`);
            } catch (error) {
                console.error(`加密 ${keyPath}.apiKey 失败:`, error.message);
            }
        } else {
            console.log(`跳过 ${keyPath}.apiKey: 未知格式或已加密 "${originalValue.substring(0, 20)}..."`);
        }
    }

    // 递归处理所有属性
    for (const key in obj) {
        if (key !== 'apiKey' && obj[key] && typeof obj[key] === 'object') {
            processApiKeys(obj[key], keyPath ? `${keyPath}.${key}` : key);
        }
    }
}

/**
 * 主函数
 */
function main() {
    const configPath = path.join(__dirname, '..', 'config.json');
    const outputPath = path.join(__dirname, '..', 'config.encrypted.json');

    console.log(`读取配置文件: ${configPath}`);

    if (!fs.existsSync(configPath)) {
        console.error(`配置文件不存在: ${configPath}`);
        process.exit(1);
    }

    // 读取配置文件
    const configContent = fs.readFileSync(configPath, 'utf8');
    let config;

    try {
        config = JSON.parse(configContent);
    } catch (error) {
        console.error('解析配置文件失败:', error.message);
        process.exit(1);
    }

    console.log('开始加密API Key...');

    // 处理models数组
    if (config.models && Array.isArray(config.models)) {
        console.log(`处理 ${config.models.length} 个模型`);
        processApiKeys(config.models, 'models');
    }

    // 处理tabAutocompleteModel数组
    if (config.tabAutocompleteModel) {
        const tabModels = Array.isArray(config.tabAutocompleteModel)
            ? config.tabAutocompleteModel
            : [config.tabAutocompleteModel];
        console.log(`处理 ${tabModels.length} 个自动完成模型`);
        processApiKeys(tabModels, 'tabAutocompleteModel');
    }

    // 处理codeReviewModel
    if (config.codeReviewModel) {
        console.log('处理codeReviewModel');
        processApiKeys(config.codeReviewModel, 'codeReviewModel');
    }

    // 处理docGenerateModel
    if (config.docGenerateModel) {
        console.log('处理docGenerateModel');
        processApiKeys(config.docGenerateModel, 'docGenerateModel');
    }

    // 递归处理整个配置（捕获其他可能的apiKey字段）
    console.log('递归检查整个配置文件...');
    processApiKeys(config, 'config');

    // 写入加密后的配置文件
    const encryptedContent = JSON.stringify(config, null, 2);
    fs.writeFileSync(outputPath, encryptedContent, 'utf8');

    console.log(`\n加密完成！`);
    console.log(`原文件: ${configPath}`);
    console.log(`加密后文件: ${outputPath}`);
    console.log(`\n注意：请将 ${outputPath} 上传到云端OBS桶。`);
    console.log(`插件激活时会下载该文件并解密API Key。`);
}

// 执行主函数
if (require.main === module) {
    main();
}

module.exports = {
    encryptWithFixedKey,
    processApiKeys
};