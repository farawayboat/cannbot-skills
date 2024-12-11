import { Uri, ViewColumn, WebviewPanel, workspace, window} from 'vscode';
import { ASCEND_OPERATOR_CFG } from "./config/ascendOperator";
import { ascendOperator } from "./handler";
import { readFileSync, writeFileSync } from 'fs';
import { existsSync } from "fs";
import { CultureUtil } from "./utils/cultureUtil";
import { join } from "path";
import { StringUtil } from "./utils/stringUtil";
import { WeCodeEx } from "./utils/wecodeEx";

class MsgHandler {
  static getThemeChangeColor(panel: WebviewPanel) {
    const color = window.activeColorTheme.kind;
    panel.webview.postMessage({
      command: 'returnThemeChangeColor',
      data: color,
    });
  }

  static async openFile(panel: WebviewPanel, paramObj: any) {
    const uri = Uri.file(paramObj.filePath);
    const column = panel.viewColumn;
    const doc = await workspace.openTextDocument(uri);
    window.showTextDocument(doc, column);
  }

  static getOperator(panel: WebviewPanel) {
    const operators: any = {};
    Object.keys(ASCEND_OPERATOR_CFG).forEach((operatorName: string) => {
      operators[operatorName] = Object.keys(ASCEND_OPERATOR_CFG[operatorName].fields);
    });
    panel.webview.postMessage({
      command: 'returnOperator',
      data: {  operators },
    });
  }

  static getLastEditData(panel: any) {
    const tmpPath = ascendOperator.getTmpPath(panel.filePath);
    if (tmpPath) {
      const dataStr = readFileSync(tmpPath);
      let data;
      try {
        data = JSON.parse(dataStr.toString());
      } catch (error) {
        console.log(`${tmpPath}不是JSON格式，无法恢复，可直接选择算子`)
        return;
      }
      panel.webview.postMessage({
        command: 'returnLastEditData',
        data
      });
    }
  }

  static validateOperator(panel: WebviewPanel, paramObj: any) {
    const result = ascendOperator.validate(paramObj.operator, paramObj.data.headers, paramObj.data.data);
    panel.webview.postMessage({
      command: 'returnValidateResult',
      data: { result },
    });
  }

  // 用户有修改时，保存到临时文件中，如果误关闭页面，下次拉起页面时可从该文件中读取数据
  static autoSaveData(panel: any, paramObj: any) {
    const tmpPath = ascendOperator.getTmpPath(panel.filePath);
    writeFileSync(tmpPath, JSON.stringify(paramObj.data, null, 2));
  }

  static async generateUT(panel: any, paramObj: any) {
    let {  operator, cases, useCache, reqId } = paramObj.data;
    panel[reqId] = reqId;
    panel.genProgress = { totalCount: cases.length, succCount: 0, failCount: 0, preview: '' };
    const cachePath = ascendOperator.getCachePath(panel.filePath, panel.defaultLine, operator);
    const totalCount = cases.length;
    if (useCache && existsSync(cachePath)) {
      cases = ascendOperator.filterExists(cachePath, cases);
    }
    panel.webview.postMessage({
      command: 'returnGenerateProgress',
      data: { totalCount, succCount: totalCount - cases.length, failCount: 0, previewPath: cachePath },
    });
    try {
      await ascendOperator.batchGen(panel, operator, cases, totalCount, reqId);
    } finally {
      panel[reqId] = 0;
    }
  }

  static cancelGenerate(panel: any, paramObj: any) {
    const reqId = paramObj.reqId;
    if (!panel[reqId]) {
      return;
    }
    if (panel.genProgress) {
      const { totalCount, succCount, failCount, preview } = panel.genProgress;
      CultureUtil.log(
        `用户取消生成，将退出本地生成，本次生成共计${totalCount}个用例，成功生成${succCount}个用例，失败${failCount}个用例${preview}`
      );
    }
    panel[reqId] = 0;
  }
}

export class AscendOperatorView {
  panel: any | null;
  msgHandler: any;
  title: string;
  _disposables: [];
  createArg: { type: string; column: number; options: object };

  constructor(column: ViewColumn) {
    this.title = '编辑UT用例（昇腾算子）';
    this.msgHandler = MsgHandler;
    this._disposables = [];
    this.createArg = {
      type: 'itemDetailView',
      column: column,
      options: { enableScripts: true, retainContextWhenHidden: true },
    }
  }

  async createPanel(filePath: string, defaultLine: number): Promise<void> {
    this.panel = window.createWebviewPanel(
      this.createArg.type,
      this.title,
      this.createArg.column,
      this.createArg.options,
    )
    this.panel.msgHandler = this.msgHandler;
    this.panel.filePath = filePath;
    this.panel.defaultLine = defaultLine;
    this.panel.generating = false;
    await this.initWebviewPanel();

    this.panel.onDidDispose(
      () => {
        this.panel = null;
      },
      null,
      WeCodeEx.context.subscriptions
    );
    const panel = this.panel;
    this.panel.webview.onDidReceiveMessage(
      (message: any) => {
        if (panel.msgHandler[message.command]) {
          panel.msgHandler[message.command](panel, message.paramObj);
        }
      },
      undefined,
      this._disposables
    )
    WeCodeEx.views.push(this.panel);
  }

  async initWebviewPanel(): Promise<any> {
    let replaceParams: any[] = [];
    const htmlPath = Uri.file(join(WeCodeEx.extensionPath, 'media', 'pages', 'ascendOperator', 'ascendOperator.html'))
    let documentText = await workspace.openTextDocument(htmlPath);
    let webviewText = this.panel.webview.asWebviewUri(Uri.file(join(WeCodeEx.extensionPath)));
    let html = documentText.getText().replace(/{{root}}/g, webviewText);
    this.panel.webview.html = StringUtil.replaceHtmlFromData(replaceParams, html);
  }
}