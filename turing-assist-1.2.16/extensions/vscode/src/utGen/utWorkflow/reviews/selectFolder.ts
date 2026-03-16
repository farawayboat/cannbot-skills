import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { WeCodeEx } from "../../utils/wecodeEx";
import { MsgHandlers, UtWorkflowView } from "../view";

const REQUIRED_FOLDERS = ['docs', 'examples', 'op_host', 'tests', 'op_kernel'];

// 提取常量，避免魔法字符串
const PANEL_TITLE = 'utWorkflow';
const CREATE_TABLE_IS_SHOW = 'createTableIsShow';

// 创建文件夹检查器类，提高可测试性
class FolderChecker {
  constructor(private requiredFolders: string[]) {}

  async checkRequiredFolders(root: string): Promise<boolean> {
    console.log(`正在检查文件夹: ${root}`);
    
    try {
      const entries = await fs.promises.readdir(root, { withFileTypes: true });
      
      // 获取当前文件夹下的所有目录名称
      const folderNames = entries
        .filter(entry => entry.isDirectory())
        .map(entry => entry.name);
      
      // 检查是否包含所有必需的文件夹
      return this.requiredFolders.every(folderName =>
        folderNames.includes(folderName)
      );
    } catch (error: any) {
      console.error(`检查文件夹失败: ${error.message}`);
      vscode.window.showErrorMessage(`检查文件夹失败: ${error.message}`);
      return false;
    }
  }
}

// 创建面板管理器，处理面板的创建和更新逻辑
class PanelManager {
  static async handlePanelCreation(
    hasAllRequiredFolders: boolean,
    rootPath: string
  ): Promise<void> {
    const existingPanel = WeCodeEx.views.find(view => view.title === PANEL_TITLE);
    
    if (existingPanel) {
      console.log('utWorkflow panel already exists, updating...');
      const displayName = hasAllRequiredFolders ? path.basename(rootPath) : '';
      MsgHandlers.updateVal(existingPanel, CREATE_TABLE_IS_SHOW, displayName);
      return;
    }
    
    // 只有不存在面板时才创建新面板
    const displayName = hasAllRequiredFolders ? path.basename(rootPath) : '';
    new UtWorkflowView(2, CREATE_TABLE_IS_SHOW, displayName).createPanel();
  }
}

// 重构主函数，提高可读性
async function checkRequiredFolders(root: string): Promise<void> {
  const folderChecker = new FolderChecker(REQUIRED_FOLDERS);
  const hasAllRequiredFolders = await folderChecker.checkRequiredFolders(root);
  
  if (hasAllRequiredFolders) {
    console.log(`文件夹 ${path.basename(root)} 包含所有必需的文件夹`);
  }
  
  await PanelManager.handlePanelCreation(hasAllRequiredFolders, root);
}

// 添加类型定义和更好的错误处理
export const filterSelectFolder = async (uri: vscode.Uri): Promise<void> => {
  try {
    await checkRequiredFolders(uri.fsPath);
  } catch (error: any) {
    console.error(`处理文件夹选择失败: ${error.message}`);
    vscode.window.showErrorMessage(`处理文件夹选择失败: ${error.message}`);
    throw error; // 重新抛出错误，让调用者知道失败
  }
};

