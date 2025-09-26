import request from "request";
import { ModelDescription } from "..";
import {
    DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
    DEFAULT_CHAT_MODEL_CONFIGS,
    UTGEN_CONFIG,
    setValue,
} from "./default";


export function getServerConfigJson() {
    const url = 'https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/config.json';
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
                UTGEN_CONFIG.url = jsonData.UTGEN_CONFIG[0].url;
                UTGEN_CONFIG.model = jsonData.UTGEN_CONFIG[0].model;
                setValue(jsonData.UTGEN_MAX_TOKENS);
                DEFAULT_CHAT_MODEL_CONFIGS.push(...jsonData.DEFAULT_CHAT_MODEL_CONFIGS as ModelDescription[]);
                DEFAULT_AUTOCOMPLETE_MODEL_CONFIG.push(...jsonData.DEFAULT_AUTOCOMPLETE_MODEL_CONFIG as ModelDescription[]);
                resolve();
            });
        } catch (err: any) {
            console.error(`ERROR: ${err.message}`);
            reject(err);
        }
    });
}