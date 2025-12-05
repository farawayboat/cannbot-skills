/**
 * 算子信息
 */
export interface Operator {
  /** 算子名称 */
  name: string;
  /** 相对路径 */
  path: string;
  /** 完整路径 */
  fullPath: string;
}

/**
 * 扫描配置
 */
export interface ScanConfig {
  /** 最大扫描深度 */
  maxDepth: number;
  /** 排除的目录 */
  excludeDirs: string[];
  /** 算子识别特征目录 */
  operatorSignature: string[];
}

/**
 * 生成配置
 */
export interface GenerationConfig {
  /** 最大上下文Token数 */
  maxTokens: number;
  /** 温度参数 */
  temperature: number;
  /** 请求超时时间(ms) */
  requestTimeout: number;
}

/**
 * 完整配置
 */
export interface CanndocConfig {
  scan: ScanConfig;
  generation: GenerationConfig;
}

/**
 * 提示词配置
 */
export interface PromptConfig {
  system_prompt: string;
  user_prompt_template: string;
}

/**
 * API 配置
 */
export interface ApiConfig {
  apiKey: string;
  baseUrl: string;
  modelId: string;
}

/**
 * 文件内容
 */
export interface FileContent {
  path: string;
  content: string;
}

/**
 * 上下文收集结果
 */
export interface OperatorContext {
  tree: string;
  files: {
    op_host: FileContent[];
    op_kernel: FileContent[];
    examples: FileContent[];
    docs: FileContent[];
  };
}

/**
 * 上下文统计信息
 */
export interface ContextStats {
  total: Record<string, number>;
  included: Record<string, number>;
  excluded: Record<string, number>;
  excludedFiles: string[];
}

/**
 * 生成进度回调
 */
export interface GenerationProgress {
  /** 阶段 */
  stage: 'collecting' | 'building' | 'generating' | 'saving';
  /** 消息 */
  message: string;
  /** 进度 (0-100) */
  percentage?: number;
}

/**
 * 流式输出回调
 */
export type StreamCallback = (chunk: string) => void;

/**
 * 进度回调
 */
export type ProgressCallback = (progress: GenerationProgress) => void;

/**
 * 生成选项
 */
export interface GenerateOptions {
  /** 是否启用流式输出 */
  stream?: boolean;
  /** 流式输出回调 */
  onStream?: StreamCallback;
  /** 进度回调 */
  onProgress?: ProgressCallback;
  /** 取消信号 */
  signal?: AbortSignal;
}

/**
 * 生成结果
 */
export interface GenerateResult {
  /** 生成的文档内容 */
  content: string;
  /** 输出文件路径 */
  outputPath: string;
  /** 上下文统计 */
  contextStats: ContextStats;
}

/**
 * 扫描结果
 */
export interface ScanResult {
  operators: Operator[];
  timestamp: string;
  count: number;
}
