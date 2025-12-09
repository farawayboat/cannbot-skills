import { Telemetry } from 'core/util/posthog';
import { appendFileSync, existsSync, readFileSync, writeFileSync } from 'fs';
import { basename, dirname, extname, join, resolve } from 'path';
import { DocumentSymbol, Position, TextEditor, Uri, window, workspace } from "vscode";
import { getInstallationPathSync } from '../utils/configuration';
import { CultureUtil } from '../utils/cultureUtil';
import { mkdirRecursive } from '../utils/fsUtil';
import { ProgramAnalysisUtil } from '../utils/programAnalysisUtil';
import { ASCEND_OPERATOR_CFG, GEN_COUNT_PER_GROUP } from './config/ascendOperator';
const log4js = require('./config/log4jsConfig');

export const ascendOperator = {

  async getDefaultLine(editor: TextEditor) {
    const line  = editor.selection.active.line;
    const outlines: DocumentSymbol[] = await ProgramAnalysisUtil.getFileOutlines(
      editor.document.uri.fsPath,
      new Map<string, any>()
    );
    let defaultLine = line;
    for (const outline of outlines) {
      const range = outline.range;
      if (range.start.line <= line && range.end.line >= line) {
        defaultLine = range.start.line > 0 ? range.start.line -1 : 0;
        break;
      }
    }
    const texts = editor.document.getText().replace(/\r/g, '').split('\n');
    if (defaultLine === 0 || !texts[defaultLine]) {
      return defaultLine;
    }
    while (defaultLine) {
      if (!texts[defaultLine]) {
        return defaultLine;
      }
      defaultLine--;
    }
    return defaultLine;
  },

  getTemplateDate() {
    const projectPath = resolve(__dirname, 'tsc/src/extensions/vscode/src');
    const templatePath = join(projectPath, '/utGen/templates/ascendOperator.json');
    if (!existsSync(templatePath)) {
      return {};
    }
    let templateStr = CultureUtil.readFileToText(templatePath);
    return JSON.parse(templateStr);
  },

  getCachePath(filePath: string, defaultLine: number, operator: string) {
    filePath = encodeURIComponent(filePath);
    const dir = join(getInstallationPathSync(), 'ascend', 'preview', operator, `${filePath}_${defaultLine}`);
    mkdirRecursive(dir);
    const result = join(dir, `preview${extname(filePath)}`);
    return result;
  },

  getShape(name: string, mValue: string, kValue: string, promptTemplate: any) {
    let m = mValue.replace(/\[/g, '').replace(/\]/g, '').trim();
    let k = kValue.replace(/\[/g, '').replace(/\]/g, '').trim();
    let shape = `{${m}, ${k}}`
    promptTemplate = promptTemplate.replaceAll(`#[${name}]`, shape);
    return promptTemplate;
  },

  getGatherOutShape(name: string, value: string, promptTemplate: any) {
    if (!value) {
        return '';
    }
    let splits = value.split(',');
    return this.getShape(name, splits[0], splits[1], promptTemplate);
  },

  getInputTensorScaleShape(inputTensorShape: string, promptTemplate: any, Shape1:string, Shape2:string) {
    if (!inputTensorShape) {
        return '';
    }
    let splits = inputTensorShape.split(',');
    let x1_m_org = splits[0].replace(/\[/g, '').replace(/\]/g, '').trim();
    let x1_k_org = splits[1].replace(/\[/g, '').replace(/\]/g, '').trim();
    let x2_k_org = splits[2].replace(/\[/g, '').replace(/\]/g, '').trim();
    let x2_n_org = splits[3].replace(/\[/g, '').replace(/\]/g, '').trim();
    let x2_k = x2_k_org == x1_k_org ? x2_k_org : x2_n_org;
    let x2_n = x2_k_org == x1_k_org ? x2_n_org : x2_k_org;
    let inprtX1Shape = `{${x1_m_org}, ${x1_k_org}}`;
    let inprtX2Shape = `{${x2_k}, ${x2_n}}`;
    promptTemplate = promptTemplate.replaceAll(Shape1, inprtX1Shape);
    promptTemplate = promptTemplate.replaceAll(Shape2, inprtX2Shape);
    return promptTemplate;
  },
  getTensorScaleShape(inputTensorShape: string, promptTemplate: any, Shape1:string, Shape2:string) {
    if (!inputTensorShape) {
      return '';
  }
    let splits = inputTensorShape.split(',');
    let x1_m_org = splits[0].replace(/\[/g, '').replace(/\]/g, '').trim();
    let x1_k_org = splits[1].replace(/\[/g, '').replace(/\]/g, '').trim();
    if(splits.length >= 4) {
      let x2_k_org = splits[2].replace(/\[/g, '').replace(/\]/g, '').trim();
      let x2_n_org = splits[3].replace(/\[/g, '').replace(/\]/g, '').trim();
      let x2_k = x2_k_org == x1_k_org ? x2_k_org : x2_n_org;
      let x2_n = x2_k_org == x1_k_org ? x2_n_org : x2_k_org;
      let inprtX1Shape = `{${x1_m_org}, ${x1_k_org}}`;
      let inprtX2Shape = `{${x2_k}, ${x2_n}}`;
      promptTemplate = promptTemplate.replaceAll(Shape1, inprtX1Shape);
      promptTemplate = promptTemplate.replaceAll(Shape2, inprtX2Shape);
    }else {
      let inprtS1Shape = `{${x1_m_org}}`;
      let inprtS2Shape = `{${x1_k_org}}`;
      promptTemplate = promptTemplate.replaceAll(Shape1, inprtS1Shape);
      promptTemplate = promptTemplate.replaceAll(Shape2, inprtS2Shape);
    }
    return promptTemplate;
  },
  getInputTensorDType(name: string, value: string, promptTemplate: any){
    if(!value) {
        return '';
    }
    let splits = value.split(',');
    let dType = splits[0].replace(/\[/g, '').replace(/'/g, '').trim();
    let type = dType == 'fp16' ? 'DT_FLOAT16' : 'DT_BF16';
    promptTemplate = promptTemplate.replaceAll(`#[${name}]`, type);
    return promptTemplate;
  },
  getInAndOutTensorDtypeV2(name:string,value:string,promptTemplate:any) {
    if(!value) {
      return '';
    }
    const cleanedStr = value.replace(/["[\]]/g,'').replace(/ /g,'');
    // 按逗号分隔
    const processedValues = cleanedStr.split(',');
    for(let item of processedValues) {
      if(item==='fp8_e4m3fn') {
        promptTemplate = promptTemplate.replace(`#[${name}]`,'DT_FLOAT8_E4M3FN')
      }
      if(item === 'fp16') {
        promptTemplate = promptTemplate.replace(`#[${name}]`,'DT_FLOAT16')
      }
      if(item === 'hif8') {
        promptTemplate = promptTemplate.replace(`#[${name}]`,'DT_HIFLOAT8')
      }
      if(item === 'fp8_e5m2') {
        promptTemplate = promptTemplate.replace(`#[${name}]`,'DT_FLOAT8_E5M2')
      }
      if(item === 'bf16') {
        promptTemplate = promptTemplate.replace(`#[${name}]`,'DT_BF16')
      }
    }
    promptTemplate = promptTemplate.replaceAll(`#[${name}]`,'DT_FLOAT')
    return promptTemplate
  },
  fieldExtraProcess(fieldName: string, fieldValue: string, promptTemplate: any) {
    switch(fieldName) {
      case 'input_tensor_shape':
        promptTemplate = this.getInputTensorScaleShape(fieldValue, promptTemplate,'#[input_x1_shape]','#[input_x2_shape]');
        break;
      case 'tensor_scale_shape':
        promptTemplate = this.getTensorScaleShape(fieldValue, promptTemplate,'#[x1_scale_shape]','#[x2_scale_shape]');
        break;
      case 'input_tensor_dtype':
      case 'gather_out_dtype':
      case 'output_dtype':
        promptTemplate = this.getInputTensorDType(fieldName, fieldValue, promptTemplate);
        break;
      case 'gather_out_shape':
      case 'output_shape':
        promptTemplate = this.getGatherOutShape(fieldName, fieldValue, promptTemplate);
        break;
      case 'input_tensor_dtype_v2':
      case 'output_tensor_dtype_v2':
        promptTemplate = this.getInAndOutTensorDtypeV2(fieldName,fieldValue,promptTemplate);
        break
      default:
        break;
    }
    return promptTemplate;
  },

  // 判断字段是否需要额外处理
  judgeFieldNeedProcess(fieldName: string) {
    return (
        fieldName == 'input_tensor_shape' ||
        fieldName == 'input_tensor_dtype' ||
        fieldName == 'gather_out_dtype' ||
        fieldName == 'output_dtype' ||
        fieldName == 'gather_out_shape' ||
        fieldName == 'output_shape' ||
        fieldName == 'tensor_scale_shape' ||
        fieldName == 'input_tensor_dtype_v2' ||
        fieldName == 'output_tensor_dtype_v2'
    );
  },

  // 生成算子prompt
  genPrompt(template: any, data: any) {
    const promptExample = template['example'];
    let promptTemplate = template['template'];
    for (let fieldName in data) {
      let value = data[fieldName];
      if (typeof value === 'string') {
        value =value.replace(/'/g, '').trim();
      }
      if (!this.judgeFieldNeedProcess(fieldName)) {
        let fieldKey = `#[${fieldName}]`;
        promptTemplate = promptTemplate.replaceAll(fieldKey, value);
        continue;
      }
      promptTemplate = this.fieldExtraProcess(fieldName, value.toString(), promptTemplate);
    }
    return `${promptExample}\n${promptTemplate}`;
  },

  async batchUtGen(template: any, groupData: any[], operator: string) {
    let llmResponsePromises = [];
    let utHeaders = []
    let configTokenLength: number | undefined = 0; //vscode.workspace.getConfiguration('UTGen').get('promptTokenLength');
    let defaultLength = template['example'].length - template['template'].length;
    let tokenLength: number = configTokenLength && configTokenLength > 0 ? configTokenLength : defaultLength;
    for (let key in groupData) {
      let data = groupData[key];
      const prompt = this.genPrompt(template, data);
      log4js.info(`大模型生成算子 prompt: \n` + prompt);
      let splitKey = `// UT for op "${operator}"`;
      const promptSplits = prompt.split(splitKey)
      if (promptSplits.length == 2) {
        utHeaders.push(promptSplits[1]);
      }
      llmResponsePromises.push(CultureUtil.requestLlmCommon(prompt, tokenLength, 0.25, 1))
    }
    return {
      promises: llmResponsePromises,
      utHeaders: utHeaders
    };
  },

  // 将生成成功的算子用例写入json文件
  fillJsonFile(resultFilePath: string, jsonList: any[]) {
    const nameParts = basename(resultFilePath).split('.');
    const cacheName = nameParts.slice(0, nameParts.length - 1);
    const cacheFilePath = cacheName.join('.') + '.json';
    const cacheObjPath = join(dirname(resultFilePath), cacheFilePath);
    let jsonArray: any[] = [];
    if (existsSync(cacheObjPath)) {
      jsonArray = JSON.parse(CultureUtil.readFileToText(cacheObjPath));
    }
    const resultJson = [...jsonArray, ...jsonList];
    const jsonString = JSON.stringify(resultJson, null, 4);
    writeFileSync(cacheObjPath, jsonString, { encoding: 'utf-8' });
  },

  // 将生成成功的UT用例追加到文件结尾
  fillPreviewFile(resultFilePath: string, codes: string[]) {
    const codeString = codes.join('\n');
    appendFileSync(resultFilePath, codeString, { encoding: 'utf-8' })
  },

  // 拼接prompt, 调用大模型，返回生成成功和失败的数量
  async genByGroup(panel: any, operator: string, groupData: any[], reqId: number) {
    const templateData = this.getTemplateDate();
    let template;
    for (let ascendOperatorName in templateData) {
      if (ascendOperatorName == operator) {
        template = templateData[ascendOperatorName];
        break;
      }
    }
    if (!template) {
      log4js.info(`未找到对应的算子模板: \n` + operator);
      return { succ: 0, fail: groupData.length };
    }
    let resultFilePath = this.getCachePath(panel.filePath, panel.defaultLine, operator);
    let succNum = 0;
    let jsonList: any[] = [];
    let retCodes: any[] = [];
    log4js.info(`算子模板类型: \n` + operator)
    let startTime = new Date().getTime();
    const batchResult = await this.batchUtGen(template, groupData, operator);
    const llmResponsePromises = batchResult['promises'];
    const utHeaders = batchResult['utHeaders']
    const llmResponses = await Promise.all(llmResponsePromises);
    if (!panel[reqId]) {
      return;
    }
    for (let i=0; i < llmResponses.length; i++) {
      let llmResponse = llmResponses[i];
      const utHeader = utHeaders[i];
      const promptLength = llmResponse?.promptLength;
      const time = llmResponse?.time;
      const response = utHeader + JSON.parse(llmResponse?.body)?.choices[0]?.text;
      log4js.info(`大模型生成算子结果: \n` + response);
      if (CultureUtil.checkCodeCompleteness(response)) {
        succNum++;
        retCodes.push(response);
        let data = this.getDataFromGroupData(groupData, response);
        if (data) {
          jsonList.push(data);
        }
        this.sendTelemetry({cacheHit: false, accepted:false, promptLength: promptLength, time: time});
      }
    }
    let endTime = new Date().getTime()
    log4js.info(`模型生成结束， 所用事件(ms): ${endTime - startTime}\n`);
    this.fillPreviewFile(resultFilePath, retCodes);
    this.fillJsonFile(resultFilePath, jsonList);
    let failNum = groupData.length - succNum;
    log4js.info(`结果: succ: ${succNum}, fail: ${failNum}\n`);
    return { succ: succNum, fail: failNum};
  },

  getDataFromGroupData(groupData: any[], UtCode: string) {
    let codes = UtCode.split('\n');
    let caseNameCode = codes.filter((line: string) => line.startsWith('// case_name: '));
    if (!caseNameCode.length) {
      return;
    }
    caseNameCode = caseNameCode.map((line: string) => line.replace('// case_name: ', '').trim());
    let caseName = caseNameCode[0];
    let data = groupData.find((input: any) => input.case_name == caseName);
    return data;
  },

  async batchGen(panel: any, operator: string, data: any[], totalCount: number, reqId: number) {
    if (!panel[reqId]) {
      return;
    }
    const dataLen = data.length;
    const cacheCount = totalCount - dataLen;
    let succCount = cacheCount;
    let failCount = 0;
    const previewPath = this.getCachePath(panel.filePath, panel.defaultLine, operator);
    if (cacheCount > 0) {
      this.sendTelemetry({cacheHit: true, cacheHitCount: cacheCount});
    }
    if (!dataLen) {
      CultureUtil.log('用例无修改，缓存全部命中，使用缓存');
      panel.webview.postMessage({
        command: 'returnGenerateProgress',
        data: {totalCount, succCount, failCount, previewPath },
      });
      return;
    }
    if (dataLen < totalCount) {
      CultureUtil.log(`命中缓存${cacheCount}个，剩余${dataLen}个待生成`);
    }
    const totalBatches = Math.ceil(data.length / GEN_COUNT_PER_GROUP);
    for (let i = 0; i < totalBatches; i++) {
      if (!panel[reqId]) {
        break;
      }
      const batchData = data.slice(i * GEN_COUNT_PER_GROUP, (i + 1) * 5);
      CultureUtil.log(`正在生成[${i + 1}/${totalBatches}]批, 共${batchData.length}个用例`);
      const result: any = await this.genByGroup(panel, operator, batchData, reqId);
      if (!panel[reqId]) {
        break;
      }
      succCount += result.succ;
      failCount += result.fail;
      panel.webview.postMessage({
        command: 'returnGenerateProgress',
        data: {totalCount, succCount, failCount, previewPath },
      });
      const preview = succCount ? `，点击预览: ${previewPath}` : '';
      CultureUtil.log(
        `[${i + 1}/${totalBatches}]批生成完成，成功生成${succCount}个用例（使用缓存${cacheCount}个），失败${failCount}个用例${preview}`
      )
      panel.genPrograss = { totalCount, succCount, failCount, preview };
    }
  },

  filterExists(cachePath: string, data: any[]) {
    const cacheObjPath = join(dirname(cachePath), 'preview.json');
    if (!existsSync(cacheObjPath)) {
      return data;
    }
    let cacheObj: any = {};
    try {
      const cacheData: any[] = JSON.parse(readFileSync(cacheObjPath).toString());
      for (const cache of cacheData) {
        cacheObj[cache.case_name] = cache;
      }
    } catch (error) {
      return data;
    }
    if (!Object.keys(cacheObj).length) {
      return data;
    }
    const cacheTexts = readFileSync(cachePath).toString().split('\n');
    let existCaseName = cacheTexts.filter((line: string) =>line.startsWith('// case_name: '));
    existCaseName = existCaseName.map((line: string)=> {
      return line.replace('// case_name: ', '').trim();
    });
    data = data.filter((input: any) => {
      return !this.inputEqCache(input, cacheObj);
    });
    return data;
  },

  inputEqCache(input: any, cacheObj: any) {
    const cache = cacheObj[input.case_name];
    if (!cache) {
      return false
    }
    if (Object.keys(input).length !== Object.keys(cache).length) {
      return false;
    }
    for (const field of Object.keys(input)) {
      if (input[field] !== cache[field]) {
        return false;
      }
    }
    return true;
  },

  getTmpPath(filePath: string) {
    const dir = join(getInstallationPathSync(), 'ascend', 'unsave');
    mkdirRecursive(dir);
    filePath = encodeURIComponent(filePath);
    const result = join(dir, `${filePath}.json`);
    return result;
  },

  validate(operator: string, headers: string[], data: any[]) {
    if (!data || !data.length) {
      CultureUtil.warning('选择的文件为空');
      return false;
    }
    if (!ASCEND_OPERATOR_CFG[operator]) {
      CultureUtil.warning(`不支持的算子${operator}，当前仅支持${Object.keys((ASCEND_OPERATOR_CFG))}`);
      return false;
    }
    const fieldObj: any = ASCEND_OPERATOR_CFG[operator].fields;
    const errorMsg: string[] = [];
    const stdFields = new Set(Object.keys(fieldObj));
    const inputFields = new Set(headers);
    if (!CultureUtil.isSetEqual(stdFields, inputFields)) {
      CultureUtil.warning(`选择的文件表头和算子${operator}的所需字段不匹配，请确认`);
      return false;
    }
    for (let index = 0; index < data.length; index++) {
      const record = data[index];
      if (Object.keys(record).length < stdFields.size) {
        errorMsg.push(`第${index + 1}行有空值，请确认`);
        continue;
      }
      Object.keys(record).forEach((field: string) => {
        const inputType = typeof record[field];
        const stdType = fieldObj[field].type;
        if (inputType === stdType) {
          return;
        }
        if (field === 'tiling_key' && inputType === 'number') {
          return;
        }
        if (inputType !== 'string' || !['matrix', 'array'].includes(stdType)) {
          errorMsg.push(`${field}字段期望是${stdType}类型，第${index + 1}行填写了${inputType}类型`);
          return;
        }
        const inputData = record[field].trim();
        if (inputData[0] !== '[' || inputData[inputData.length  - 1] !== ']') {
          errorMsg.push(`${field}字段期望是${stdType}类型，第${index + 1}行的值不符合预期`);
          return;
        }
      });
    }
    for (const msg of errorMsg) {
      CultureUtil.warning(msg);
    }
    return !errorMsg.length;
  },

  async insertCode(previewUri: Uri) {
    const previewPath = previewUri.fsPath;
    const previewName = basename(dirname(previewPath));
    const ext = extname(previewPath);
    const oriPattern = new RegExp(`(.+)${ext}_(\\d+)$`);
    const result = previewName.match(oriPattern);
    if (!result) {
      CultureUtil.warning('未解析出源文件和默认行号');
      return;
    }
    const filePath = decodeURIComponent(result[1]) + ext;
    const defaultLine = Number(result[2]);
    const previewEditor = window.activeTextEditor;
    if (!previewEditor) {
      window.showErrorMessage('没有打开编辑器！');
      return;
    }

    const range = previewEditor.selection;
    const code = range.isEmpty ? readFileSync(previewPath).toString() : previewEditor.document.getText(range);
    let editor = window.visibleTextEditors.find((editor) => editor.document.uri.fsPath === filePath);
    let insertLine = 0;
    if(!editor) {
      const fileUri = Uri.file(filePath);
      const document = await workspace.openTextDocument(fileUri);
      editor = await window.showTextDocument(document);
      insertLine = defaultLine;
    } else {
      insertLine = editor.selection.start.line;
    }
    if (insertLine < 0 || insertLine >= editor.document.lineCount) {
      window.showErrorMessage('插入行号无效！');
      return;
    }
    await editor.edit((editBuilder) => {
      editBuilder.insert(new Position(insertLine, 0), code + '\n');
    })
    const caseNameRe = /\/\/ case_name:/g;
    const matches = code.match(caseNameRe);
    const acceptCount = matches ? matches.length : 0;
    CultureUtil.log(`已接受${acceptCount}个完整的ut用例`);
    this.sendTelemetry({cacheHit: false, accepted: true, acceptCount: acceptCount});
  },
  
  // 上报使用情况
  async sendTelemetry(properties: any) {
    void Telemetry.capture(
      'utGen',
      properties,
      false
    );
  },
};
