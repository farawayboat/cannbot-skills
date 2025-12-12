import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";
import { WeCodeExs } from "../../docCheck/utils/wecodeEx";
import { DocCheck, MsgHandler } from "../../docCheck/view";

import { CultureUtil } from "../utils/cultureUtil";
import { callAliYunReview } from "./callLLMToCheck";
const EXCLUDE = new Set(['node_modules', '.git', 'dist', 'build', 'out', 'target']);
const MAX_DEPTH = 20;

async function traverseToReview(root: string) {
  let processed = 0;
  let success = 0;
  let failed = 0;


  await traverseMain(root, 0);

  success = processed - failed;

  async function traverseMain(curPath: string, curDepth: number): Promise<void> {
    if (curDepth > MAX_DEPTH) return;

    const entries = await fs.promises.readdir(curPath, { withFileTypes: true });

    const files = entries
      .filter(entry => entry.isFile())
      .map(entry => path.join(curPath, entry.name));

    const dirs = entries
      .filter(entry => entry.isDirectory())
      .filter(entry => !EXCLUDE.has(entry.name) && !EXCLUDE.has(path.basename(curPath)))
      .map(entry => path.join(curPath, entry.name));

    await Promise.all([
      ...files.map(async filePath => {
        try {
          const fileStream = fs.createReadStream(filePath);
          try {
            const result = await callAliYunReview(fileStream, []) as any;
            if (result.code === 200) {
              CultureUtil.log(`${filePath}文档检查任务已创建...`)
            }
          } catch (error: any) {
            vscode.window.showErrorMessage(`质检服务调用失败: ${error.message}`);
          }
        } catch {
          failed++;
        } finally {
          processed++;
        }
      }),
      ...dirs.map(d => traverseMain(d, curDepth + 1))
    ]);
    if (WeCodeExs.views.length !== 0) {
      const panel = WeCodeExs.views[0]
      MsgHandler.getCheckResults(panel);
       // 传递状态
      MsgHandler.updateStaus(panel,'checkResult')
    } else {
      new DocCheck(2,'checkResult').createPanel()
    }
  }
}

export const handleFolderSelection = (uri: vscode.Uri) => traverseToReview(uri.fsPath);