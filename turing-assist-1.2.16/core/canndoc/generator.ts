import fs from 'fs/promises';
import { getEncoding } from 'js-tiktoken';
import { OpenAI } from 'openai';
import path from 'path';
import type { ConfigManager } from './config';
import type {
  ContextStats,
  FileContent,
  GenerateOptions,
  GenerateResult,
  Operator,
  OperatorContext
} from './types.js';

export class DocumentGenerator {
  private config: ConfigManager;
  private client: OpenAI;
  private cwd: string;
  private encoding: ReturnType<typeof getEncoding>;

  constructor(config: ConfigManager, rootDir?: string) {
    this.config = config;
    this.cwd = rootDir || process.cwd();
    this.encoding = getEncoding('cl100k_base');

    const apiConfig = this.config.getApiConfig();
    this.client = new OpenAI({
      apiKey: apiConfig.apiKey,
      baseURL: apiConfig.baseUrl,
      timeout: this.config.get('generation.requestTimeout') || 300000
    });
  }

  /**
   * 生成算子文档
   */
  async generateDocument(
    operator: Operator,
    options: GenerateOptions = {}
  ): Promise<GenerateResult> {
    const { onProgress, onStream, signal } = options;

    // 1. 收集上下文
    onProgress?.({ stage: 'collecting', message: '收集代码上下文...' });
    const context = await this.collectContext(operator);

    // 2. 构建提示词
    onProgress?.({ stage: 'building', message: '构建提示词...' });
    const { prompt, contextStats } = this.buildPrompt(operator.name, context);

    // 3. 调用 LLM
    onProgress?.({ stage: 'generating', message: '调用大模型生成文档...' });
    const documentation = await this.callLLM(prompt, {
      stream: options.stream ?? false,
      onStream,
      signal
    });

    // 4. 保存文档
    onProgress?.({ stage: 'saving', message: '保存文档...' });
    const outputPath = await this.saveDocument(operator, documentation);

    return {
      content: documentation,
      outputPath,
      contextStats
    };
  }

  private async collectContext(operator: Operator): Promise<OperatorContext> {
    const opPath = operator.fullPath || path.join(this.cwd, operator.path);
    
    return {
      tree: await this.getDirectoryTree(opPath),
      files: {
        op_host: await this.collectFiles(path.join(opPath, 'op_host')),
        op_kernel: await this.collectFiles(path.join(opPath, 'op_kernel')),
        examples: await this.collectFiles(path.join(opPath, 'examples')),
        docs: await this.collectFiles(path.join(opPath, 'docs'))
      }
    };
  }

  private async getDirectoryTree(dir: string): Promise<string> {
    const tree: string[] = [];

    const buildTree = async (currentPath: string, prefix = ''): Promise<void> => {
      try {
        const entries = await fs.readdir(currentPath, { withFileTypes: true });
        const filtered = entries.filter(e =>
          !e.name.startsWith('.') &&
          !['tests', 'utest', 'ut'].includes(e.name)
        );

        for (let i = 0; i < filtered.length; i++) {
          const entry = filtered[i];
          const isLast = i === filtered.length - 1;
          const connector = isLast ? '└── ' : '├── ';

          tree.push(`${prefix}${connector}${entry.name}`);

          if (entry.isDirectory()) {
            const newPrefix = prefix + (isLast ? '    ' : '│   ');
            await buildTree(path.join(currentPath, entry.name), newPrefix);
          }
        }
      } catch {
        // Ignore errors
      }
    };

    tree.push(path.basename(dir));
    await buildTree(dir);

    return tree.join('\n');
  }

  private async collectFiles(dir: string): Promise<FileContent[]> {
    const files: FileContent[] = [];

    try {
      await this.walkDirectory(dir, files, dir);
    } catch {
      // Directory doesn't exist
    }

    return files;
  }

  private async walkDirectory(dir: string, files: FileContent[], rootDir: string): Promise<void> {
    const excludePatterns = ['test', 'utest', 'ut'];

    try {
      const entries = await fs.readdir(dir, { withFileTypes: true });

      for (const entry of entries) {
        const fullPath = path.join(dir, entry.name);
        const relativePath = path.relative(rootDir, fullPath);

        if (excludePatterns.some(pattern => relativePath.includes(pattern))) {
          continue;
        }

        if (entry.isDirectory()) {
          await this.walkDirectory(fullPath, files, rootDir);
        } else if (this.shouldIncludeFile(entry.name)) {
          const content = await this.readFileContent(fullPath);
          files.push({
            path: relativePath,
            content
          });
        }
      }
    } catch {
      // Ignore errors
    }
  }

  private shouldIncludeFile(filename: string): boolean {
    const extensions = ['.cpp', '.h', '.hpp', '.cc', '.cxx', '.md'];
    return extensions.some(ext => filename.endsWith(ext));
  }

  private async readFileContent(filePath: string): Promise<string> {
    try {
      return await fs.readFile(filePath, 'utf-8');
    } catch {
      return '// Error reading file';
    }
  }

  private buildPrompt(
    operatorName: string,
    context: OperatorContext
  ): { prompt: string; contextStats: ContextStats } {
    const template = this.config.getUserPromptTemplate();

    let contextString = `# 目录结构\n\`\`\`\n${context.tree}\n\`\`\`\n\n`;

    const stats: ContextStats = {
      total: {
        op_host: context.files.op_host.length,
        op_kernel: context.files.op_kernel.length,
        examples: context.files.examples.length,
        docs: context.files.docs.length
      },
      included: { op_host: 0, op_kernel: 0, examples: 0, docs: 0 },
      excluded: { op_host: 0, op_kernel: 0, examples: 0, docs: 0 },
      excludedFiles: []
    };

    const sections = [
      { name: 'Host代码', files: context.files.op_host, key: 'op_host' },
      { name: 'Kernel代码', files: context.files.op_kernel, key: 'op_kernel' },
      { name: '调用示例', files: context.files.examples, key: 'examples' },
      { name: '文档', files: context.files.docs, key: 'docs' }
    ];

    for (const section of sections) {
      if (section.files.length > 0) {
        contextString += `# ${section.name}\n\n`;
        for (const file of section.files) {
          contextString += `## 文件: ${file.path}\n\`\`\`\n${file.content}\n\`\`\`\n\n`;
        }
      }
    }

    const { truncated, stats: truncateStats } = this.smartTruncateContext(
      contextString,
      context
    );
    contextString = truncated;
    Object.assign(stats.included, truncateStats.included);
    Object.assign(stats.excluded, truncateStats.excluded);
    stats.excludedFiles = truncateStats.excludedFiles;

    const finalPrompt = template
      .replace(/{operator_name}/g, operatorName)
      .replace('{context_string}', contextString);

    const validatedPrompt = this.validatePromptLength(finalPrompt);

    return { prompt: validatedPrompt, contextStats: stats };
  }

  private smartTruncateContext(
    contextString: string,
    context: OperatorContext
  ): { truncated: string; stats: ContextStats } {
    const maxTokens = this.config.get('generation.maxTokens') || 100000;
    const reservedTokens = 2000;
    const availableTokens = Math.max(maxTokens - reservedTokens, 5000);

    const currentTokens = this.encoding.encode(contextString);

    const stats: ContextStats = {
      total: {
        op_host: context.files.op_host.length,
        op_kernel: context.files.op_kernel.length,
        examples: context.files.examples.length,
        docs: context.files.docs.length
      },
      included: { op_host: 0, op_kernel: 0, examples: 0, docs: 0 },
      excluded: { op_host: 0, op_kernel: 0, examples: 0, docs: 0 },
      excludedFiles: []
    };

    if (currentTokens.length <= availableTokens) {
      for (const key of Object.keys(stats.total)) {
        stats.included[key] = stats.total[key];
      }
      return { truncated: contextString, stats };
    }

    const priorityOrder = ['op_host', 'docs', 'examples', 'op_kernel'] as const;
    const categoryNames: Record<string, string> = {
      op_host: 'Host代码',
      op_kernel: 'Kernel代码',
      examples: '调用示例',
      docs: '文档'
    };

    let newContext = `# 目录结构\n\`\`\`\n${context.tree}\n\`\`\`\n\n`;
    let usedTokens = this.encoding.encode(newContext).length;

    for (const category of priorityOrder) {
      const files = context.files[category] || [];
      if (files.length === 0) continue;

      newContext += `# ${categoryNames[category]}\n\n`;

      for (const file of files) {
        const fileSection = `## 文件: ${file.path}\n\`\`\`\n${file.content}\n\`\`\`\n\n`;
        const sectionTokens = this.encoding.encode(fileSection).length;

        if (usedTokens + sectionTokens > availableTokens) {
          stats.excluded[category]++;
          stats.excludedFiles.push(file.path);
          continue;
        }

        newContext += fileSection;
        usedTokens += sectionTokens;
        stats.included[category]++;
      }
    }

    return { truncated: newContext, stats };
  }

  private validatePromptLength(prompt: string): string {
    const tokens = this.encoding.encode(prompt);
    const maxAllowed = 900000;

    if (tokens.length > maxAllowed) {
      const truncatedTokens = tokens.slice(0, maxAllowed);
      return this.encoding.decode(truncatedTokens);
    }

    return prompt;
  }

  private async callLLM(
    prompt: string,
    options: { stream: boolean; onStream?: (chunk: string) => void; signal?: AbortSignal }
  ): Promise<string> {
    const apiConfig = this.config.getApiConfig();
    const systemPrompt = this.config.getSystemPrompt();

    if (options.stream && options.onStream) {
      let fullResponse = '';

      const stream = await this.client.chat.completions.create({
        model: apiConfig.modelId,
        messages: [
          { role: 'system', content: systemPrompt },
          { role: 'user', content: prompt }
        ],
        temperature: this.config.get('generation.temperature') || 0.1,
        stream: true
      });

      for await (const chunk of stream) {
        if (options.signal?.aborted) {
          throw new Error('Generation cancelled');
        }
        const content = chunk.choices[0]?.delta?.content || '';
        options.onStream(content);
        fullResponse += content;
      }

      return fullResponse;
    } else {
      const response = await this.client.chat.completions.create({
        model: apiConfig.modelId,
        messages: [
          { role: 'system', content: systemPrompt },
          { role: 'user', content: prompt }
        ],
        temperature: this.config.get('generation.temperature') || 0.1
      });

      return response.choices[0].message.content || '';
    }
  }

  private async saveDocument(operator: Operator, content: string): Promise<string> {
    const timestamp = new Date().toISOString().replace(/[:.]/g, '-').split('T')[0];
    const filename = `README_${operator.name}_${timestamp}.md`;
    const opPath = operator.fullPath || path.join(this.cwd, operator.path);
    const outputPath = path.join(opPath, filename);

    await fs.writeFile(outputPath, content, 'utf-8');

    return outputPath;
  }

  setRootDir(dir: string): void {
    this.cwd = dir;
  }
}