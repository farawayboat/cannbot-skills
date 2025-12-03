import axios from 'axios';
import dayjs from 'dayjs';
import { WeCodeExs } from './wecodeEx';
const log4js = require('../config/log4jsConfig');


export class CultureUtil { 
  private static baseUrl: string = 'http://124.70.76.89:38085/api/v1';

  // 获取检查规则
  public static async getCheckRules(): Promise<any> {
    const response = await axios.get(`${this.baseUrl}/user/rules`);
    return response.data;
  }
  // 获取检查结果
  public static async getCheckResults(user: string): Promise<any> {
    const response = await axios.get(`${this.baseUrl}/quality-check/result/all?user=${user}`);
    return response.data;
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