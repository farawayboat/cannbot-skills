import {
  ContextProviderWithParams,
  ModelDescription,
  SerializedContinueConfig,
  SlashCommandDescription,
} from "../";

export const UTGEN_MAX_TOKENS = 8192;
export const UTGEN_CONFIG = {
  url: 'http://api.turing-assistant.cn/v1/completions',
  model: 'DeepSeek-V3'
};
export const DEFAULT_CHAT_MODEL_CONFIGS: ModelDescription[] = [
  {
    title: "DeepSeek-R1",
    model: "deepseek-chat",
    provider: "openai",
    apiBase: "https://api.deepseek.com",
    apiKey: "sk-ede068a1fc054c5388cb123cf1abad11",
    contextLength: 8192
  },
  {
    title: "DeepSeek-V3",
    model: "DeepSeek-V3",
    provider: "openai",
    apiBase: "http://api.turing-assistant.cn/v1",
    apiKey: "None",
    contextLength: 8192,
    completionOptions: {
      maxTokens: 4096
    }
  }
];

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
  { name: "code", params: {} },
  { name: "docs", params: {} },
  { name: "diff", params: {} },
  { name: "terminal", params: {} },
  { name: "problems", params: {} },
  { name: "folder", params: {} },
  { name: "codebase", params: {} },
];

export const defaultContextProvidersJetBrains: ContextProviderWithParams[] = [
  { name: "diff", params: {} },
  { name: "folder", params: {} },
  { name: "codebase", params: {} },
];

export const DEFAULT_AUTOCOMPLETE_MODEL_CONFIG: ModelDescription[] = [
    {
      "apiKey": "None",
      "contextLength": 8192,
      "title": "aixcoder_7b",
      "model": "aixcoder_7b",
      "provider": "openai",
      "apiBase": "http://api.turing-assistant.cn:8001/v1",
      "completionOptions": {
        "maxTokens": 256,
        "temperature": 0,
        "stream": true
      }
    },
    {
      "title": "DeepSeek-V3",
      "model": "DeepSeek-V3",
      "provider": "openai",
      "apiBase": "http://api.turing-assistant.cn/v1",
      "apiKey": "None",
      "contextLength": 8192,
      "completionOptions": {
        "maxTokens": 4096,
        "stream": true,
        "temperature": 0.2,
        "topP": 1,
        "presencePenalty": 0,
        "frequencyPenalty": 0
      }
    },
    {
      "apiKey": "None",
      "contextLength": 8192,
      "title": "aixcoder_7b_base",
      "model": "aixcoder_7b_base",
      "provider": "openai",
      "apiBase": "http://182.92.183.181:30000/v1",
      "completionOptions": {
        "maxTokens": 256,
        "temperature": 0,
        "stream": true
      }
    }
  ];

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
  contextProviders: defaultContextProvidersVsCode,
  slashCommands: defaultSlashCommandsVscode,
  utGenMaxTokens: 8192,
  data: [],
  utGen: UTGEN_CONFIG,
};

export const defaultConfigJetBrains: SerializedContinueConfig = {
  models: DEFAULT_CHAT_MODEL_CONFIGS,
  contextProviders: defaultContextProvidersJetBrains,
  slashCommands: defaultSlashCommandsJetBrains,
  data: [],
};
