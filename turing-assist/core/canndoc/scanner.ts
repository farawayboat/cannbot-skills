import fs from 'fs/promises';
import path from 'path';
import type { ConfigManager } from './config';
import type { Operator, ScanConfig, ScanResult } from './types';

export interface ScanOptions {
  /** 扫描根目录 */
  rootDir?: string;
  /** 自定义扫描配置 */
  config?: Partial<ScanConfig>;
}

export class OperatorScanner {
  private config: ConfigManager;
  private cwd: string;
  private cacheDir: string;
  private cacheFile: string;

  constructor(config: ConfigManager, rootDir?: string) {
    this.config = config;
    this.cwd = rootDir || process.cwd();
    this.cacheDir = path.join(this.cwd, '.canndoc');
    this.cacheFile = path.join(this.cacheDir, 'scan_results.json');
  }

  /**
   * 扫描算子目录
   */
  async scan(options?: ScanOptions): Promise<Operator[]> {
    const operators: Operator[] = [];
    const rootDir = options?.rootDir || this.cwd;
    
    const scanConfig = this.config.get('scan');
    const maxDepth = options?.config?.maxDepth ?? scanConfig.maxDepth;
    const excludeDirs = options?.config?.excludeDirs ?? scanConfig.excludeDirs;
    const signature = options?.config?.operatorSignature ?? scanConfig.operatorSignature;

    await this.scanDirectory(
      rootDir,
      rootDir,
      0,
      maxDepth,
      excludeDirs,
      signature,
      operators
    );

    return operators;
  }

  private async scanDirectory(
    rootDir: string,
    dir: string,
    currentDepth: number,
    maxDepth: number,
    excludeDirs: string[],
    signature: string[],
    operators: Operator[]
  ): Promise<void> {
    if (currentDepth > maxDepth) {
      return;
    }

    try {
      const entries = await fs.readdir(dir, { withFileTypes: true });

      for (const entry of entries) {
        if (!entry.isDirectory()) continue;

        const fullPath = path.join(dir, entry.name);
        const relativePath = path.relative(rootDir, fullPath);

        if (excludeDirs.includes(entry.name)) {
          continue;
        }

        const isOp = await this.isOperatorDirectory(fullPath, signature);
        if (isOp) {
          operators.push({
            name: entry.name,
            path: relativePath,
            fullPath: fullPath
          });
          continue;
        }

        await this.scanDirectory(
          rootDir,
          fullPath,
          currentDepth + 1,
          maxDepth,
          excludeDirs,
          signature,
          operators
        );
      }
    } catch (error) {
      const err = error as NodeJS.ErrnoException;
      if (err.code !== 'EACCES' && err.code !== 'EPERM') {
        console.error("扫描文件错误：", err.message);
      }
    }
  }

  private async isOperatorDirectory(dir: string, signature: string[]): Promise<boolean> {
    try {
      const entries = await fs.readdir(dir);
      return signature.every(sig => entries.includes(sig));
    } catch(e: any) {
      return false;
    }
  }

  /**
   * 保存扫描结果到缓存
   */
  async saveScanResults(operators: Operator[]): Promise<void> {
    try {
      await fs.mkdir(this.cacheDir, { recursive: true });
      const result: ScanResult = {
        operators,
        timestamp: new Date().toISOString(),
        count: operators.length
      };
      await fs.writeFile(this.cacheFile, JSON.stringify(result, null, 2), 'utf-8');
    } catch(e: any) {
      console.debug('保存扫描结果错误:', e.message);
    }
  }

  /**
   * 加载缓存的扫描结果
   */
  async loadScanResults(): Promise<Operator[]> {
    try {
      const content = await fs.readFile(this.cacheFile, 'utf-8');
      const data = JSON.parse(content) as ScanResult;
      return data.operators || [];
    } catch(e: any) {
      console.debug('加载缓存扫描结果错误:', e.message);
      return [];
    }
  }

  getCacheFilePath(): string {
    return this.cacheFile;
  }

  setRootDir(dir: string): void {
    this.cwd = dir;
    this.cacheDir = path.join(this.cwd, '.canndoc');
    this.cacheFile = path.join(this.cacheDir, 'scan_results.json');
  }
}
