export class StringUtil {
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