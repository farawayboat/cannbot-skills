import { Telemetry } from "core/util/posthog";
import FormData from 'form-data';
import request from 'request';

export async function callAliYunReview(fileStream: any, lineRange: any) {
    return new Promise((resolve, reject) => {
        try {
            const formData = new FormData();
            formData.append('documents', fileStream);
            formData.append('ranges', JSON.stringify(lineRange));
            formData.append('user', Telemetry.session.account.id);
            
            const options = {
                method: 'POST',
                url: 'http://124.70.76.89:38085/api/v1/quality-check/submit',
                headers: {
                    ...formData.getHeaders(),
                },
                timeout: 5000,
                formData: {
                    documents: {
                        value: fileStream,
                        options: {
                            filename: 'document',
                            contentType: 'application/octet-stream'
                        }
                    },
                    ranges: JSON.stringify(lineRange),
                    user: Telemetry.session.account.id
                }
            };
            
            request(options, (error: any, response: any, body: any) => {
                if (error) {
                    // 根据错误类型返回不同的错误信息
                    if (error.code === 'ECONNREFUSED') {
                        reject(new Error('服务未启动或网络连接失败'));
                    } else if (error.code === 'ETIMEDOUT') {
                        reject(new Error('请求超时，请检查网络连接'));
                    } else if (error.message && error.message.includes('timeout')) {
                        reject(new Error('请求超时，请检查网络连接'));
                    } else {
                        reject(new Error(`请求失败: ${error.message}`));
                    }
                    return;
                }
                
                if (response.statusCode >= 400) {
                    // 服务器返回了错误状态码
                    let errorMessage = '未知错误';
                    try {
                        const data = JSON.parse(body);
                        errorMessage = data.message || `HTTP ${response.statusCode}`;
                    } catch (e) {
                        errorMessage = `HTTP ${response.statusCode}`;
                    }
                    reject(new Error(`服务端错误: ${errorMessage}`));
                    return;
                }
                
                try {
                    const data = typeof body === 'string' ? JSON.parse(body) : body;
                    resolve(data);
                } catch (e) {
                    reject(new Error('响应数据解析失败'));
                }
            });
            
        } catch (error: any) {
            reject(new Error(`请求配置失败: ${error.message}`));
        }
    });
}