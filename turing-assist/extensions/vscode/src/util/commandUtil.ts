import { Telemetry } from "core/util/posthog";
import * as fs from "fs";
import * as vscode from "vscode";
import { callAliYunReview } from "../../../vscode/src/docCheck/reviews/callLLMToCheck";
import { CultureUtil } from "../../../vscode/src/docCheck/utils/cultureUtil";
import { WeCodeExs } from "../../../vscode/src/docCheck/utils/wecodeEx";
import { DocCheck, MsgHandler } from "../../../vscode/src/docCheck/view";
import { WeCodeEx } from "../../../vscode/src/utGen/utils/wecodeEx";
import { MsgHandlers, UtWorkflowView } from "../../../vscode/src/utGen/utWorkflow/view";


// 1. 登录检查
export const requireLogin = (): boolean => {
  if (!Telemetry.session) {
    CultureUtil.log('未登录，请先登录使用！');
    return false;
  }
  return true;
};

// 2. 获取文件/编辑器信息
interface FileContext {
  isFile: boolean;
  isInEditor: boolean;
  filePath?: string;
  selection?: vscode.Selection;
  document?: vscode.TextDocument;
  selectedContent?: string;
}

export const getFileContext = (uri: vscode.Uri): FileContext => {
  const stat = fs.statSync(uri.fsPath);
  const editor = vscode.window.activeTextEditor;
  
  const context: FileContext = {
    isFile: stat.isFile(),
    isInEditor: false,
  };
  
  if (context.isFile) {
    context.filePath = uri.fsPath;
    
    // 检查是否在编辑器中打开
    if (editor && editor.document.uri.toString() === uri.toString()) {
      context.isInEditor = true;
      context.document = editor.document;
      context.selection = editor.selection;
      
      // 如果有选中内容
      if (!editor.selection.isEmpty) {
        context.selectedContent = editor.document.getText(editor.selection);
      }
    }
  }
  
  return context;
};

// 3. 面板管理器
export class PanelManager {
  static getOrCreatePanel(
    panelTitle: string, 
    viewType: number, 
    state: string, 
    content: string = ''
  ) {
    const existingPanel = WeCodeEx.views.find(view => view.title === panelTitle);
    
    if (existingPanel) {
      console.log(`${panelTitle} panel already exists, updating...`);
      MsgHandlers.updateVal(existingPanel, state, content);
      return existingPanel;
    }
    
    return new UtWorkflowView(viewType, state, content).createPanel();
  }
  
  static getOrCreateDocCheckPanel(state: string = 'checkResult') {
    if (WeCodeExs.views.length > 0) {
      const panel = WeCodeExs.views[0];
      MsgHandler.getCheckResults(panel);
      MsgHandler.updateStaus(panel, state);
      return panel;
    }
    
    return new DocCheck(2, state).createPanel();
  }
}

// 4. 文件检视服务
export class FileReviewService {
  static async reviewFile(filePath: string, lineRange: number[] = []) {
    try {
      const fileStream = fs.createReadStream(filePath);
      const result = await callAliYunReview(fileStream, lineRange) as any;
      
      if (result.code === 200) {
        CultureUtil.log(`${filePath}文档检查任务已创建...`);
        PanelManager.getOrCreateDocCheckPanel();
        return true;
      }
    } catch (error: any) {
      vscode.window.showErrorMessage(`质检服务调用失败: ${error.message}`);
    }
    return false;
  }
}