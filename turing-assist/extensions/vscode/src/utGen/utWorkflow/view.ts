import { join } from "path";
import { Uri, ViewColumn, WebviewPanel, WebviewView, window, workspace } from 'vscode';
import { CultureUtil } from "../utils/cultureUtil";
import { StringUtil } from "../utils/stringUtil";
import { WeCodeEx } from "../utils/wecodeEx";
import { callAliYunReview, cancelUtWorkFlow, deleteRecord, getUtWorkFlowData, getUtWorkFlowStatus, saveStringToFile, searchDetail } from "./reviews/utApi";
export class MsgHandlers {
  static getThemeChangeColor(panel: WebviewPanel) {
    const color = window.activeColorTheme.kind;
    panel.webview.postMessage({
      command: 'returnThemeChangeColor',
      data: color,
    });
  }
  static async createUtWorkFlow(panel: WebviewPanel, paramObj: any) {
    const response = await callAliYunReview(paramObj)
    if (response.code === 200) {
      CultureUtil.log(`${paramObj.operator_name}算子已经创建生成任务`)
    }
  }
  static async getUtWorkFlowData(panel: WebviewPanel) {
    const response = await getUtWorkFlowData();
    if (response.code === 200) {
      panel.webview.postMessage({
        command: 'returnUtWorkFlowData',
        data: response.data.tasks
      })
        CultureUtil.log('ut数据刷新成功！')
    }
  }

  static async downloadUtCode(panel: WebviewPanel, paramObj: any) {
    const response = await getUtWorkFlowStatus(paramObj.data.task_id)
    if (response.code === 200) {
      saveStringToFile(response.data.result.unit_test_code, paramObj.data.operator_name)
    }
  }

  static async sendCancel(panel: WebviewPanel, paramObj: any) {
    const response = await cancelUtWorkFlow(paramObj.data.task_id)
    if (response.code === 200) {
      CultureUtil.log(response.data.message)
    }
    if (response.code === 400) {
      CultureUtil.log(response.error.reason)
    }
  }

  static async deleteRecord(panel: WebviewView, paramObj: any) {
    try {
      const response = await deleteRecord(paramObj.data.task_id)
      if (response.code === 200) {
        // CultureUtil.log(response.message)

        const res = await getUtWorkFlowData();
        if (res.code === 200) {
          panel.webview.postMessage({
            command: 'returnUtWorkFlowData',
            data: res.data.tasks
          })
        
        }
      }
    } catch {
      CultureUtil.log('任务进行中，删除失败')
    }

  }

  static async searchDetail(panel: WebviewPanel, paramObj: any) {
    const response = await searchDetail(paramObj.data.task_id)
    if (response.code === 200) {
      saveStringToFile(JSON.stringify(response.data), paramObj.data.operator_name,'.txt')
    }
  }



  static updateVal(panel: any, pageType: string, operatorName: string) {
    const data = {
      pageType,
      operatorName
    }
    panel.webview.postMessage({
      command: 'returnValData',
      data
    });
  }
}

export class UtWorkflowView {
  panel: any | null;
  MsgHandlers: any;
  title: string;
  _disposables: [];
  createArg: { type: string; column: number; options: object };
  pageType: string;
  operatorName: string;

  constructor(column: ViewColumn, pageType: string, operatorName: string) {
    this.title = 'utWorkflow';
    this.MsgHandlers = MsgHandlers;
    this._disposables = [];
    this.pageType = pageType;
    this.operatorName = operatorName;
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
    this.panel.operatorName = this.operatorName;
    this.panel.MsgHandlers = this.MsgHandlers;
    this.panel.generating = false;
    await this.initWebviewPanel();

    this.panel.onDidDispose(
      () => {
        // 关键：从 views 数组中移除
        const index = WeCodeEx.views.indexOf(panel);
        if (index !== -1) {
          WeCodeEx.views.splice(index, 1);
          console.log('面板已从 views 数组中移除');
        }
        this.panel = null;
      },
      null,
      WeCodeEx.context.subscriptions
    );
    const panel = this.panel;
    this.panel.webview.onDidReceiveMessage(
      (message: any) => {
        if (panel.MsgHandlers[message.command]) {
          panel.MsgHandlers[message.command](panel, message.paramObj);
        }
      },
      undefined,
      this._disposables
    )
    WeCodeEx.views.push(this.panel);
  }

  async initWebviewPanel(): Promise<any> {
    let replaceParams: any[] = [];
    const htmlPath = Uri.file(join(WeCodeEx.extensionPath, 'media', 'pages', 'ascendOperator', 'utWorkFlow.html'))
    let documentText = await workspace.openTextDocument(htmlPath);
    let webviewText = this.panel.webview.asWebviewUri(Uri.file(join(WeCodeEx.extensionPath)));
    let html = documentText.getText().replace(/{{root}}/g, webviewText);
    // 将页面类型注入到HTML中
    html = html.replace('</head>', `
            <script>
                window.pageType = '${this.pageType}';
                window.operatorName = '${this.operatorName}';
            </script>
            </head>
        `);
    this.panel.webview.html = StringUtil.replaceHtmlFromData(replaceParams, html);
  }
}