/**
 * This is entry point for extension.
 */

import { setupCa } from "core/util/ca";
import { extractMinimalStackTraceInfo } from "core/util/extractMinimalStackTraceInfo";
import { Telemetry } from "core/util/posthog";
import * as vscode from "vscode";

import { SentryLogger } from "core/util/sentry/SentryLogger";
import { getExtensionVersion } from "./util/util";
import { SharedStateManager } from "./claude/SharedStateManage";
import { AgentManager } from "./agents/AgentManager";
import { ReviewCommentManager } from "./codeReview/reviewCommentManager";
export { default as buildTimestamp } from "./.buildTimestamp";

async function dynamicImportAndActivate(context: vscode.ExtensionContext) {
  await setupCa();
  
  // 初始化SharedStateManager
  SharedStateManager.init(context);
  
  // 初始化AgentManager
  const agentManager = AgentManager.getInstance();
  
  // 初始化ReviewCommentManager
  const reviewManager = ReviewCommentManager.getInstance();
  reviewManager.registerEditorActivationHandler();
  
  // 注册代理切换命令
  context.subscriptions.push(
    vscode.commands.registerCommand("cann-assist.switchGUI", async () => {
      await agentManager.showQuickPick();
    })
  );

  // 注册代理状态栏项目
  const agentStatusBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 99);
  agentStatusBar.text = "$(sync) AI Assistant";
  agentStatusBar.tooltip = "点击切换AI助手";
  agentStatusBar.command = "cann-assist.switchGUI";
  agentStatusBar.show();
  context.subscriptions.push(agentStatusBar);

  // 监听代理切换事件，更新状态栏
  agentManager.onDidChangeAgent((agentId) => {
    const agent = agentManager.getAgentById(agentId);
    if (agent) {
      agentStatusBar.text = `$(sync) ${agent.name}`;
      agentStatusBar.tooltip = `当前AI助手: ${agent.name} (点击切换)`;
    }
  });

  // 初始化时设置当前代理状态
  const currentAgent = agentManager.getActiveAgent();
  agentStatusBar.text = `$(sync) ${currentAgent.name}`;
  agentStatusBar.tooltip = `当前AI助手: ${currentAgent.name} (点击切换)`;
  
  const { activateExtension } = await import("./activation/activate");
  return await activateExtension(context);
}

export function activate(context: vscode.ExtensionContext) {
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
        "Error activating the Continue extension.",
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
  void Telemetry.capture(
    "deactivate",
    {
      extensionVersion: getExtensionVersion(),
    },
    true,
  );

  Telemetry.shutdownPosthogClient();
  SentryLogger.shutdownSentryClient();
}