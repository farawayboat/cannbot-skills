/**
 * Claude GUI 配置加载器
 * 从 ~/.cann-assist/config.json 读取 claudeConfig 字段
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

// 本地配置路径（与 CANN-ASSIST 共用）
const CANN_ASSIST_CONFIG_DIR = path.join(os.homedir(), '.cann-assist');
const LOCAL_CONFIG_PATH = path.join(CANN_ASSIST_CONFIG_DIR, 'config.json');

// 文件监听器
let configWatcher: fs.FSWatcher | null = null;
let reloadDebounceTimer: NodeJS.Timeout | null = null;
const RELOAD_DEBOUNCE_MS = 500; // 防抖延迟，避免频繁重载

/**
 * 从本地配置文件读取 claudeConfig
 * 配置由 CANN-ASSIST 在扩展激活时下载并缓存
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
 */
function applyConfig(config: ClaudeGuiConfig): void {
	// 应用 Claude 路径
	if (config.claudePath) {
		setClaudePath(config.claudePath);
	}

	// 应用模型配置（每个角色独立的配置）
	if (config.models) {
		if (config.models.opus) {
			setOpusModelConfig(config.models.opus);
		}
		if (config.models.sonnet) {
			setSonnetModelConfig(config.models.sonnet);
		}
		if (config.models.haiku) {
			setHaikuModelConfig(config.models.haiku);
		}
	}
}

/**
 * 主配置加载函数
 * 从 ~/.cann-assist/config.json 读取 claudeConfig 字段
 * 配置由 CANN-ASSIST 在激活时自动从远程下载并缓存
 */
export async function loadConfiguration(outputChannel?: vscode.OutputChannel): Promise<void> {
	const log = (message: string) => {
		console.log(`[ClaudeConfigLoader] ${message}`);
		if (outputChannel) {
			outputChannel.appendLine(`[ClaudeConfigLoader] ${message}`);
		}
	};

	log('Starting Claude GUI configuration loading...');

	// 从本地 CANN-ASSIST 配置文件中读取 claudeConfig
	const config = loadLocalClaudeConfig();

	if (config) {
		applyConfig(config);
		log('Applied Claude GUI configuration from ~/.cann-assist/config.json');

		// 记录配置详情（不输出敏感信息）
		if (config.claudePath) {
			log(`  claudePath: ${config.claudePath}`);
		}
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
