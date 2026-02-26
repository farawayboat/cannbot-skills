import {
  ContextProviderWithParams,
  ModelConfig,
  ModelDescription,
  SerializedContinueConfig,
  SlashCommandDescription,
} from "../";

export let UTGEN_MAX_TOKENS: number;
export function setValue(val: number) {
  UTGEN_MAX_TOKENS = val;
}

export let UTWORKFlOW_BASE_URL: string = "";
export function setUtVal(val: string) {
  UTWORKFlOW_BASE_URL = val
}

export const UTGEN_CONFIG = {} as {
  url?: string, 
  model?: string
}

export const DEFAULT_CHAT_MODEL_CONFIGS: ModelDescription[] = [];

export let DEFAULT_LANGUAGE_BANNED: any = [];

export function setDefaultLanguageBanned(value: any) {
  DEFAULT_LANGUAGE_BANNED = value
}

export const defaultAutoCompleteOpts: any = [];

export const FREE_TRIAL_MODELS: ModelDescription[] = [
  {
    title: "Claude 3.5 Sonnet (Free Trial)",
    provider: "free-trial",
    model: "claude-3-5-sonnet-latest",
    systemMessage:
      "You are an expert software developer. You give helpful and concise responses.",
  },
  {
    title: "GPT-4o (Free Trial)",
    provider: "free-trial",
    model: "gpt-4o",
    systemMessage:
      "You are an expert software developer. You give helpful and concise responses.",
  },
  {
    title: "Llama3.1 70b (Free Trial)",
    provider: "free-trial",
    model: "llama3.1-70b",
    systemMessage:
      "You are an expert software developer. You give helpful and concise responses.",
  },
  {
    title: "Codestral (Free Trial)",
    provider: "free-trial",
    model: "codestral-latest",
    systemMessage:
      "You are an expert software developer. You give helpful and concise responses.",
  },
];

export const defaultContextProvidersVsCode: ContextProviderWithParams[] = [
  // { name: "code", params: {} },
  // { name: "docs", params: {} },
  // { name: "diff", params: {} },
  // { name: "terminal", params: {} },
  // { name: "problems", params: {} },
  // { name: "folder", params: {} },
  { name: "codebase", params: {} },
];

export const defaultContextProvidersJetBrains: ContextProviderWithParams[] = [
  // { name: "diff", params: {} },
  // { name: "folder", params: {} },
  { name: "codebase", params: {} },
];

export const DEFAULT_AUTOCOMPLETE_MODEL_CONFIG: ModelDescription[] = [];

export const defaultSlashCommandsVscode: SlashCommandDescription[] = [
  {
    name: "review",
    description: "Review the following code",
  },
  {
    name: "share",
    description: "Export the current chat session to markdown",
  },
  {
    name: "cmd",
    description: "Generate a shell command",
  },
  {
    name: "commit",
    description: "Generate a git commit message",
  },
];

export const defaultSlashCommandsJetBrains = [
  {
    name: "review",
    description: "Review the following code",
  },
  {
    name: "share",
    description: "Export the current chat session to markdown",
  },
  {
    name: "commit",
    description: "Generate a git commit message",
  },
];

export const defaultConfig: SerializedContinueConfig = {
  user: 'YOUR GITEE USER NAME',
  models: DEFAULT_CHAT_MODEL_CONFIGS,
  tabAutocompleteModel: DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
  defaultLanguageBanned: DEFAULT_LANGUAGE_BANNED,
  defaultAutoCompleteOpts,
  contextProviders: defaultContextProvidersVsCode,
  slashCommands: defaultSlashCommandsVscode,
  utGenMaxTokens: 8192,
  data: [],
  utGen: UTGEN_CONFIG,
  utWorkFlowUrl: UTWORKFlOW_BASE_URL,
};

export const defaultConfigJetBrains: SerializedContinueConfig = {
  models: DEFAULT_CHAT_MODEL_CONFIGS,
  defaultAutoCompleteOpts,
  contextProviders: defaultContextProvidersJetBrains,
  slashCommands: defaultSlashCommandsJetBrains,
  data: [],
};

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

// Claude GUI 配置默认值
export const DEFAULT_CLAUDE_GUI_CONFIG = {
  claudePath: "claude",
  models: {
    opus: {
      modelId: "deepseek-chat",
      baseUrl: "",
      apiKey: ""
    },
    sonnet: {
      modelId: "qwen3-max",
      baseUrl: "",
      apiKey: ""
    },
    haiku: {
      modelId: "glm-5",
      baseUrl: "",
      apiKey: ""
    }
  }
};

// 运行时 claudeConfig 值
export let claudeConfig = DEFAULT_CLAUDE_GUI_CONFIG;

export function setClaudeConfig(config: any) {
  claudeConfig = config;
}

// export const DEFAULT_CODE_REVIEW_MODEL_CONFIG_: ModelConfig = {
//   url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
//   model: "deepseek-r1-distill-qwen-32b",
//   apiKey: "sk-05f0ffb12f8e403ca7a13a3a73a3c261"
// };