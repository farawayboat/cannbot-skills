/**
 * Claude GUI 全局配置常量
 *
 * 说明：这些是运行时使用的配置值，从配置文件加载后更新
 * 配置缺失时使用默认值（与 CANN-ASSIST 策略一致）
 */

import { ModelConfig } from './configTypes';

// ============================================================================
// Claude CLI 配置
// ============================================================================

export let DEFAULT_CLAUDE_PATH: string = 'claude';

export function setClaudePath(value: string): void {
	DEFAULT_CLAUDE_PATH = value;
}

// ============================================================================
// 模型配置（每个角色独立的配置，支持不同厂商）
// ============================================================================

const DEFAULT_OPUS_CONFIG: ModelConfig = {
	modelId: 'deepseek-chat',
	baseUrl: '',
	apiKey: '',
};

export let OPUS_MODEL_CONFIG: ModelConfig = { ...DEFAULT_OPUS_CONFIG };

export function setOpusModelConfig(config: ModelConfig): void {
	OPUS_MODEL_CONFIG = { ...config };
}

const DEFAULT_SONNET_CONFIG: ModelConfig = {
	modelId: 'qwen3-max',
	baseUrl: '',
	apiKey: '',
};

export let SONNET_MODEL_CONFIG: ModelConfig = { ...DEFAULT_SONNET_CONFIG };

export function setSonnetModelConfig(config: ModelConfig): void {
	SONNET_MODEL_CONFIG = { ...config };
}

const DEFAULT_HAIKU_CONFIG: ModelConfig = {
	modelId: 'glm-5',
	baseUrl: '',
	apiKey: '',
};

export let HAIKU_MODEL_CONFIG: ModelConfig = { ...DEFAULT_HAIKU_CONFIG };

export function setHaikuModelConfig(config: ModelConfig): void {
	HAIKU_MODEL_CONFIG = { ...config };
}

export function getAllModelConfigs() {
	return {
		opus: OPUS_MODEL_CONFIG,
		sonnet: SONNET_MODEL_CONFIG,
		haiku: HAIKU_MODEL_CONFIG,
	};
}

export function getCurrentConfiguration() {
	return {
		claudePath: DEFAULT_CLAUDE_PATH,
		opusModel: OPUS_MODEL_CONFIG.modelId,
		sonnetModel: SONNET_MODEL_CONFIG.modelId,
		haikuModel: HAIKU_MODEL_CONFIG.modelId,
	};
}
