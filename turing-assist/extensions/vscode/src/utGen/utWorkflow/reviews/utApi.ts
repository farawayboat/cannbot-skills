import { Telemetry } from "core/util/posthog";
import * as path from 'path';
import request from 'request';
import * as vscode from 'vscode';
import { CultureUtil } from "../../utils/cultureUtil";
// 统一的错误处理器
class ApiErrorHandler {
    static handleError(error: any): never {
        if (error.code === 'ECONNREFUSED') {
            throw new Error('服务未启动或网络连接失败');
        } else if (error.code === 'ETIMEDOUT') {
            throw new Error('请求超时，请检查网络连接');
        } else if (error.statusCode) {
            // 服务器返回了错误状态码
            throw new Error(`服务端错误: ${error.statusCode} - ${error.body?.message || '未知错误'}`);
        } else if (error.message) {
            // 请求已发送但没有收到响应或其他错误
            throw new Error('网络错误，无法连接到服务器');
        } else {
            // 其他错误
            throw new Error(`请求失败: ${error}`);
        }
    }
}

// API 工具类
export class ApiUtils {
    private static BASE_URL = 'http://123.57.215.191:48268/api/v1';
    
    static setup(utWorkFlowUrl: any) {
        this.BASE_URL = utWorkFlowUrl;
    }
    
    static async post<T = any>(endpoint: string, data: any, config?: any): Promise<T> {
        return new Promise((resolve, reject) => {
            const options = {
                url: `${this.BASE_URL}${endpoint}`,
                method: 'POST',
                json: data,
                timeout: 3000,
                ...config
            };
            
            request(options, (error: any, response: any, body: any) => {
                if (error) {
                    // 构造类似axios的错误对象
                    const enhancedError = {
                        ...error,
                        statusCode: response?.statusCode,
                        body: body
                    };
                    try {
                        ApiErrorHandler.handleError(enhancedError);
                    } catch (handledError) {
                        reject(handledError);
                    }
                } else if (response.statusCode >= 400) {
                    // 处理HTTP错误状态码
                    const httpError = {
                        statusCode: response.statusCode,
                        body: body,
                        message: `HTTP Error: ${response.statusCode}`
                    };
                    try {
                        ApiErrorHandler.handleError(httpError);
                    } catch (handledError) {
                        reject(handledError);
                    }
                } else {
                    resolve(body);
                }
            });
        });
    }
    
    static async get<T = any>(endpoint: string, config?: any): Promise<T> {
        return new Promise((resolve, reject) => {
            const options = {
                url: `${this.BASE_URL}${endpoint}`,
                method: 'GET',
                timeout: 3000,
                ...config
            };
            
            request(options, (error: any, response: any, body: any) => {
                if (error) {
                    // 构造类似axios的错误对象
                    const enhancedError = {
                        ...error,
                        statusCode: response?.statusCode,
                        body: body
                    };
                    try {
                        ApiErrorHandler.handleError(enhancedError);
                    } catch (handledError) {
                        reject(handledError);
                    }
                } else if (response.statusCode >= 400) {
                    // 处理HTTP错误状态码
                    const httpError = {
                        statusCode: response.statusCode,
                        body: body,
                        message: `HTTP Error: ${response.statusCode}`
                    };
                    try {
                        ApiErrorHandler.handleError(httpError);
                    } catch (handledError) {
                        reject(handledError);
                    }
                } else {
                    try {
                        // 解析JSON响应
                        const parsedBody = typeof body === 'string' ? JSON.parse(body) : body;
                        resolve(parsedBody);
                    } catch (parseError) {
                        reject(parseError);
                    }
                }
            });
        });
    }
    
    static async delete<T = any>(endpoint: string, config?: any): Promise<T> {
        return new Promise((resolve, reject) => {
            const options = {
                url: `${this.BASE_URL}${endpoint}`,
                method: 'DELETE',
                timeout: 3000,
                ...config
            };
            
            request(options, (error: any, response: any, body: any) => {
                if (error) {
                    // 构造类似axios的错误对象
                    const enhancedError = {
                        ...error,
                        statusCode: response?.statusCode,
                        body: body
                    };
                    try {
                        ApiErrorHandler.handleError(enhancedError);
                    } catch (handledError) {
                        reject(handledError);
                    }
                } else if (response.statusCode >= 400) {
                    // 处理HTTP错误状态码
                    const httpError = {
                        statusCode: response.statusCode,
                        body: body,
                        message: `HTTP Error: ${response.statusCode}`
                    };
                    try {
                        ApiErrorHandler.handleError(httpError);
                    } catch (handledError) {
                        reject(handledError);
                    }
                } else {
                    try {
                        // 解析JSON响应
                        const parsedBody = typeof body === 'string' ? JSON.parse(body) : body;
                        resolve(parsedBody);
                    } catch (parseError) {
                        reject(parseError);
                    }
                }
            });
        });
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
            let timestamp = CultureUtil.getLogTime();
            if(fileExtension === '.cpp') {
            defaultFileName = `test_${defaultFileName}_${timestamp}${fileExtension}`;
            }else {
            defaultFileName = `log_${timestamp}${fileExtension}`;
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