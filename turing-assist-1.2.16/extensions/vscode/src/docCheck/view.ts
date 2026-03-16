import { Telemetry } from "core/util/posthog";
import { join } from "path";
import { Uri, ViewColumn, WebviewPanel, window, workspace } from 'vscode';
import { ascendOperator } from "./handler";
import { CultureUtil } from "./utils/cultureUtil";
import { StringUtil } from "./utils/stringUtil";
import { WeCodeExs } from "./utils/wecodeEx";

export class MsgHandler {
  static getThemeChangeColor(panel: WebviewPanel) {
    const color = window.activeColorTheme.kind;
    panel.webview.postMessage({
      command: 'returnThemeChangeColor',
      data: color,
    });
  }

  static async getCheckRulesData(panel: WebviewPanel) {
    const result = await CultureUtil.getCheckRules();
    if(result.code === 200) {
      panel.webview.postMessage({
      command: 'returnCheckRulesData',
      data: result.data,
    });
    }
  } 

  static async getCheckResults(panel: WebviewPanel) {
    const result = await CultureUtil.getCheckResults(Telemetry.session.account.id);
    if(result.code === 200) {
      panel.webview.postMessage({
      command: 'returnCheckResults',
      data: result.data,
    });
    }
  }

  static async downloadReport(panel: WebviewPanel,data: string) {
    ascendOperator.downloadFile(data);
  }

  static async updateStaus(panel:WebviewPanel,data:string) {
    panel.webview.postMessage({
      command: 'returnStatus',
      data
    })
  }

  static async deleteReport(panel: WebviewPanel,data: string) {
   await ascendOperator.deleteReport(data)
    // 删除成功后刷新表格数据
        const result = await CultureUtil.getCheckResults(Telemetry.session.account.id);
        if (result.code === 200) {
            panel.webview.postMessage({
                command: 'returnCheckResults',
                data: result.data,
            });
        }
  }
}

export class DocCheck {
  panel: any | null;
  msgHandler: any;
  title: string;
  _disposables: [];
  createArg: { type: string; column: number; options: object };
  pageType: string;

  constructor(column: ViewColumn, pageType: string) {
    this.title = '文档检查';
    this.msgHandler = MsgHandler;
    this._disposables = [];
    this.pageType = pageType;
    this.createArg = {
      type: 'itemDetailView',
      column: column,
      options: { enableScripts: true, retainContextWhenHidden: true },
    }
  }

  async createPanel(): Promise<void> {
    this.panel = window.createWebviewPanel(
      this.createArg.type,
      this.title,
      this.createArg.column,
      this.createArg.options,
    )
    this.panel.pageType = this.pageType;
    this.panel.msgHandler = this.msgHandler;
    this.panel.generating = false;
    await this.initWebviewPanel();

    this.panel.onDidDispose(
      () => {
          // 关键：从 views 数组中移除
        const index = WeCodeExs.views.indexOf(panel);
        if (index !== -1) {
           WeCodeExs.views.splice(index, 1);
          }
        this.panel = null;
      },
      null,
      WeCodeExs.context.subscriptions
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
    WeCodeExs.views.push(this.panel);
  }

  async initWebviewPanel(): Promise<any> {
    let replaceParams: any[] = [];
    const htmlPath = Uri.file(join(WeCodeExs.extensionPath, 'media', 'pages', 'ascendOperator', 'docCheck.html'))
    let documentText = await workspace.openTextDocument(htmlPath);
    let webviewText = this.panel.webview.asWebviewUri(Uri.file(join(WeCodeExs.extensionPath)));
    let html = documentText.getText().replace(/{{root}}/g, webviewText);
      // 将页面类型注入到HTML中
        html = html.replace('</head>', `
            <script>
                window.pageType = '${this.pageType}';
            </script>
            </head>
        `);

    this.panel.webview.html = StringUtil.replaceHtmlFromData(replaceParams, html);
  }
}