export { ConfigManager } from './config';
export { DocumentGenerator } from './generator';
export { OperatorScanner, type ScanOptions } from './scanner';
export * from './types';

// 便捷工厂函数
import { ConfigManager } from './config';
import { DocumentGenerator } from './generator';
import { OperatorScanner } from './scanner';
import type { GenerateOptions, GenerateResult, Operator } from './types';

/**
 * 创建 Canndoc 实例
 */
export async function createCanndoc(options?: { 
  configDir?: string; 
  rootDir?: string;
}) {
  const config = new ConfigManager(options?.configDir);
  await config.load();
  
  const scanner = new OperatorScanner(config, options?.rootDir);
  const generator = new DocumentGenerator(config, options?.rootDir);

  return {
    config,
    scanner,
    generator,

    /**
     * 扫描算子
     */
    async scanOperators(rootDir?: string): Promise<Operator[]> {
      if (rootDir) {
        scanner.setRootDir(rootDir);
      }
      return scanner.scan({ rootDir });
    },

    /**
     * 生成单个算子文档
     */
    async generateDoc(
      operator: Operator,
      options?: GenerateOptions
    ): Promise<GenerateResult> {
      return generator.generateDocument(operator, options);
    },

    /**
     * 批量生成算子文档
     */
    async generateDocs(
      operators: Operator[],
      options?: GenerateOptions & {
        onOperatorStart?: (op: Operator, index: number, total: number) => void;
        onOperatorComplete?: (op: Operator, result: GenerateResult) => void;
        onOperatorError?: (op: Operator, error: Error) => void;
      }
    ): Promise<Map<string, GenerateResult | Error>> {
      const results = new Map<string, GenerateResult | Error>();

      for (let i = 0; i < operators.length; i++) {
        const op = operators[i];
        options?.onOperatorStart?.(op, i, operators.length);

        try {
          const result = await generator.generateDocument(op, options);
          results.set(op.name, result);
          options?.onOperatorComplete?.(op, result);
        } catch (error) {
          const err = error instanceof Error ? error : new Error(String(error));
          results.set(op.name, err);
          options?.onOperatorError?.(op, err);
        }
      }

      return results;
    },

    // /**
    //  * 检查环境变量配置
    //  */
    // checkEnvVariables(): string[] {
    //   return config.checkEnvVariables();
    // }
  };
}

export type Canndoc = Awaited<ReturnType<typeof createCanndoc>>;
