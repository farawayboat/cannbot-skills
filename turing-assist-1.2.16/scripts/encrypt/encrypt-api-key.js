const crypto = require('crypto');

// 固定密钥（与SecretStorage.ts中的getFixedEncryptionKey相同）
const FIXED_KEY_HEX = '14da1dd57d87f67c286b6eae8f6c841ae19370cc1c86b5bc6c3dd22dec777022';
const FIXED_KEY = Buffer.from(FIXED_KEY_HEX, 'hex');

// 加密参数
const ALGORITHM = 'aes-256-gcm';
const IV_LENGTH = 16;
const SALT_LENGTH = 64;
const TAG_LENGTH = 16;

/**
 * 使用固定密钥进行AES-256-GCM加密
 * @param {string} plaintext - 明文数据
 * @returns {string} base64编码的加密数据
 */
function encryptApiKey(plaintext) {
    const salt = crypto.randomBytes(SALT_LENGTH);
    const iv = crypto.randomBytes(IV_LENGTH);

    const cipher = crypto.createCipheriv(ALGORITHM, FIXED_KEY, iv);

    const encrypted = Buffer.concat([
        cipher.update(plaintext, 'utf8'),
        cipher.final()
    ]);

    const tag = cipher.getAuthTag();

    const result = Buffer.concat([salt, iv, tag, encrypted]);
    return result.toString('base64');
}

// 主函数
function main() {
    const args = process.argv.slice(2);

    if (args.length === 0 || args[0] === '-h' || args[0] === '--help') {
        console.log(`
用法: node encrypt-api-key.js <明文APIKey>

示例:
  node encrypt-api-key.js "sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxx"
  node encrypt-api-key.js sk-test
        `);
        process.exit(0);
    }

    const plaintext = args.join(' ');
    
    if (!plaintext) {
        console.error('错误: 请输入明文API Key');
        process.exit(1);
    }

    const encrypted = encryptApiKey(plaintext);
    console.log('\n加密结果:');
    console.log(encrypted);
}

if (require.main === module) {
    main();
}

module.exports = { encryptApiKey };
