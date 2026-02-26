/**
 * Claude GUI 配置类型定义
 */

import type { ClaudeGuiConfig, ClaudeModelConfig } from "../../../../core/index.d.ts";

export type { ClaudeGuiConfig, ClaudeModelConfig };
export type ModelConfig = ClaudeModelConfig;

export interface RemoteConfig {
	claudeConfig?: ClaudeGuiConfig;
}

export interface LocalConfig {
	version: string;
	lastUpdated: string;
	remoteConfig?: RemoteConfig;
	overrides?: Record<string, unknown>;
}
