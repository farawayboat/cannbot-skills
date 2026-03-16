import { ConfigYaml } from "@continuedev/config-yaml";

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

export interface ModelDescription {
  title?: string;
  name?: string;
  model?: string;
  provider?: string;
  apiBase?: string;
  apiKey?: string;
  contextLength?: number;
  completionOptions?: any;
  roles?: string[];
}

export const DEFAULT_CHAT_MODEL_CONFIGS: ModelDescription[] = [];

export const DEFAULT_AUTOCOMPLETE_MODEL_CONFIG: ModelDescription[] = [];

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

export function getFixedEncryptionKey(): Buffer {
  const FIXED_KEY_HEX = '14da1dd57d87f67c286b6eae8f6c841ae19370cc1c86b5bc6c3dd22dec777022';
  return Buffer.from(FIXED_KEY_HEX, 'hex');
}