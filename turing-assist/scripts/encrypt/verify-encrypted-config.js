// 上传云端前，验证云端加密配置文件是否可用

const path = require('path');

// 明文 API Key 格式模式（与core/config/presetKeys.ts保持一致）
const PLAINTEXT_API_KEY_PATTERNS = [
    'sk-',           // DeepSeek、OpenAI 等
    'sess-',         // 某些会话格式
    'sk-proj-',      // OpenAI 项目密钥
];

/**
 * 检查是否为明文 API Key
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

// 设置环境变量
process.env.USE_LOCAL_ENCRYPTED_CONFIG = 'true';

// 清除require缓存以确保重新加载模块
delete require.cache[require.resolve('../core/config/getServerConfigJson')];
delete require.cache[require.resolve('../core/config/default')];

// 重新加载模块（避免污染全局状态）
const Module = require('module');
const originalRequire = Module.prototype.require;

// 拦截require以捕获default模块的导出
const defaultModulePath = path.join(__dirname, '../core/config/default.js');
let defaultExports = null;

Module.prototype.require = function(id) {
    const result = originalRequire.apply(this, arguments);
    if (id === defaultModulePath || id.endsWith('core/config/default')) {
        defaultExports = result;
    }
    return result;
};

// 导入getServerConfigJson
const { getServerConfigJson } = require('../../core/config/getServerConfigJson');

// 恢复require
Module.prototype.require = originalRequire;

// 现在我们可以访问defaultExports
const {
    DEFAULT_CHAT_MODEL_CONFIGS,
    DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
    DEFAULT_CODE_REVIEW_MODEL_CONFIG,
    DEFAULT_DOC_GENERATE_MODEL_CONFIG
} = defaultExports;

async function runVerification() {
    console.log('=== 验证加密配置加载 ===\n');

    // 1. 检查加密配置文件是否存在
    const encryptedConfigPath = path.join(__dirname, '../config.encrypted.json');
    const fs = require('fs');
    if (!fs.existsSync(encryptedConfigPath)) {
        console.error(`❌ 加密配置文件不存在: ${encryptedConfigPath}`);
        console.log('请先运行: node scripts/encrypt-config.js');
        process.exit(1);
    }
    console.log(`✅ 加密配置文件存在: ${encryptedConfigPath}`);

    // 2. 加载加密配置
    console.log('\n加载加密配置...');
    try {
        await getServerConfigJson();
        console.log('✅ getServerConfigJson() 执行成功');
    } catch (error) {
        console.error(`❌ getServerConfigJson() 失败:`, error.message);
        process.exit(1);
    }

    // 3. 验证配置已加载
    console.log('\n验证配置数据:');

    if (DEFAULT_CHAT_MODEL_CONFIGS && DEFAULT_CHAT_MODEL_CONFIGS.length > 0) {
        console.log(`✅ DEFAULT_CHAT_MODEL_CONFIGS 已加载: ${DEFAULT_CHAT_MODEL_CONFIGS.length} 个模型`);
        for (const model of DEFAULT_CHAT_MODEL_CONFIGS) {
            console.log(`   - ${model.title}: apiKey = ${model.apiKey ? model.apiKey.substring(0, 30) + '...' : 'undefined'}`);

            // 检查 API Key 格式
            if (model.apiKey === '<API Key>') {
                console.log(`     ⚠️  API Key 已被替换为占位符`);
            } else if (model.apiKey && isPlaintextApiKey(model.apiKey)) {
                console.log(`     ⚠️  API Key 为明文 (可能未加密)`);
            } else if (model.apiKey && model.apiKey.length > 100) {
                console.log(`     🔐 检测到加密的API Key (base64, ${model.apiKey.length} 字符)`);
            }
        }
    } else {
        console.log('❌ DEFAULT_CHAT_MODEL_CONFIGS 未加载或为空');
    }

    if (DEFAULT_AUTOCOMPLETE_MODEL_CONFIG && DEFAULT_AUTOCOMPLETE_MODEL_CONFIG.length > 0) {
        console.log(`\n✅ DEFAULT_AUTOCOMPLETE_MODEL_CONFIG 已加载: ${DEFAULT_AUTOCOMPLETE_MODEL_CONFIG.length} 个模型`);
        for (const model of DEFAULT_AUTOCOMPLETE_MODEL_CONFIG) {
            console.log(`   - ${model.title}: apiKey = ${model.apiKey}`);
        }
    }

    if (DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey) {
        console.log(`\n✅ DEFAULT_CODE_REVIEW_MODEL_CONFIG 已加载`);
        console.log(`   - apiKey = ${DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey.substring(0, 30)}...`);
        if (DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey.length > 100) {
            console.log(`     🔐 检测到加密的API Key`);
        } else if (isPlaintextApiKey(DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey)) {
            console.log(`     ⚠️  API Key 为明文`);
        }
    }

    if (DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey) {
        console.log(`\n✅ DEFAULT_DOC_GENERATE_MODEL_CONFIG 已加载`);
        console.log(`   - apiKey = ${DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey.substring(0, 30)}...`);
        if (DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey.length > 100) {
            console.log(`     🔐 检测到加密的API Key`);
        } else if (isPlaintextApiKey(DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey)) {
            console.log(`     ⚠️  API Key 为明文`);
        }
    }

    // 4. 验证解密能力
    console.log('\n=== 验证解密能力 ===');
    console.log('\n要测试完整解密流程，请:');
    console.log('1. 在 VS Code 中打开本项目');
    console.log('2. 在调试面板中选择 "Launch Extension"');
    console.log('3. 点击运行按钮 (F5)');
    console.log('4. 在新的 VS Code 窗口中，打开输出面板 (View → Output)');
    console.log('5. 选择 "CANN-ASSIST-BETA" 输出通道');
    console.log('6. 查看解密日志消息:');
    console.log('   - "尝试解密模型 X 的API Key..."');
    console.log('   - "已解密并存储模型API Key: X"');
    console.log('   - "云端配置预设API Key解密完成"');
    console.log('\n验证本地配置文件 (~/.cann-assist/config.json 或 extensions/.cann-assist-debug/config.json)');
    console.log('中的 API Key 应被替换为 "<API Key>" 占位符。');

    // 5. 检查本地调试配置文件
    const debugConfigPath = path.join(__dirname, '../extensions/.cann-assist-debug/config.json');
    if (fs.existsSync(debugConfigPath)) {
        console.log(`\n=== 检查调试配置文件 ===`);
        const debugConfig = JSON.parse(fs.readFileSync(debugConfigPath, 'utf8'));

        let hasPlaceholders = false;
        function checkApiKeys(obj, path = '') {
            if (!obj || typeof obj !== 'object') return;

            if (obj.apiKey === '<API Key>') {
                console.log(`✅ ${path}.apiKey 已替换为占位符`);
                hasPlaceholders = true;
            } else if (obj.apiKey && obj.apiKey.length > 100) {
                console.log(`❌ ${path}.apiKey 仍然是加密字符串 (${obj.apiKey.length} 字符)`);
            } else if (obj.apiKey && isPlaintextApiKey(obj.apiKey)) {
                console.log(`❌ ${path}.apiKey 仍然是明文 (${obj.apiKey.substring(0, 20)}...)`);
            }

            for (const key in obj) {
                if (key !== 'apiKey' && obj[key] && typeof obj[key] === 'object') {
                    checkApiKeys(obj[key], path ? `${path}.${key}` : key);
                }
            }
        }

        checkApiKeys(debugConfig, 'config');

        if (hasPlaceholders) {
            console.log('\n✅ 调试配置文件中已存在占位符，说明之前的解密流程已生效。');
            console.log('   启动扩展时，插件将从 SecretStorage 读取真实的 API Key。');
        }
    }

    console.log('\n=== 验证完成 ===');
    console.log('\n下一步: 按照上述步骤启动扩展调试会话。');
}

runVerification().catch(error => {
    console.error('验证失败:', error);
    process.exit(1);
});