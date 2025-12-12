import { Telemetry } from "core/util/posthog";
import FormData from 'form-data';
import request from 'request';

export async function callAliYunReview(fileStream: any, lineRange: any) {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append('documents', fileStream);
    formData.append('ranges', JSON.stringify(lineRange));
    formData.append('user', Telemetry.session.account.id);

    const options = {
      method: 'POST',
      url: 'http://124.70.76.89:38085/api/v1/quality-check/submit',
      formData: formData, // request 会自动处理 multipart/form-data
      timeout: 5000,
      headers: formData.getHeaders() // 手动合并 headers
    };

    request(options, (error, response, body) => {
      if (error) {
        // 错误处理映射到原逻辑
        if (error.code === 'ECONNREFUSED') {
          reject(new Error('服务未启动或网络连接失败'));
        } else if (error.code === 'ETIMEDOUT') {
          reject(new Error('请求超时，请检查网络连接'));
        } else if (error.code === 'ENOTFOUND') {
          reject(new Error('网络错误，无法连接到服务器'));
        } else {
          reject(new Error(`请求失败: ${error.message}`));
        }
        return;
      }

      // 处理 HTTP 错误状态码
      if (response.statusCode < 200 || response.statusCode >= 300) {
        reject(new Error(`服务端错误: ${response.statusCode} - ${body || '未知错误'}`));
        return;
      }

      try {
        // 尝试解析 JSON 响应
        resolve(JSON.parse(body));
      } catch (parseError) {
        // 非 JSON 响应处理
        resolve(body);
      }
    });
  });
}