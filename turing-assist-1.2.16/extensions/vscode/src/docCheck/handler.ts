import * as fs from "fs";
import request from 'request';
import * as vscode from "vscode";

export const ascendOperator = {
  async downloadFile(taskId: string) {
    const url = `http://124.70.76.89:38085/api/v1/quality-check/result/${taskId}`;
    const fileName = `质检结果_${taskId}_${new Date().toISOString().split('T')[0]}.csv`;
    
    const uri = await vscode.window.showSaveDialog({
      defaultUri: vscode.Uri.file(fileName),
      filters: { 'CSV Files': ['csv'], 'All Files': ['*'] },
      title: `保存任务 ${taskId} 的质检结果`
    });
    
    if (!uri) return;
    
    const filePath = uri.fsPath;
    
    return new Promise<string>((resolve, reject) => {
      // 创建写入流
      const writer = fs.createWriteStream(filePath);
      
      // 使用 request 发起请求
      request.get(url)
        .on('response', (response) => {
          // 检查 HTTP 状态码
          if (response.statusCode < 200 || response.statusCode >= 300) {
            const errMsg = `服务端错误: ${response.statusCode} ${response.statusMessage || ''}`;
            vscode.window.showErrorMessage(errMsg);
            writer.end(); // 关闭写入流
            return reject(new Error(errMsg));
          }
        })
        .on('error', (err) => {
          // 请求错误处理
          vscode.window.showErrorMessage(`下载失败: ${err.message}`);
          writer.end();
          reject(err);
        })
        .pipe(writer) // 管道传输到文件
        .on('finish', () => {
          // 下载完成处理
          vscode.window.showInformationMessage(`质检结果已下载到: ${filePath}`);
          resolve(filePath); // 明确传递返回值
        })
        .on('error', (err) => {
          // 文件写入错误处理
          fs.unlink(filePath, () => {}); // 删除不完整文件
          vscode.window.showErrorMessage(`文件写入失败: ${err.message}`);
          reject(err);
        });
    });
  },
  
  async deleteReport(taskId: string) {
    const url = `http://124.70.76.89:38085/api/v1/quality-check/result/delete/${taskId}`;
    
    // 显示确认对话框
    const choice = await vscode.window.showWarningMessage(
      `确定要删除任务 ${taskId} 的质检报告吗？此操作不可恢复。`,
      { modal: true },
      '确定删除',
      '取消'
    );
    
    if (choice !== '确定删除') {
      vscode.window.showInformationMessage('已取消删除操作');
      return;
    }
    
    try {
      // 使用 request 发送 DELETE 请求
      return new Promise<void>((resolve, reject) => { // 明确指定 Promise<void>
        request.delete(url, { timeout: 10000 }, (error, response, body) => {
          if (error) {
            // 处理网络相关错误
            if (error.code === 'ECONNREFUSED') {
              vscode.window.showErrorMessage('无法连接到服务器，请检查网络连接');
              return reject(new Error('连接被拒绝'));
            }
            if (error.code === 'ETIMEDOUT') {
              vscode.window.showErrorMessage('请求超时，请稍后重试');
              return reject(new Error('请求超时'));
            }
            if (error.code === 'ENOTFOUND') {
              vscode.window.showErrorMessage('网络请求失败，请检查网络连接');
              return reject(new Error('域名解析失败'));
            }
            vscode.window.showErrorMessage(`删除失败: ${error.message}`);
            return reject(new Error(`网络错误: ${error.message}`));
          }
          
          // 处理 HTTP 状态码
          const statusCode = response.statusCode;
          if (statusCode === 200 || statusCode === 204) {
            vscode.window.showInformationMessage(`任务 ${taskId} 的质检报告已成功删除`);
            resolve(); // 对于 Promise<void>，resolve() 不需要参数
          } else {
            // 处理服务器返回的错误状态码
            const errMsg = `删除完成，但服务器返回状态: ${statusCode}`;
            vscode.window.showWarningMessage(errMsg);
            reject(new Error(`服务器错误状态码: ${statusCode}`));
          }
        });
      });
    } catch (error: any) {
      // 统一错误处理
      if (error.response) {
        const status = error.response.status;
        switch(status) {
          case 404:
            vscode.window.showErrorMessage(`未找到任务 ${taskId} 的质检报告`);
            break;
          case 403:
            vscode.window.showErrorMessage('没有权限删除该质检报告');
            break;
          case 500:
            vscode.window.showErrorMessage('服务器内部错误，请稍后重试');
            break;
          default:
            vscode.window.showErrorMessage(`删除失败: 服务器错误 (${status})`);
        }
      } else {
        vscode.window.showErrorMessage(`删除失败: ${error.message}`);
      }
      throw error;
    }
  }
};