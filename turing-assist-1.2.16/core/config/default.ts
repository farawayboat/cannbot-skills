import { ConfigYaml } from "@continuedev/config-yaml";
import { ModelDescription as CoreModelDescription } from "..";

export const defaultConfig: ConfigYaml = {
  name: "Local Config",
  version: "1.0.0",
  schema: "v1",
  models: [],
};

export interface ModelConfig {
  url?: string;
  model?: string;
  apiKey?: string;
}

export const DEFAULT_CHAT_MODEL_CONFIGS: CoreModelDescription[] = [];

export const DEFAULT_AUTOCOMPLETE_MODEL_CONFIG: CoreModelDescription[] = [];

export const DEFAULT_RERANK_MODEL_CONFIG: CoreModelDescription[] = [];

export const DEFAULT_CODE_REVIEW_MODEL_CONFIG: ModelConfig = {
  url: "",
  model: "",
  apiKey: ""
};

export const DEFAULT_DOC_GENERATE_MODEL_CONFIG: ModelConfig = {
  url: "",
  model: "",
  apiKey: ""
};

export let UTWORKFlOW_BASE_URL: string = "";

export function setUtVal(val: string): void {
  UTWORKFlOW_BASE_URL = val;
}

export let DEFAULT_QUOTA: number = 1000000;

export function setQuota(val: number): void {
  DEFAULT_QUOTA = val;
}

export function getFixedEncryptionKey(): Buffer {
  const FIXED_KEY_HEX = '14da1dd57d87f67c286b6eae8f6c841ae19370cc1c86b5bc6c3dd22dec777022';
  return Buffer.from(FIXED_KEY_HEX, 'hex');
}

export function getBuiltInModels(): string[] {
  return [
    'Qwen3-VL-Rerank',
    'seed-coder-8b',
    'aixcoder_7b_base',
    'Qwen3-Coder-480B-A35B-Instruct',
    'MiniMax-M2.5',
    'Kimi-K2.5',
    'DeepSeek-V3.2',
    'Qwen3-Max',
    'GLM-5'
  ];
}