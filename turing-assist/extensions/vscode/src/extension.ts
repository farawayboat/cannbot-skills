/**
 * This is the entry point for the extension.
 */

import { setupCa } from "core/util/ca";
import { extractMinimalStackTraceInfo } from "core/util/extractMinimalStackTraceInfo";
import { Telemetry } from "core/util/posthog";
import * as vscode from "vscode";

import { ConfigHandler } from "core/config/ConfigHandler";
import * as path from 'path';
import { getServerConfigJson } from "../../../core/config/getServerConfigJson";
import { setNecessaryConfigJson } from "../../../core/util/paths";
import { ClaudeWrapperProvider } from "./claude/ClaudeWrapperProvider";
import { ReviewCommentManager } from "./codeReview/reviewCommentManager";
import { ContextHandlers, WeCodeExs } from './docCheck/utils/wecodeEx';
import { ContextHandler, WeCodeEx } from "./utGen/utils/wecodeEx";
import { getExtensionVersion } from "./util/util";
import { SharedStateManager } from "./claude/SharedStateManage";
import { GUISwitcher } from "./claude/GUISwitcher";


/**
 * 初始化Continue的ConfigHandler（对齐你的业务生态）
 */
async function createConfigHandler(): Promise<ConfigHandler> {
  return {
    // 核心方法
    reloadConfig: async () => Promise.resolve(),
    getConfig: () => ({
      apiKey: "", // 替换为你的Claude API Key
      model: "claude-3-sonnet-20240229", // 原生支持的模型
      baseUrl: "https://api.anthropic.com/v1", // 原生API地址
      timeout: 30000,
      temperature: 0.7,
      maxTokens: 4000
    }),
    setConfig: async (config: any) => Promise.resolve(),

    // Continue必需的基础属性（按需补充）
    globalContext: {},
    additionalContextProviders: [],
    profiles: [],
    selectedProfileId: "",
    setSelectedProfileId: () => Promise.resolve(),
    addProfile: () => Promise.resolve(),
    deleteProfile: () => Promise.resolve(),
    updateProfile: () => Promise.resolve(),
    apiKey: "",
    model: "",
    apiVersion: "",
    organization: "",
    proxy: "",
    headers: {},
    streaming: true,
    systemPrompt: "",
    contextWindowSize: 8192,
    stopSequences: [],
    topP: 1,
    frequencyPenalty: 0,
    presencePenalty: 0,
    logitBias: {},
    user: "",
    seed: null,
    tools: [],
    toolChoice: "auto",
    parallelToolCalls: true,
    vision: false,
    audio: false,
    codeInterpreter: false,
    fileSearch: false,
    webSearch: false,
    customFunctions: [],
    customTools: [],
    embeddingsModel: "",
    embeddingsBaseUrl: "",
    embeddingsApiKey: "",
    embeddingsApiVersion: "",
    embeddingsOrganization: "",
    embeddingsProxy: "",
    embeddingsTimeout: 30000,
    embeddingsHeaders: {},
    embeddingsBatchSize: 1000,
    embeddingsMaxRetries: 3,
    embeddingsRetryDelay: 1000
  };
}

async function dynamicImportAndActivate(context: vscode.ExtensionContext) {
  await setupCa();
  const { activateExtension } = await import("./activation/activate");
  const activationResult =  await activateExtension(context);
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
