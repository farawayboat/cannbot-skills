/**
 * This is the entry point for the extension.
 */

import { setupCa } from "core/util/ca";
import { extractMinimalStackTraceInfo } from "core/util/extractMinimalStackTraceInfo";
import { Telemetry } from "core/util/posthog";
import * as vscode from "vscode";

import * as path from 'path';
import { getServerConfigJson } from "../../../core/config/getServerConfigJson";
import { setNecessaryConfigJson } from "../../../core/util/paths";
import { GUISwitcher } from "./claude/GUISwitcher";
import { SharedStateManager } from "./claude/SharedStateManage";
import { ReviewCommentManager } from "./codeReview/reviewCommentManager";
import { ContextHandlers, WeCodeExs } from './docCheck/utils/wecodeEx';
import { ContextHandler, WeCodeEx } from "./utGen/utils/wecodeEx";
import { getExtensionVersion } from "./util/util";

async function dynamicImportAndActivate(context: vscode.ExtensionContext) {
  await setupCa();
  const { activateExtension } = await import("./activation/activate");
  const activationResult =  await activateExtension(context);

  try {
    const claudeExtensionPath = path.join(context.extensionPath, 'out', 'claude-extension.js');
    const fs = require("fs");
    if (fs.existsSync(claudeExtensionPath)) {
      const claudeModule = require(claudeExtensionPath);
      if (claudeModule.activate) {
        await claudeModule.activate(context);
        console.log("Claude Code GUI extension activated successfully");
      }
    }
  } catch (error) {
    console.error("Failed to activate Claude Code GUI extension:", error);
  }
  return activationResult;
}

export let reviewManager: ReviewCommentManager | null = null;

export async function activate(context: vscode.ExtensionContext) {
  await getServerConfigJson();
  setNecessaryConfigJson();
  WeCodeEx.InitWeCode(context);
  WeCodeExs.InitWeCode(context);
  reviewManager = ReviewCommentManager.getInstance();
  reviewManager.registerEditorActivationHandler();
  vscode.window.onDidChangeActiveTextEditor((editor: vscode.TextEditor | undefined) => {
    if (!editor) {
      return;
    }
    const fsPath = editor.document.uri.fsPath;
    const ext = path.extname(fsPath);
    const inAscendOptPreviewDir = fsPath.includes(path.join('ascend', 'preview'));
    const isAscendOptPreview = inAscendOptPreviewDir && ['.cc', '.cpp', '.c', '.cxx'].includes(ext);
    ContextHandler.setContext('OptixChat.isAscendOperatorPreview', isAscendOptPreview);
    ContextHandlers.setContext('OptixChat.docCheck', isAscendOptPreview);
  });
     // 辅助函数
  const sendThemeToPanel = (panel: any, color: vscode.ColorThemeKind) => {
    if (!panel?.webview) return; 
    try {
      panel.webview.postMessage({
        command: 'returnThemeChangeColor',
        data: color});
    } catch (error) {
      console.error('Theme change error:', error);
    }
  };

    // 主逻辑
  vscode.window.onDidChangeActiveColorTheme(() => {
    const color = vscode.window.activeColorTheme.kind;
          
    // 合并数组并发送
    [...WeCodeEx.views, ...WeCodeExs.views]
      .forEach(panel => sendThemeToPanel(panel, color));
  });
  
  SharedStateManager.init(context);
  GUISwitcher.init(context);
  return dynamicImportAndActivate(context).catch((e) => {
    console.log("Error activating extension: ", e);
    Telemetry.capture(
      "vscode_extension_activation_error",
      {
        stack: extractMinimalStackTraceInfo(e.stack),
        message: e.message,
      },
      false,
      true,
    );
    vscode.window
      .showWarningMessage(
        "Error activating the CANN-ASSIST extension.",
        "View Logs",
        "Retry",
      )
      .then((selection) => {
        if (selection === "View Logs") {
          vscode.commands.executeCommand("cann-assist.viewLogs");
        } else if (selection === "Retry") {
          // Reload VS Code window
          vscode.commands.executeCommand("workbench.action.reloadWindow");
        }
      });
  });
}

export function deactivate() {
  Telemetry.capture(
    "deactivate",
    {
      extensionVersion: getExtensionVersion(),
    },
    true,
  );

  Telemetry.shutdownPosthogClient();

  if (reviewManager) {
    reviewManager.clearAllReviews();
  }
}
