/**
 * This is entry point for extension.
 */

import { setupCa } from "core/util/ca";
import { extractMinimalStackTraceInfo } from "core/util/extractMinimalStackTraceInfo";
import { Telemetry } from "core/util/posthog";
import * as vscode from "vscode";
import * as path from 'path';

import { SentryLogger } from "core/util/sentry/SentryLogger";
import { AgentManager } from "./agents/AgentManager";
import { SharedStateManager } from "./claude/SharedStateManage";
import { getClaudePathManager } from "./claude/claudePathManager";
import { ReviewCommentManager } from "./codeReview/reviewCommentManager";
import { ContextHandlers, WeCodeExs } from './docCheck/utils/wecodeEx';
import { SecretStorageManager } from "./stubs/SecretStorage";
import { ContextHandler, WeCodeEx } from "./utGen/utils/wecodeEx";
import { getExtensionVersion } from "./util/util";

async function dynamicImportAndActivate(context: vscode.ExtensionContext) {
  await setupCa();
  const { activateExtension } = await import("./activation/activate");
  const activationResult = await activateExtension(context);

  try {
    const claudeExtensionPath = path.join(context.extensionPath, 'out', 'claude-extension.js');
    const fs = require("fs");
    if (fs.existsSync(claudeExtensionPath)) {
      const secretStorage = SecretStorageManager.getSecretStorage();
      const claudePathManager = getClaudePathManager(context);
      const claudeModule = require(claudeExtensionPath);

      if (claudeModule.setSecretStorageGetter && secretStorage) {
        claudeModule.setSecretStorageGetter(async (key: string) => {
          return await secretStorage.get(key);
        });
        console.log("SecretStorage getter set for Claude Code GUI");
      }

      if (claudeModule.setClaudePathGetter) {
        claudeModule.setClaudePathGetter(async () => {
          return await claudePathManager.getOrScanPath();
        });
        console.log("ClaudePath getter set for Claude Code GUI");
      }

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
  try {
    const claudePathManager = getClaudePathManager(context);
    console.log("初始化 Claude Path Manager...");
    const scannedPath = await claudePathManager.getOrScanPath();
    console.log(`Claude 路径: ${scannedPath}`);
  } catch (error) {
    console.error("初始化 Claude Path Manager 失败:", error);
  }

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

  vscode.window.onDidChangeActiveColorTheme(() => {
    const color = vscode.window.activeColorTheme.kind;
    [...WeCodeEx.views, ...WeCodeExs.views]
      .forEach(panel => sendThemeToPanel(panel, color));
  });

  SharedStateManager.init(context);
  const agentManager = AgentManager.getInstance();

  context.subscriptions.push(
    vscode.commands.registerCommand("cann-assist.switchGUI", async () => {
      await agentManager.showQuickPick();
    })
  );

  const agentStatusBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 99);
  agentStatusBar.text = "$(sync) AI Assistant";
  agentStatusBar.tooltip = "点击切换AI助手";
  agentStatusBar.command = "cann-assist.switchGUI";
  agentStatusBar.show();
  context.subscriptions.push(agentStatusBar);

  agentManager.onDidChangeAgent((agentId) => {
    const agent = agentManager.getAgentById(agentId);
    if (agent) {
      agentStatusBar.text = `$(sync) ${agent.name}`;
      agentStatusBar.tooltip = `当前AI助手: ${agent.name} (点击切换)`;
    }
  });

  const currentAgent = agentManager.getActiveAgent();
  agentStatusBar.text = `$(sync) ${currentAgent.name}`;
  agentStatusBar.tooltip = `当前AI助手: ${currentAgent.name} (点击切换)`;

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
  SentryLogger.shutdownSentryClient();

  if (reviewManager) {
    reviewManager.clearAllReviews();
  }
}