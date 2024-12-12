import * as vscode from 'vscode';
import { CultureUtil } from "./cultureUtil";
import { localize as _ } from 'vscode-nls-i18n';
import log4js = require('../config/log4jsConfig');

export class ProgramAnalysisUtil {
  public static async getDeclaration(filePath: string, lineNum: number, position: number) {
    const fileUri = vscode.Uri.file(filePath);
    const funcPosition = new vscode.Position(lineNum, position);
    let definitions: any = await vscode.commands.executeCommand(
      'vscode.executeDeclarationProvider',
      fileUri,
      funcPosition,
    );
    if (definitions.length === 0) {
      return undefined;
    }
    return CultureUtil.getMatchDefinition(definitions, filePath);
  }

  public static async getFileOutlines(filePath: string, outlineCache: Map<string, any>) {
    if (outlineCache.has(filePath)) {
      return outlineCache.get(filePath);
    }
    const fileUri = vscode.Uri.file(filePath);
    //CultureUtil.log(_('ut.waitingOutline', filePath));
    CultureUtil.log(`ut.waitingOutline: ${filePath}`);
    const result = await vscode.commands.executeCommand<vscode.SymbolInformation[]>(
      'vscode.executeDocumentSymbolProvider',
      fileUri
    );
    if (!result) {
      CultureUtil.log('未解析到大纲内容...');
      log4js.error(`未解析到大纲内容，filePath：${filePath}`);
      return result;
    }
    outlineCache.set(filePath, result);
    CultureUtil.log('大纲解析完成...');
    return result;
  }
}