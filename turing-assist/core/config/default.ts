import {
  ContextProviderWithParams,
  ModelDescription,
  SerializedContinueConfig,
  SlashCommandDescription,
} from "../";

export const DEFAULT_CHAT_MODEL_CONFIGS: ModelDescription[] = [
  {
    title: "DeepSeek-R1",
    model: "DeepSeek-R1",
    provider: "openai",
    apiBase: "https://api.turing-assistant.cn/api",
    apiKey: "sk-724143472e7a49abbed9ba62caf6414e",
    contextLength: 8192
  },
  {
    title: "DeepSeek-V2.5",
    model: "DeepSeek-V2.5",
    provider: "openai",
    apiBase: "http://14.103.148.60:11434/v1",
    apiKey: "None",
    contextLength: 8192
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

export const DEFAULT_AUTOCOMPLETE_MODEL_CONFIG: ModelDescription = {
  title: "DeepSeek-V2.5",
  model: "DeepSeek-V2.5",
  provider: "openai",
  apiBase: "http://14.103.148.60:11434/v1",
  apiKey: "None",
  contextLength: 8192,
  completionOptions: {
    maxTokens: 4096,
    stream: true,
    temperature: 0.2,
    topP: 1,
    presencePenalty: 0,
    frequencyPenalty: 0
  }
};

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
  data: [],
  utGen: {
    url: 'http://14.103.148.60:11434/v1/completions',
    model: 'DeepSeek-V2.5'
  },
};

export const defaultConfigJetBrains: SerializedContinueConfig = {
  models: DEFAULT_CHAT_MODEL_CONFIGS,
  contextProviders: defaultContextProvidersJetBrains,
  slashCommands: defaultSlashCommandsJetBrains,
  data: [],
};
