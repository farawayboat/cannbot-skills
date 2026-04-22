/**
 * This is entry point for extension.
 */

import { setupCa } from "core/util/ca";
import { extractMinimalStackTraceInfo } from "core/util/extractMinimalStackTraceInfo";
import { Telemetry } from "core/util/posthog";
import * as path from 'path';
import * as vscode from "vscode";

import { SentryLogger } from "core/util/sentry/SentryLogger";
import { AgentManager } from "./agents/AgentManager";
import { SharedStateManager } from "./claude/SharedStateManage";
import { getClaudePathManager } from "./claude/claudePathManager";
import { ReviewCommentManager } from "./codeReview/reviewCommentManager";
import { ContextHandlers, WeCodeExs } from './docCheck/utils/wecodeEx';
import { SecretStorageManager } from "./stubs/SecretStorage";
import { ContextHandler, WeCodeEx } from "./utGen/utils/wecodeEx";
import { getSkillsManager } from "./util/skillsManager";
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

  const skillsManager = getSkillsManager(context);
  console.log("初始化 Skills Manager...");
  skillsManager.downloadAndExtractSkills().catch((error) => {
    console.error("下载 Skills 失败:", error);
  });

  skillsManager.downloadMetadata().catch((error) => {
    console.error("下载元数据失败:", error);
  });

  // 后台 clone/pull skills 仓到 .cannbot-skills/，供 MarketplaceService 读取 live 数据
  const triggerSkillsSync = () => {
    const workDir = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
    if (!workDir) return;
    skillsManager.cloneSkillsRepo(workDir).catch((err) => {
      console.warn("[Skills] 后台同步 skills 仓失败（离线或无 git）:", err?.message ?? err);
    });
  };
  triggerSkillsSync();
  context.subscriptions.push(
    vscode.workspace.onDidChangeWorkspaceFolders(triggerSkillsSync),
  );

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
        "Error activating the CANNBot extension.",
        "View Logs",
        "Retry",
      )
      .then((selection) => {
        if (selection === "View Logs") {
          vscode.commands.executeCommand("cannbot.viewLogs");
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