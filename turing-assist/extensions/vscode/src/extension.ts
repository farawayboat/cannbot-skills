/**
 * This is the entry point for the extension.
 */

import { setupCa } from "core/util/ca";
import { extractMinimalStackTraceInfo } from "core/util/extractMinimalStackTraceInfo";
import { Telemetry } from "core/util/posthog";
import * as vscode from "vscode";

import {
  claudeConfig,
  DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
  DEFAULT_CHAT_MODEL_CONFIGS,
  DEFAULT_CODE_REVIEW_MODEL_CONFIG,
  DEFAULT_DOC_GENERATE_MODEL_CONFIG
} from "core/config/default";
import {
  migratePresetApiKeys,
  SecretStorageProvider,
  shouldMigratePresetApiKeys
} from "core/config/migratePresetKeys";
import { getSecretKeyForModel, isPlaintextApiKey, isPresetModel } from "core/config/presetKeys";
import * as os from "os";
import * as path from 'path';
import { getServerConfigJson } from "../../../core/config/getServerConfigJson";
import { setNecessaryConfigJson } from "../../../core/util/paths";
import { AgentManager } from "./agents/AgentManager";
import { SharedStateManager } from "./claude/SharedStateManage";
import { getClaudePathManager } from "./claudePathManager";
import { ReviewCommentManager } from "./codeReview/reviewCommentManager";
import { ContextHandlers, WeCodeExs } from './docCheck/utils/wecodeEx';
import { SecretStorage } from "./stubs/SecretStorage";
import { SecretStorageManager } from "./stubs/SecretStorageManager";
import { ContextHandler, WeCodeEx } from "./utGen/utils/wecodeEx";
import { getExtensionVersion } from "./util/util";

async function processPresetModelDecryption(
  model: { title?: string; apiKey?: string },
  secretStorage: SecretStorage
): Promise<boolean> {
  if (!model.title || !model.apiKey) {
    return false;
  }

  if (model.apiKey === '<API Key>') {
    return false;
  }

  if (model.apiKey === 'None') {
    return false;
  }

  // 如果是明文 API Key（包括 sk-、智谱格式等），跳过解密
  if (isPlaintextApiKey(model.apiKey)) {
    console.log(`模型 ${model.title} 的API Key 为明文格式，跳过解密`);
    return false;
  }

  try {
    console.log(`尝试解密模型 ${model.title} 的API Key...`);
    const decrypted = await secretStorage.decryptWithFixedKeyFromBase64(model.apiKey);
    const secretKey = getSecretKeyForModel(model.title);
    await secretStorage.store(secretKey, decrypted);

    model.apiKey = '<API Key>';
    console.log(`已解密并存储模型API Key: ${model.title}`);
    return true;
  } catch (decryptError) {
    console.error(`解密模型 ${model.title} 的API Key失败:`, decryptError);
    return false;
  }
}

async function processPresetModelStorage(
  model: { title?: string; apiKey?: string },
  secretStorageProvider: SecretStorageProvider
): Promise<boolean> {
  if (!model.title || !model.apiKey) {
    return false;
  }

  // 使用 isPlaintextApiKey 判断是否为明文 API Key（支持多种格式）
  if (!isPlaintextApiKey(model.apiKey)) {
    return false;
  }

  if (!isPresetModel(model.title)) {
    return false;
  }

  const secretKey = getSecretKeyForModel(model.title);
  const secrets = await secretStorageProvider.readSecrets([secretKey]);
  if (!secrets[secretKey]) {
    await secretStorageProvider.writeSecrets({ [secretKey]: model.apiKey });
    console.log(`已存储预设模型API Key: ${model.title}`);
    return true;
  }

  return false;
}

async function ensurePresetApiKeysStored(
  secretStorageProvider: SecretStorageProvider
): Promise<void> {
  try {
    console.log("开始确保预设API Key已存储...");

    for (const model of DEFAULT_CHAT_MODEL_CONFIGS) {
      await processPresetModelStorage(model, secretStorageProvider);
    }

    const codeReviewModelAdapter = {
      title: 'codeReviewModel',
      apiKey: DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey
    };
    await processPresetModelStorage(codeReviewModelAdapter, secretStorageProvider);

    const docGenerateModelAdapter = {
      title: 'docGenerateModel',
      apiKey: DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey
    };
    await processPresetModelStorage(docGenerateModelAdapter, secretStorageProvider);

    console.log("预设API Key存储确保完成");
  } catch (error) {
    console.error("确保预设API Key存储失败:", error);
  }
}

async function decryptServerConfigApiKeys(
  secretStorage: SecretStorage
): Promise<void> {
  try {
    console.log("开始解密云端配置中的预设API Key...");

    for (const model of DEFAULT_CHAT_MODEL_CONFIGS) {
      await processPresetModelDecryption(model, secretStorage);
    }

    if (DEFAULT_AUTOCOMPLETE_MODEL_CONFIG && Array.isArray(DEFAULT_AUTOCOMPLETE_MODEL_CONFIG)) {
      for (const model of DEFAULT_AUTOCOMPLETE_MODEL_CONFIG) {
        await processPresetModelDecryption(model, secretStorage);
      }
    }

    const codeReviewModelAdapter = {
      title: 'codeReviewModel',
      apiKey: DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey
    };
    await processPresetModelDecryption(codeReviewModelAdapter, secretStorage);
    DEFAULT_CODE_REVIEW_MODEL_CONFIG.apiKey = codeReviewModelAdapter.apiKey;

    const docGenerateModelAdapter = {
      title: 'docGenerateModel',
      apiKey: DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey
    };
    await processPresetModelDecryption(docGenerateModelAdapter, secretStorage);
    DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey = docGenerateModelAdapter.apiKey;

    // 处理 claudeConfig 中的预设模型 API Key（opus、sonnet、haiku）
    if (claudeConfig?.models) {
      console.log("开始解密 claudeConfig 中的预设模型 API Key...");
      const claudeModels = ['opus', 'sonnet', 'haiku'] as const;
      for (const modelRole of claudeModels) {
        const modelConfig = claudeConfig.models[modelRole];
        if (modelConfig?.apiKey) {
          const adapter = {
            title: modelRole,
            apiKey: modelConfig.apiKey
          };
          await processPresetModelDecryption(adapter, secretStorage);
          claudeConfig.models![modelRole]!.apiKey = adapter.apiKey;
        }
      }
      console.log("claudeConfig 预设模型 API Key 解密完成");
    }

    console.log("云端配置预设API Key解密完成");
  } catch (error) {
    console.error("解密云端配置预设API Key失败:", error);
  }
}

async function dynamicImportAndActivate(context: vscode.ExtensionContext) {
  await setupCa();
  const { activateExtension } = await import("./activation/activate");
  const activationResult =  await activateExtension(context);

  try {
    const claudeExtensionPath = path.join(context.extensionPath, 'out', 'claude-extension.js');
    const fs = require("fs");
    if (fs.existsSync(claudeExtensionPath)) {
      // 获取 SecretStorage 实例并设置 getter 供 claude-code-gui 使用
      const secretStorage = SecretStorageManager.getSecretStorage();
      // 获取 Claude Path Manager 实例
      const claudePathManager = getClaudePathManager(context);
      const claudeModule = require(claudeExtensionPath);

      // 设置 SecretStorage getter，让 claude-code-gui 能够读取解密的 API Key
      if (claudeModule.setSecretStorageGetter && secretStorage) {
        claudeModule.setSecretStorageGetter(async (key: string) => {
          return await secretStorage.get(key);
        });
        console.log("SecretStorage getter set for Claude Code GUI");
      }

      // 设置 Claude Path getter，让 claude-code-gui 能够从内存读取 Claude 路径
      if (claudeModule.setClaudePathGetter) {
        claudeModule.setClaudePathGetter(async () => {
          return await claudePathManager.getOrScanPath();
        });
        console.log("ClaudePath getter set for Claude Code GUI");
      }

      if (claudeModule.activate) {
        await claudeModule.activate(context);
        console.log("Claude Code GUI extension activated successfully");
        
        // Claude Code GUI的侧边栏视图将在其自己的扩展中注册
        console.log("Claude Code GUI extension activated successfully");
      }
    }
  } catch (error) {
    console.error("Failed to activate Claude Code GUI extension:", error);
  }
  return activationResult;
}

export let reviewManager: ReviewCommentManager | null = null;

/**
 * 带超时的 Promise 包装器
 */
function withTimeout<T>(promise: Promise<T>, timeoutMs: number, fallback?: T): Promise<T | undefined> {
  return Promise.race([
    promise,
    new Promise<undefined>((resolve) =>
      setTimeout(() => {
        console.warn(`[activate] 操作超时 (${timeoutMs}ms)，继续启动...`);
        resolve(fallback);
      }, timeoutMs)
    ),
  ]);
}

export async function activate(context: vscode.ExtensionContext) {
  const extVersion = getExtensionVersion();

  // 异步加载服务器配置，不阻塞激活（添加超时保护）
  try {
    await withTimeout(getServerConfigJson(extVersion), 10000);
  } catch (error) {
    console.error("[activate] 加载服务器配置失败:", error);
    // 继续激活，不阻塞
  }

  try {
    console.log("开始检查预设API Key迁移...")
    const secretStorage = new SecretStorage(context);
    SecretStorageManager.initialize(secretStorage);
    await decryptServerConfigApiKeys(secretStorage);

    const secretStorageProvider: SecretStorageProvider = {
      writeSecrets: async (secrets: Record<string, string>) => {
        for (const [key, value] of Object.entries(secrets)) {
          await secretStorage.store(key, value);
        }
      },
      readSecrets: async (keys: string[]) => {
        const result: Record<string, string> = {};
        for (const key of keys) {
          const value = await secretStorage.get(key);
          if (value !== undefined) {
            result[key] = value;
          }
        }
        return result;
      },
    };

    const configDir = path.join(os.homedir(), '.cann-assist');
    const configPath = path.join(configDir, 'config.json');

    const needsMigration = await shouldMigratePresetApiKeys(configPath, secretStorageProvider);
    if (needsMigration) {
      await migratePresetApiKeys(configPath, secretStorageProvider);
    }

    await ensurePresetApiKeysStored(secretStorageProvider);
    setNecessaryConfigJson();
  } catch (error) {
    console.error("预设API Key迁移失败:", error);
  }

  // 初始化 Claude Path Manager 并自动扫描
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
  const agentManager = AgentManager.getInstance();
  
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