import { Telemetry } from "core/util/posthog";
import FormData from 'form-data';
import request from 'request';

export async function callAliYunReview(fileStream: any, lineRange: any) {
    return new Promise((resolve, reject) => {
        try {
            // 创建 FormData 对象
            const formData = new FormData();
            
            // 添加文件流
            formData.append('documents', fileStream, {
                contentType: 'application/octet-stream'
            });
            
            // 添加 ranges 参数
            formData.append('ranges', JSON.stringify(lineRange));
            
            // 添加 user 参数
            formData.append('user', Telemetry.session.account.id);

             // 获取 FormData 的 headers
            const headers = formData.getHeaders();
            
            // 禁用分块传输：删除 transfer-encoding 头
            delete headers['transfer-encoding'];
            
            // 计算 Content-Length
            try {
                const contentLength = formData.getLengthSync();
                headers['Content-Length'] = contentLength.toString();
            } catch (e) {
                // 如果无法同步获取长度，回退到分块传输
                console.warn('无法计算 Content-Length，使用分块传输');
            }
            // 构建请求选项
            const options = {
                method: 'POST',
                url: 'http://124.70.76.89:38085/api/v1/quality-check/submit',
                headers: headers,  // 使用 FormData 生成的 headers
                timeout: 5000,
                body: formData  // 直接传递 FormData 对象作为 body
            };
            
            // 发送请求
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