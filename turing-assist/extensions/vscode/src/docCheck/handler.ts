import axios from 'axios';
import * as fs from "fs";
import * as vscode from "vscode";


export const ascendOperator = {

async  downloadFile(taskId: string) {
    const url = `http://124.70.76.89:38085/api/v1/quality-check/result/${taskId}`;
    
    // 设置一个有意义的文件名
    const fileName = `质检结果_${taskId}_${new Date().toISOString().split('T')[0]}.csv`;
    
    // 让用户选择保存位置和文件名
    const uri = await vscode.window.showSaveDialog({
        defaultUri: vscode.Uri.file(fileName),
        filters: { 'CSV Files': ['csv'], 'All Files': ['*'] },
        title: `保存任务 ${taskId} 的质检结果`
    });

    if (!uri) {
        return; // 用户取消了
    }

    const filePath = uri.fsPath;

    try {
        // 使用 axios 下载文件
        const response = await axios({
            method: 'GET',
            url: url,
            responseType: 'stream' // 重要：设置为流式响应
        });

        // 创建写入流
        const writer = fs.createWriteStream(filePath);
        
        // 管道传输数据
        response.data.pipe(writer);

        return new Promise((resolve, reject) => {
            writer.on('finish', () => {
                vscode.window.showInformationMessage(`质检结果已下载到: ${filePath}`);
                resolve(filePath);
            });
            
            writer.on('error', (err) => {
                fs.unlink(filePath, () => {}); // 删除不完整的文件
                vscode.window.showErrorMessage(`文件写入失败: ${err.message}`);
                reject(err);
            });
        });

    } catch (error: any) {
        vscode.window.showErrorMessage(`下载失败: ${error.message}`);
        throw error;
    }
},

 async deleteReport(taskId: string) {
    const url = `http://124.70.76.89:38085/api/v1/quality-check/result/delete/${taskId}`;
    
    try {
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

        // 发送 DELETE 请求
        const response = await axios({
            method: 'DELETE',
            url: url,
            timeout: 10000 // 10秒超时
        });

        // 根据响应状态处理结果
        if (response.status === 200 || response.status === 204) {
            vscode.window.showInformationMessage(`任务 ${taskId} 的质检报告已成功删除`);
        } else {
            vscode.window.showWarningMessage(`删除完成，但服务器返回状态: ${response.status}`);
        }

    } catch (error: any) {
        // 处理不同类型的错误
        if (error.code === 'ECONNREFUSED') {
            vscode.window.showErrorMessage('无法连接到服务器，请检查网络连接');
        } else if (error.code === 'ETIMEDOUT') {
            vscode.window.showErrorMessage('请求超时，请稍后重试');
        } else if (error.response) {
            // 服务器返回了错误状态码
            const status = error.response.status;
            if (status === 404) {
                vscode.window.showErrorMessage(`未找到任务 ${taskId} 的质检报告`);
            } else if (status === 403) {
                vscode.window.showErrorMessage('没有权限删除该质检报告');
            } else if (status === 500) {
                vscode.window.showErrorMessage('服务器内部错误，请稍后重试');
            } else {
                vscode.window.showErrorMessage(`删除失败: 服务器错误 (${status})`);
            }
        } else if (error.request) {
            vscode.window.showErrorMessage('网络请求失败，请检查网络连接');
        } else {
            vscode.window.showErrorMessage(`删除失败: ${error.message}`);
        }
        
        throw error;
    }
}
};
