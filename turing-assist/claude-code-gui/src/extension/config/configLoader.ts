/**
 * Claude GUI 配置加载器
 */

import * as fs from 'fs';
import * as os from 'os';
import * as path from 'path';
import * as vscode from 'vscode';

import {
	setClaudePath,
	setHaikuModelConfig,
	setOpusModelConfig,
	setSonnetModelConfig,
} from './configConstants';
import { ClaudeGuiConfig } from './configTypes';
import { getSecretKeyForModel } from '../../../../core/config/presetKeys';

// 导入 SecretStorageManager 用于读取解密的 API Key
let secretStorageGet: ((key: string) => Promise<string | undefined>) | null = null;

/**
 * 设置 SecretStorage getter 函数
 */
export function setSecretStorageGetter(getter: (key: string) => Promise<string | undefined>) {
	secretStorageGet = getter;
}

// Claude Path 从统一内存存储读取的 getter
let claudePathGet: (() => Promise<string>) | null = null;

/**
 * 设置 Claude Path getter 函数
 */
export function setClaudePathGetter(getter: () => Promise<string>) {
	claudePathGet = getter;
}

// 本地配置路径（与 CANN-ASSIST 共用）
const CANN_ASSIST_CONFIG_DIR = path.join(os.homedir(), '.cann-assist');
const LOCAL_CONFIG_PATH = path.join(CANN_ASSIST_CONFIG_DIR, 'config.json');

// 文件监听器
let configWatcher: fs.FSWatcher | null = null;
let reloadDebounceTimer: NodeJS.Timeout | null = null;
const RELOAD_DEBOUNCE_MS = 500; // 防抖延迟，避免频繁重载

/**
 * 从 SecretStorage 读取解密的 API Key
 */
async function getDecryptedApiKey(modelTitle: string): Promise<string> {
	if (!secretStorageGet) {
		console.warn('[ClaudeConfigLoader] SecretStorage getter not set, returning empty API key');
		return '';
	}

	try {
		const secretKey = getSecretKeyForModel(modelTitle);
		const apiKey = await secretStorageGet(secretKey);
		if (apiKey) {
			console.log(`[ClaudeConfigLoader] Retrieved decrypted API key for ${modelTitle}`);
			return apiKey;
		}
		console.warn(`[ClaudeConfigLoader] No API key found in SecretStorage for ${modelTitle}`);
		return '';
	} catch (error) {
		console.error(`[ClaudeConfigLoader] Failed to get API key for ${modelTitle}:`, error);
		return '';
	}
}

/**
 * 从本地配置文件读取 claudeConfig
 */
function loadLocalClaudeConfig(): ClaudeGuiConfig | null {
	try {
		if (fs.existsSync(LOCAL_CONFIG_PATH)) {
			const configData = fs.readFileSync(LOCAL_CONFIG_PATH, 'utf-8');
			const fullConfig = JSON.parse(configData);

			// 提取 claudeConfig 字段
			if (fullConfig.claudeConfig) {
				return fullConfig.claudeConfig as ClaudeGuiConfig;
			}
		}
	} catch (error) {
		console.error('[ClaudeConfigLoader] Failed to load local config:', error);
	}
	return null;
}

/**
 * 应用配置到全局常量
 * 如果 API Key 是占位符，则从 SecretStorage 读取解密后的真实值
 * 注意：claudePath 不再从配置文件读取，而是从统一内存存储读取
 */
async function applyConfig(config: ClaudeGuiConfig): Promise<void> {
	// Claude 路径从统一内存存储读取，不再从配置文件读取
	// 在 loadConfiguration 函数中单独处理

	// 应用模型配置（每个角色独立的配置）
	if (config.models) {
		if (config.models.opus) {
			// 检查是否为占位符，如果是则从 SecretStorage 读取
			let apiKey = config.models.opus.apiKey;
			if (apiKey === '<API Key>' || !apiKey) {
				apiKey = await getDecryptedApiKey('opus');
			}
			setOpusModelConfig({
				...config.models.opus,
				apiKey,
			});
		}
		if (config.models.sonnet) {
			let apiKey = config.models.sonnet.apiKey;
			if (apiKey === '<API Key>' || !apiKey) {
				apiKey = await getDecryptedApiKey('sonnet');
			}
			setSonnetModelConfig({
				...config.models.sonnet,
				apiKey,
			});
		}
		if (config.models.haiku) {
			let apiKey = config.models.haiku.apiKey;
			if (apiKey === '<API Key>' || !apiKey) {
				apiKey = await getDecryptedApiKey('haiku');
			}
			setHaikuModelConfig({
				...config.models.haiku,
				apiKey,
			});
		}
	}
}

/**
 * 主配置加载函数
 * 从 ~/.cann-assist/config.json 读取 claudeConfig 字段
 * 配置由 CANN-ASSIST 在激活时自动从远程下载并缓存
 * API Key 占位符将从 SecretStorage 读取解密后的真实值
 * Claude 路径从统一内存存储读取（自动扫描或用户配置）
 */
export async function loadConfiguration(outputChannel?: vscode.OutputChannel): Promise<void> {
	const log = (message: string) => {
		console.log(`[ClaudeConfigLoader] ${message}`);
		if (outputChannel) {
			outputChannel.appendLine(`[ClaudeConfigLoader] ${message}`);
		}
	};

	log('Starting Claude GUI configuration loading...');

	// 从统一内存存储加载 Claude 路径
	if (claudePathGet) {
		try {
			const claudePath = await claudePathGet();
			setClaudePath(claudePath);
			log(`Loaded Claude path from memory: ${claudePath}`);
		} catch (error) {
			log(`Failed to load Claude path from memory: ${error}`);
			// 使用默认路径
			const defaultPath = process.platform === 'win32' ? 'claude.cmd' : 'claude';
			setClaudePath(defaultPath);
			log(`Using default Claude path: ${defaultPath}`);
		}
	} else {
		log('ClaudePath getter not set, using default path');
		const defaultPath = process.platform === 'win32' ? 'claude.cmd' : 'claude';
		setClaudePath(defaultPath);
	}

	// 从本地 CANN-ASSIST 配置文件中读取 claudeConfig
	const config = loadLocalClaudeConfig();

	if (config) {
		await applyConfig(config);
		log('Applied Claude GUI configuration from ~/.cann-assist/config.json');

		// 记录配置详情（不输出敏感信息）
		if (config.models) {
			log(`  opus model: ${config.models.opus?.modelId || 'default'}`);
			log(`  sonnet model: ${config.models.sonnet?.modelId || 'default'}`);
			log(`  haiku model: ${config.models.haiku?.modelId || 'default'}`);
		}
	} else {
		log('No claudeConfig found, using default configuration');
	}

	log('Configuration loading complete');
}

/**
 * 启动配置文件监听
 * 当 ~/.cann-assist/config.json 文件变化时自动重新加载配置
 */
export function startConfigWatcher(outputChannel?: vscode.OutputChannel): void {
	// 如果已经有监听器，先停止
	if (configWatcher) {
		stopConfigWatcher();
	}

	const log = (message: string) => {
		console.log(`[ClaudeConfigLoader] ${message}`);
		if (outputChannel) {
			outputChannel.appendLine(`[ClaudeConfigLoader] ${message}`);
		}
	};

	try {
		// 检查配置文件是否存在
		if (!fs.existsSync(LOCAL_CONFIG_PATH)) {
			log(`Config file does not exist yet: ${LOCAL_CONFIG_PATH}`);
			log('Watcher will be started when file is created');
			return;
		}

		// 监听配置文件变化
		configWatcher = fs.watch(LOCAL_CONFIG_PATH, { persistent: false }, (eventType) => {
			if (eventType === 'change') {
				log('Config file changed, reloading...');

				// 清除之前的防抖定时器
				if (reloadDebounceTimer) {
					clearTimeout(reloadDebounceTimer);
				}

				// 防抖：等待文件稳定后再重新加载
				reloadDebounceTimer = setTimeout(async () => {
					try {
						await loadConfiguration(outputChannel);
						log('Configuration reloaded successfully');
					} catch (error) {
						log(`Error reloading configuration: ${error}`);
						vscode.window.showErrorMessage(
							`重新加载配置失败: ${error}`
						);
					}
				}, RELOAD_DEBOUNCE_MS);
			}
		});

		log(`Started watching config file: ${LOCAL_CONFIG_PATH}`);
	} catch (error) {
		log(`Failed to start config watcher: ${error}`);
		console.error('[ClaudeConfigLoader] Failed to start config watcher:', error);
	}
}

/**
 * 停止配置文件监听
 */
export function stopConfigWatcher(): void {
	if (configWatcher) {
		configWatcher.close();
		configWatcher = null;
		console.log('[ClaudeConfigLoader] Config watcher stopped');
	}

	if (reloadDebounceTimer) {
		clearTimeout(reloadDebounceTimer);
		reloadDebounceTimer = null;
	}
}
