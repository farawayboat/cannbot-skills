import { v4 as uuidv4 } from "uuid";

export class StringUtil {
  public static contains(sourceStr: string, targetStr: string) {
    if (sourceStr === null || sourceStr === undefined) {
      return false;
    }
    if (sourceStr.indexOf(targetStr) > -1) {
      return true;
    }
  }

  public static generateUuid(): string {
    return uuidv4().replace(/-/g, '').slice(0, 32);
  }

  public static insert(oriStr: string, subStr: string, index: number) {
    if (index > 0) {
      return oriStr.substring(0, index) + subStr + oriStr.substring(index);
    } else {
      return subStr + oriStr;
    }
  }

  public static isInteger(str: string): boolean {
    return /^-?\d+$/.test(str)
  }

  public static replaceHtmlFromData(replaceParams: any[], html: string) {
    for (let i = 0, len = replaceParams.length; i < len ; i++) {
      let curParam = replaceParams[i];
      if (html.includes(curParam.name)) {
        let reg = new RegExp(curParam.name, 'g');
        html = html.replace(reg, curParam.value);
      }
    }
    return html;
  }
}