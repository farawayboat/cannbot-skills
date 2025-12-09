import axios, { AxiosRequestConfig } from 'axios';
import { Telemetry } from "core/util/posthog";
import * as path from 'path';
import * as vscode from 'vscode';

// 统一的错误处理器
class ApiErrorHandler {
  static handleError(error: any): never {
    if (error.code === 'ECONNREFUSED') {
      throw new Error('服务未启动或网络连接失败');
    } else if (error.code === 'ETIMEDOUT') {
      throw new Error('请求超时，请检查网络连接');
    } else if (error.response) {
      // 服务器返回了错误状态码
      throw new Error(`服务端错误: ${error.response.status} - ${error.response.data?.message || '未知错误'}`);
    } else if (error.request) {
      // 请求已发送但没有收到响应
      throw new Error('网络错误，无法连接到服务器');
    } else {
      // 其他错误
      throw new Error(`请求失败: ${error.message}`);
    }
  }
}

// API 工具类
export class ApiUtils {
  private static  BASE_URL = 'http://123.57.215.191:48268/api/v1';
  
  static setup(utWorkFlowUrl:any) {
    this.BASE_URL = utWorkFlowUrl
  }

  static async post<T = any>(endpoint: string, data: any, config?: AxiosRequestConfig): Promise<T> {
    try {
      const response = await axios.post(`${this.BASE_URL}${endpoint}`, data, {
        timeout: 3000,
        ...config
      });
      return response.data;
    } catch (error) {
      ApiErrorHandler.handleError(error);
    }
  }
  
  static async get<T = any>(endpoint: string, config?: AxiosRequestConfig): Promise<T> {
    try {
      const response = await axios.get(`${this.BASE_URL}${endpoint}`, {
        timeout: 3000,
        ...config
      });
      return response.data;
    } catch (error) {
      ApiErrorHandler.handleError(error);
    }
  }
  
  static async delete<T = any>(endpoint: string, config?: AxiosRequestConfig): Promise<T> {
    try {
      const response = await axios.delete(`${this.BASE_URL}${endpoint}`, {
        timeout: 3000,
        ...config
      });
      return response.data;
    } catch (error) {
      ApiErrorHandler.handleError(error);
    }
  }
}

// 原始函数优化版本
export async function callAliYunReview(paramObj: Object) {
  
  const requestData = {
    ...paramObj,
    user_id: Telemetry.session.account.id
  };
  
  return await ApiUtils.post('/tasks', requestData);
}

export async function getUtWorkFlowData() {
  return await ApiUtils.get(`/tasks?user_id=${Telemetry.session.account.id}`);
}

export async function getUtWorkFlowStatus(task_id: string) {
  return await ApiUtils.get(`/tasks/${task_id}/status`);
}

export async function cancelUtWorkFlow(task_id: string) {
  return await ApiUtils.post(`/tasks/${task_id}/abort`, {});
}

export async function deleteRecord(task_id: string) {
  return await ApiUtils.delete(`/tasks/${task_id}`);
}

export async function searchDetail(task_id: string) {
  return await ApiUtils.get(`/tasks/${task_id}/details`);
}

// 文件保存函数保持不变
export async function saveStringToFile(
  content: string,
  defaultFileName?: string,
  fileExtension: string = '.cpp'
): Promise<void> {
  try {
    // 如果没有提供默认文件名，使用时间戳生成
    if (!defaultFileName) {
      const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
      defaultFileName = `download-${timestamp}${fileExtension}`;
    }
    
    // 显示保存对话框
    const uri = await vscode.window.showSaveDialog({
      defaultUri: vscode.Uri.file(defaultFileName),
      filters: {
        'Text Files': ['cpp'],
        'All Files': ['*']
      },
      saveLabel: '下载'
    });
    
    if (uri) {
      // 创建 Uint8Array 格式的内容
      const uint8Array = new TextEncoder().encode(content);
      // 写入文件
      await vscode.workspace.fs.writeFile(uri, uint8Array);
      // 显示成功消息
      vscode.window.showInformationMessage(`文件已保存: ${path.basename(uri.fsPath)}`);
      // 可选：在编辑器中打开文件
      const document = await vscode.workspace.openTextDocument(uri);
      await vscode.window.showTextDocument(document);
    }
  } catch (error) {
    vscode.window.showErrorMessage(`保存文件失败: ${error}`);
  }
}