
import axios from 'axios';
import { Telemetry } from "core/util/posthog";
import FormData from 'form-data';

export async function callAliYunReview(fileStream: any, lineRange: any) {
  try {
    const formData = new FormData();
    formData.append('documents', fileStream);
    formData.append('ranges', JSON.stringify(lineRange));
    formData.append('user', Telemetry.session.account.id);
    
    const response = await axios.post(
      'http://124.70.76.89:38085/api/v1/quality-check/submit', 
      formData, 
      {
        headers: {
          ...formData.getHeaders(),
        },
        timeout: 1000, // 添加超时设置
      }
    );
    
    return response.data;
    
  } catch (error: any) {
    // 根据错误类型返回不同的错误信息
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
