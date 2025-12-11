import request from "request";
import {
    setValue
} from "./prompt";

export async function getServerPrompt(): Promise<void> {
    const url = 'https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/prompt.json';
    const options = {
        url: url,
        method: 'GET',
        headers: {"Content-Type": "application/json"},
        strictSSL: false,
    };

    return new Promise<void>((resolve, reject) => {
        try {
            request(options, (error, response, body) => {                
                if (response.statusCode !== 200) {
                    console.error(`请求失败，状态码${response.statusCode}，状态消息：${response.statusMessage}`);
                    return;
                }

                const jsonData = JSON.parse(body);
                setValue(jsonData.ANALYSIS_AGENT_PROMPT, jsonData.REVIEW_AGENT_PROMPT, jsonData.CHECK_AGENT_PROMPT);
                resolve();
            });
        } catch (error: any) {
            console.error(`ERROR: ${error.message}`);
            reject(error);
        }
    });
}

// export async function getPrompt(): Promise<void> {
//     const content = fs.readFileSync("D:\\scx\\ai_assistant\\turing-assist\\prompt.json", "utf-8");
//     const jsonData = JSON.parse(content);
//     setValue(jsonData.ANALYSIS_AGENT_PROMPT, jsonData.REVIEW_AGENT_PROMPT, jsonData.CHECK_AGENT_PROMPT);
// }