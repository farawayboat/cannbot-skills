import * as JSONC from "comment-json";
import { SerializedContinueConfig } from "core/index";
import { getConfigJsonPath } from "core/util/paths";
import dayjs from 'dayjs';
import * as fs from 'fs';
import * as http from 'http';
import * as iconv from 'iconv-lite';
import * as jschardet from 'jschardet';
import { WeCodeEx } from './wecodeEx';

const log4js = require('../utGen/config/log4jsConfig');

export class CultureUtil {
  static url = 'http://api.turing-assistant.cn/v1/completions';
  static model = 'DeepSeek-V3';

  static async setup(utGenConfig: any) {
    CultureUtil.url = utGenConfig?.url || CultureUtil.url;
    CultureUtil.model = utGenConfig?.model || CultureUtil.model;
  }

  public static readFileToText(filePath: string) {
    let textBuffer = fs.readFileSync(filePath);
    const result = jschardet.detect(textBuffer);
    if (textBuffer && result && result.encoding) {
      return iconv.decode(textBuffer, result.encoding);
    }
    return '';
  }

  public static async requestLlmCommon(
    prompt: string,
    tokenNum: number,
    temperature: number,
    n: number
  ): Promise<any> {
    const options = {
      headers: {  
        'Content-Type': 'application/json',
      },
      method: 'POST',
    };
    const config = fs.readFileSync(getConfigJsonPath('vscode'), "utf8");
    const configJson = JSONC.parse(config) as unknown as SerializedContinueConfig;
    const requestParams = {
      model: CultureUtil.model,
      prompt: prompt,
      stream: false,
      max_tokens: configJson.utGenMaxTokens,
      top_p: 0.95,
      top_k: 10,
      temperature: temperature,
      n: n,
      stop: ['[eos]'],
    };
    return new Promise((resolve, reject) => {
      let startTime = new Date().getTime();
      let body: string = '';
      const req = http.request(CultureUtil.url, options, (res) => {
        res.on('data', (chunk) => {
          body += chunk;
        });
        res.on('end', () => {
          const result = {
            body: body,
            promptLength: prompt.length,
            time: new Date().getTime() - startTime
          };
          resolve(result);
        });
        res.on('error', (err) => {
          reject(body);
        });
      })
      req.write(JSON.stringify(requestParams));
      req.end();
    });
  }

  public static getMatchDefinition(definitions: any[], sourceFilePath: string) {
    if (definitions.length === 1) {
      return definitions[0];
    }
    let paths: string[] = [];
    let pathDefinitionMap: any = {};
    for (let definition of definitions) {
      const path = definition.uri.path;
      paths.push(path);
      let pathDefinitions: any[] = [];
      if (pathDefinitionMap[path] !== undefined) {
        pathDefinitions = pathDefinitionMap[path];
      }
      pathDefinitions.push(definition);
      pathDefinitionMap[path] = pathDefinitions;
    }
    let matchPath: any = this.findBestMatch(sourceFilePath, paths);
    let pathDefinitions = pathDefinitionMap[matchPath];
    if (pathDefinitions.length > 1) {
      return this.getClassDefinition(pathDefinitions);
    }
    return pathDefinitions[0];
  }

  private static findBestMatch(targetPath: string, filePaths: string[]) {
    let bestMatch: string = filePaths[0];
    let highestScore = -1;

    for (const filePath of filePaths) {
      const score: number = this.calculateMatchScore(targetPath, filePath);
      if (score > highestScore) {
        bestMatch = filePath;
        highestScore =score;
      }
      return bestMatch;
    }
  }

  private static calculateMatchScore(targetPath: string, filePath: string): number {
    const formatChar = /[\\/]/;
    const targetParts = this.deleteFirstBlank(targetPath.split(formatChar));
    const fileParts = this.deleteFirstBlank(filePath.split(formatChar));

    const targetPartStr = targetParts.join('').split('');
    const filePartStr = fileParts.join('').split('');
    let score = 0;
    for (let i = 0; i < targetPartStr.length && i < filePartStr.length; i++) {
      if (targetPartStr[i] === filePartStr[i]) {
        score++;
      } else {
        break;
      }
    }
    return score;
  }

  private static deleteFirstBlank(parts: string[]): string[] {
    if (parts.length > 1 && parts[0] === '') {
      parts.shift();
    }
    return parts;
  }

  private static getClassDefinition(pathDefinitions: any[]) {
    for (let definition of pathDefinitions) {
      const defPath = definition.uri.fsPath;
      const defStartline = definition.range.start.line;
      let defFullText: any = CultureUtil.readFileToText(defPath);
      let defTextLines: string[] = defFullText.split('\n');
      let defClassName = defTextLines[defStartline];
      if (defClassName.indexOf('class') !== -1) {
        return definition;
      }
    }
    return pathDefinitions[0];
  }

/**
 * 检查代码中的大括号是否匹配闭合（支持转义字符、模板字符串、注释）
 * @param code 要检查的代码字符串
 * @returns 如果大括号匹配且所有字符串/注释正确闭合，返回 true；否则返回 false
 */
public static checkCodeCompleteness(code: string): boolean {
  let braceCount = 0;
  let inDQuotes = false;    // 是否在双引号字符串中
  let inSQuotes = false;    // 是否在单引号字符串中
  let inTemplate = false;   // 是否在模板字符串中
  let inLineComment = false; // 是否在单行注释中
  let inBlockComment = false; // 是否在多行注释中

  for (let i = 0; i < code.length; i++) {
      const char = code[i];
      const nextChar = code[i + 1];

      // 处理转义字符（跳过下一个字符）
      if ((inDQuotes || inSQuotes || inTemplate) && char === '\\') {
          i++; // 跳过转义的下一个字符（如 \", \', \`, \\）
          continue;
      }

      // 如果不在字符串或注释中，才检查大括号
      if (!inDQuotes && !inSQuotes && !inTemplate && !inLineComment && !inBlockComment) {
          if (char === '{') {
              braceCount++;
          } else if (char === '}') {
              braceCount--;
              if (braceCount < 0) {
                  return false; // 多余的 } 直接返回 false
              }
          }
      }

      // 处理字符串和模板字符串
      if (!inLineComment && !inBlockComment) {
          if (char === '"' && !inSQuotes && !inTemplate) {
              inDQuotes = !inDQuotes;
          } else if (char === "'" && !inDQuotes && !inTemplate) {
              inSQuotes = !inSQuotes;
          } else if (char === '`') {
              inTemplate = !inTemplate;
          }
      }

      // 处理注释
      if (!inDQuotes && !inSQuotes && !inTemplate) {
          if (char === '/' && nextChar === '/') {
              inLineComment = true;
          } else if (char === '/' && nextChar === '*') {
              inBlockComment = true;
              i++; // 跳过 /*
          } else if (char === '*' && nextChar === '/') {
              inBlockComment = false;
              i++; // 跳过 */
          }
      }

      // 单行注释遇到换行符结束
      if (inLineComment && (char === '\n' || char === '\r')) {
          inLineComment = false;
      }
  }

  // 最终检查：大括号匹配 + 所有字符串/注释已闭合
  return (
      braceCount === 0 &&
      !inDQuotes &&
      !inSQuotes &&
      !inTemplate &&
      !inLineComment &&
      !inBlockComment
  );
}

  private static getLogTime() {
    return dayjs(new Date).format('YYYY-MM-DD HH:mm:ss.SSS');
  }

  public static log(logStr: any, isShow: boolean = true) {
    const logTime = this.getLogTime();
    WeCodeEx.outputChannel.appendLine(`[${logTime}] [info] ${logStr}`);
    if (isShow) {

      WeCodeEx.outputChannel.show(true);
    }
    log4js.info(logStr);
  }

  public static warning(logStr: string, isShow: boolean = true) {
    const logTime = this.getLogTime();
    WeCodeEx.outputChannel.appendLine(`[${logTime}] [warning] ${logStr}`);
    if (isShow) {
      WeCodeEx.outputChannel.show(true);
    }
    log4js.info(logStr);
  }

  public static isSetEqual(set1: any, set2: any) {
    if (set1.size !== set2.size) {
      return false;
    }
    return Array.from(set1).every((element) => {
      return set2.has(element);
    })
  }
}