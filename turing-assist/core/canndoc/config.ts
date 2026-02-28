import dotenv from 'dotenv';
import fs from 'fs/promises';
import yaml from 'js-yaml';
import os from 'os';
import path from 'path';
import type {
  ApiConfig,
  CanndocConfig,
  GenerationConfig,
  PromptConfig,
  ScanConfig
} from './types.js';

import { DEFAULT_DOC_GENERATE_MODEL_CONFIG } from '../config/default';

export class ConfigManager {
  private configDir: string;
  private configPath: string;
  private promptPath: string;
  private config: CanndocConfig | null = null;
  private prompt: PromptConfig | null = null;

  constructor(configDir?: string) {
    this.configDir = configDir || path.join(os.homedir(), '.cann-assist', 'canndoc');
    this.configPath = path.join(this.configDir, 'config.yml');
    this.promptPath = path.join(this.configDir, 'prompt.yml');
    
    // 加载环境变量
    dotenv.config();
  }

  async load(): Promise<void> {
    await this.ensureConfigDir();
    await this.loadConfig();
    await this.loadPrompt();
  }

  private async ensureConfigDir(): Promise<void> {
    try {
      await fs.access(this.configDir);
    } catch {
      await fs.mkdir(this.configDir, { recursive: true });
    }
  }

  private async loadConfig(): Promise<void> {
    try {
      const content = await fs.readFile(this.configPath, 'utf-8');
      const userConfig = yaml.load(content) as Partial<CanndocConfig>;
      this.config = this.mergeConfig(this.getDefaultConfig(), userConfig);
    } catch {
      this.config = this.getDefaultConfig();
      await this.save();
    }
  }

  private mergeConfig(defaultConfig: CanndocConfig, userConfig: Partial<CanndocConfig> | null): CanndocConfig {
    if (!userConfig) return defaultConfig;
    
    return {
      scan: { ...defaultConfig.scan, ...userConfig.scan },
      generation: { ...defaultConfig.generation, ...userConfig.generation }
    };
  }

  async loadPrompt(): Promise<void> {
    try {
      const content = await fs.readFile(this.promptPath, 'utf-8');
      this.prompt = yaml.load(content) as PromptConfig;
    } catch {
      this.prompt = this.getDefaultPrompt();
      await this.savePrompt();
    }
  }

  getDefaultConfig(): CanndocConfig {
    return {
      scan: {
        maxDepth: 5,
        excludeDirs: [
          'examples', 'docs', 'common', 'tests', 'utest', 'ut',
          'basic_modules', 'fusion_pass', 'op_graph', 'inner', 'stub',
          '.git', '.vscode', '.idea', '__pycache__', 'build', 'dist', 'bin',
          'cmake', 'scripts', '3rd'
        ],
        operatorSignature: ['op_host', 'op_kernel']
      },
      generation: {
        maxTokens: 50000,
        temperature: 0.1,
        requestTimeout: 300000
      }
    };
  }

  getDefaultPrompt(): PromptConfig {
    return {
      system_prompt: 'You are a professional technical documentation engineer for AI libraries.',
      user_prompt_template: `你是一位顶级的技术文档工程师,专精于为高性能计算(HPC)和AI加速库编写清晰、准确、专业的开发者参考手册。你的任务是根据我提供的C++风格的算子原型定义代码(REG_OP)和其对应的C-API接口函数签名,生成一份完整的、符合指定模板的Markdown格式技术文档。

**# 任务目标**
为给定的算子 \`{operator_name}\` 生成一份技术参考手册。文档必须严格遵循我提供的模板结构和风格,确保所有信息都从给定的代码中准确提取和推断。

**# 目标文档模板结构和内容要求**
你生成的文档必须包含以下Markdown部分,并严格按照此顺序和标题(使用中文):

1.  **版权声明和文档标题**:
    -   在文档最开始,固定包含以下版权声明:
        \`声明:本文使用[Creative Commons License version 4.0](https://creativecommons.org/licenses/by/4.0/legalcode)许可协议,转载、引用或修改等操作请遵循此许可协议。\`
    -   紧接着,使用一级标题 \`# {operator_name}\` 作为文档标题。

2.  **## 支持的产品型号**:
    -   这是一个固定部分,直接复制以下内容,用于声明硬件支持范围。

3.  **## 功能说明**:
    -   **算子功能**: 根据算子名称和代码中的注释,用通俗易懂的语言详细描述算子的核心功能。
    -   **计算公式**: 从代码注释或算子逻辑中推断出精确的数学计算公式。使用LaTeX语法(以\`$$\`包裹)来格式化公式。

4.  **## 算子执行接口**:
    -   首先,包含一段引导性文字,说明算子使用"两段式接口"。
    -   然后,使用项目符号列出两个C-API函数签名。
    -   接着,为每个API函数创建三级标题,并在其下详细说明参数和返回值。

5.  **## 约束说明**:
    -   基于\`REG_OP\`的定义和通用计算规则,推断出所有使用该算子必须遵守的约束和限制。

6.  **## 算子原型**:
    -   将提供的 \`REG_OP\` C++代码块原封不动地复制到这里,并用\`c++\`代码块进行格式化。

7. ## 调用示例:
    把算子的调用方式补充进去,要给实际的代码样例。

重要规则:
1、让你输出文档,除了调用示例外,不要包含过多原始代码
2、控制篇幅,不得多于20000字

**# 输入信息**
现在,我将为你提供算子的代码和相关文档。请根据以上所有规则,为 \`{operator_name}\` 算子生成文档。

========
**算子代码与文档上下文:**

{context_string}`
    };
  }

  async save(): Promise<void> {
    const content = yaml.dump(this.config, {
      lineWidth: -1,
      noRefs: true,
      sortKeys: false
    });
    await fs.writeFile(this.configPath, content, 'utf-8');
  }

  async savePrompt(): Promise<void> {
    const content = yaml.dump(this.prompt, {
      lineWidth: -1,
      noRefs: true
    });
    await fs.writeFile(this.promptPath, content, 'utf-8');
  }

  get<K extends keyof CanndocConfig>(section: K): CanndocConfig[K];
  get<K extends keyof ScanConfig>(key: `scan.${K}`): ScanConfig[K];
  get<K extends keyof GenerationConfig>(key: `generation.${K}`): GenerationConfig[K];
  get(key: string): unknown {
    const keys = key.split('.');
    let value: unknown = this.config;
    for (const k of keys) {
      if (value === undefined || value === null || typeof value !== 'object') {
        return undefined;
      }
      value = (value as Record<string, unknown>)[k];
    }
    return value;
  }

  set(key: string, value: unknown): void {
    const keys = key.split('.');
    let obj: Record<string, unknown> = this.config as unknown as Record<string, unknown>;
    for (let i = 0; i < keys.length - 1; i++) {
      if (!obj[keys[i]]) {
        obj[keys[i]] = {};
      }
      obj = obj[keys[i]] as Record<string, unknown>;
    }
    obj[keys[keys.length - 1]] = value;
  }

  getSystemPrompt(): string {
    return this.prompt?.system_prompt || this.getDefaultPrompt().system_prompt;
  }

  getUserPromptTemplate(): string {
    return this.prompt?.user_prompt_template || this.getDefaultPrompt().user_prompt_template;
  }

  getApiConfig(): ApiConfig {
    return {
      apiKey: DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey,
      baseUrl: DEFAULT_DOC_GENERATE_MODEL_CONFIG.url,
      modelId: DEFAULT_DOC_GENERATE_MODEL_CONFIG.model
    };
  }

  getConfigPath(): string {
    return this.configPath;
  }

  getPromptPath(): string {
    return this.promptPath;
  }

  getFullConfig(): CanndocConfig {
    return this.config || this.getDefaultConfig();
  }
}
