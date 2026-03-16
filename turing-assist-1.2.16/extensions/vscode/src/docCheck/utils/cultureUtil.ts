import dayjs from 'dayjs';
import request from 'request';
import { WeCodeExs } from './wecodeEx';
const log4js = require('../config/log4jsConfig');

export class CultureUtil {
    private static baseUrl: string = 'http://124.70.76.89:38085/api/v1';

    // 获取检查规则
    public static async getCheckRules(): Promise<any> {
        return new Promise((resolve, reject) => {
            request.get(`${this.baseUrl}/user/rules`, (error, response, body) => {
                if (error) {
                    reject(error);
                } else {
                    try {
                        // 解析响应体为 JSON
                        const data = JSON.parse(body);
                        resolve(data);
                    } catch (parseError) {
                        reject(parseError);
                    }
                }
            });
        });
    }

    // 获取检查结果
    public static async getCheckResults(user: string): Promise<any> {
        return new Promise((resolve, reject) => {
            const url = `${this.baseUrl}/quality-check/result/all?user=${user}`;
            request.get(url, (error, response, body) => {
                if (error) {
                    reject(error);
                } else {
                    try {
                        const data = JSON.parse(body);
                        resolve(data);
                    } catch (parseError) {
                        reject(parseError);
                    }
                }
            });
        });
    }

    private static getLogTime() {
        return dayjs(new Date).format('YYYY-MM-DD HH:mm:ss.SSS');
    }

    public static log(logStr: any, isShow: boolean = true) {
        const logTime = this.getLogTime();
        WeCodeExs.outputChannel.appendLine(`[${logTime}] [info] ${logStr}`);
        if (isShow) {
            WeCodeExs.outputChannel.show(true);
        }
        log4js.info(logStr);
    }
}