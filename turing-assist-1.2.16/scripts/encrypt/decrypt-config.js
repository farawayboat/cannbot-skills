const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

// 固定密钥（与SecretStorage.ts中的getFixedEncryptionKey相同）
const FIXED_KEY_HEX = '14da1dd57d87f67c286b6eae8f6c841ae19370cc1c86b5bc6c3dd22dec777022';
const FIXED_KEY = Buffer.from(FIXED_KEY_HEX, 'hex');

// 解密参数（与SecretStorage.ts相同）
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
 * 使用固定密钥进行AES-256-GCM解密
 * @param {string} encryptedBase64 - base64编码的加密数据（salt + iv + tag + encrypted）
 * @returns {string} 解密后的明文数据
 */
function decryptWithFixedKey(encryptedBase64) {
    // 从base64解码
    const encryptedBuffer = Buffer.from(encryptedBase64, 'base64');

    // 检查数据长度是否足够
    const minLength = SALT_LENGTH + IV_LENGTH + TAG_LENGTH;
    if (encryptedBuffer.length < minLength) {
        throw new Error(`加密数据长度不足: ${encryptedBuffer.length} < ${minLength}`);
    }

    // 提取各部分
    const salt = encryptedBuffer.subarray(0, SALT_LENGTH);
    const iv = encryptedBuffer.subarray(SALT_LENGTH, SALT_LENGTH + IV_LENGTH);
    const tag = encryptedBuffer.subarray(SALT_LENGTH + IV_LENGTH, SALT_LENGTH + IV_LENGTH + TAG_LENGTH);
    const encrypted = encryptedBuffer.subarray(SALT_LENGTH + IV_LENGTH + TAG_LENGTH);

    // 创建decipher
    const decipher = crypto.createDecipheriv(ALGORITHM, FIXED_KEY, iv);

    // 设置认证标签
    decipher.setAuthTag(tag);

    // 解密数据
    let decrypted;
    try {
        decrypted = Buffer.concat([
            decipher.update(encrypted),
            decipher.final()
        ]);
    } catch (error) {
        throw new Error(`解密失败: ${error.message}`);
    }

    return decrypted.toString('utf8');
}

/**
 * 递归处理对象中的apiKey字段进行解密
 * @param {object} obj - 要处理的对象
 * @param {string} keyPath - 当前键的路径（用于日志）
 * @param {boolean} dryRun - 是否为试运行模式（不实际修改）
 * @returns {{success: number, skipped: number, failed: number}} 处理统计
 */
function processApiKeys(obj, keyPath = '', dryRun = false) {
    if (!obj || typeof obj !== 'object') {
        return { success: 0, skipped: 0, failed: 0 };
    }

    let stats = { success: 0, skipped: 0, failed: 0 };

    // 如果是数组，遍历每个元素
    if (Array.isArray(obj)) {
        for (let i = 0; i < obj.length; i++) {
            const itemStats = processApiKeys(obj[i], `${keyPath}[${i}]`, dryRun);
            stats.success += itemStats.success;
            stats.skipped += itemStats.skipped;
            stats.failed += itemStats.failed;
        }
        return stats;
    }

    // 检查当前对象是否有apiKey字段
    if (obj.apiKey !== undefined && obj.apiKey !== null && obj.apiKey !== '') {
        const originalValue = obj.apiKey;

        // 跳过占位符或None
        if (originalValue === 'None' || originalValue === '<API Key>') {
            console.log(`跳过 ${keyPath}.apiKey: "${originalValue}"`);
            stats.skipped++;
            return stats;
        }

        // 如果是明文 API Key（支持多种格式），跳过
        if (isPlaintextApiKey(originalValue)) {
            console.log(`跳过 ${keyPath}.apiKey: 已是明文 (${originalValue.substring(0, 15)}...)`);
            stats.skipped++;
            return stats;
        }

        // 如果是加密的base64字符串（长度>100），进行解密
        if (typeof originalValue === 'string' && originalValue.length > 100) {
            try {
                const decrypted = decryptWithFixedKey(originalValue);
                if (!dryRun) {
                    obj.apiKey = decrypted;
                }
                console.log(`解密 ${keyPath}.apiKey: "${originalValue.substring(0, 30)}..." → "${decrypted.substring(0, 15)}..."`);
                stats.success++;
            } catch (error) {
                console.error(`解密 ${keyPath}.apiKey 失败:`, error.message);
                stats.failed++;
            }
        } else {
            console.log(`跳过 ${keyPath}.apiKey: 未知格式 "${originalValue.substring(0, 30)}..."`);
            stats.skipped++;
        }
        return stats;
    }

    // 递归处理所有属性
    for (const key in obj) {
        if (key !== 'apiKey' && obj[key] && typeof obj[key] === 'object') {
            const childStats = processApiKeys(obj[key], keyPath ? `${keyPath}.${key}` : key, dryRun);
            stats.success += childStats.success;
            stats.skipped += childStats.skipped;
            stats.failed += childStats.failed;
        }
    }

    return stats;
}

/**
 * 主函数
 */
function main() {
    const args = process.argv.slice(2);

    // 解析命令行参数
    let inputPath = path.join(__dirname, '..', '..', 'config.encrypted.json');
    let outputPath = path.join(__dirname, '..', '..', 'config.decrypted.json');
    let dryRun = false;
    let overwrite = false;

    for (let i = 0; i < args.length; i++) {
        const arg = args[i];
        if (arg === '-h' || arg === '--help') {
            console.log(`
用法: node decrypt-config.js [选项]

选项:
  -i, --input <path>      加密配置文件路径 (默认: config.encrypted.json)
  -o, --output <path>     解密输出文件路径 (默认: config.decrypted.json)
  -n, --dry-run           试运行模式，不实际写入文件
  -w, --overwrite         覆盖已存在的输出文件
  -h, --help              显示帮助信息

示例:
  node decrypt-config.js                    # 使用默认路径解密
  node decrypt-config.js -i enc.json -o dec.json  # 指定输入输出路径
  node decrypt-config.js --dry-run          # 试运行，仅验证能否解密
            `);
            process.exit(0);
        } else if (arg === '-i' || arg === '--input') {
            inputPath = args[++i];
        } else if (arg === '-o' || arg === '--output') {
            outputPath = args[++i];
        } else if (arg === '-n' || arg === '--dry-run') {
            dryRun = true;
        } else if (arg === '-w' || arg === '--overwrite') {
            overwrite = true;
        }
    }

    console.log(`读取加密配置文件: ${inputPath}`);

    if (!fs.existsSync(inputPath)) {
        console.error(`配置文件不存在: ${inputPath}`);
        process.exit(1);
    }

    // 读取配置文件
    const configContent = fs.readFileSync(inputPath, 'utf8');
    let config;

    try {
        config = JSON.parse(configContent);
    } catch (error) {
        console.error('解析配置文件失败:', error.message);
        process.exit(1);
    }

    console.log('开始解密API Key...\n');

    // 处理所有apiKey字段
    const stats = processApiKeys(config, 'config', dryRun);

    // 输出统计信息
    console.log('\n=== 解密统计 ===');
    console.log(`成功: ${stats.success}`);
    console.log(`跳过: ${stats.skipped}`);
    console.log(`失败: ${stats.failed}`);

    if (dryRun) {
        console.log('\n试运行模式：未写入文件');
        process.exit(0);
    }

    // 检查输出文件是否已存在
    if (fs.existsSync(outputPath) && !overwrite) {
        console.error(`\n输出文件已存在: ${outputPath}`);
        console.log('如需覆盖，请使用 -w 或 --overwrite 参数');
        process.exit(1);
    }

    // 写入解密后的配置文件
    const decryptedContent = JSON.stringify(config, null, 2);
    fs.writeFileSync(outputPath, decryptedContent, 'utf8');

    console.log(`\n解密完成！`);
    console.log(`输入文件: ${inputPath}`);
    console.log(`输出文件: ${outputPath}`);
    console.log(`\n⚠️  注意：解密后的文件包含明文API Key，请妥善保管，切勿上传到版本控制系统！`);
}

// 执行主函数
if (require.main === module) {
    main();
}

module.exports = {
    decryptWithFixedKey,
    isPlaintextApiKey,
    processApiKeys
};
