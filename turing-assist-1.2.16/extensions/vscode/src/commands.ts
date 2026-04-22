/* eslint-disable @typescript-eslint/naming-convention */
import * as fs from "node:fs";

import { ContextMenuConfig, ILLM, ModelInstaller } from "core";
import { CompletionProvider } from "core/autocomplete/CompletionProvider";
import { ConfigHandler } from "core/config/ConfigHandler";
import { EXTENSION_NAME } from "core/control-plane/env";
import { Core } from "core/core";
import { walkDirAsync } from "core/indexing/walkDir";
import { isModelInstaller } from "core/llm";
import { NextEditLoggingService } from "core/nextEdit/NextEditLoggingService";
import { startLocalLemonade } from "core/util/lemonadeHelper";
import { startLocalOllama } from "core/util/ollamaHelper";
import {
  getConfigJsonPath,
  getConfigYamlPath,
  setConfigFilePermissions,
} from "core/util/paths";
import { Telemetry } from "core/util/posthog";
import * as vscode from "vscode";
import * as YAML from "yaml";

import { convertJsonToYamlConfig } from "../../../packages/config-yaml/dist";

import {
  getAutocompleteStatusBarDescription,
  getAutocompleteStatusBarTitle,
  getNextEditMenuItems,
  getStatusBarStatus,
  getStatusBarStatusFromQuickPickItemLabel,
  handleNextEditToggle,
  isNextEditToggleLabel,
  quickPickStatusText,
  setupStatusBar,
  StatusBarStatus,
} from "./autocomplete/statusBar";
import { ContinueConsoleWebviewViewProvider } from "./ContinueConsoleWebviewViewProvider";
import { ContinueGUIWebviewViewProvider } from "./ContinueGUIWebviewViewProvider";
import { processDiff } from "./diff/processDiff";
import { VerticalDiffManager } from "./diff/vertical/manager";
import EditDecorationManager from "./quickEdit/EditDecorationManager";
import { QuickEdit, QuickEditShowParams } from "./quickEdit/QuickEditQuickPick";
import {
  addCodeToContextFromRange,
  addEntireFileToContext,
  addHighlightedCodeToContext,
} from "./util/addCode";
import { Battery } from "./util/battery";
import { getSkillsManager } from "./util/skillsManager";
import { getMetaKeyLabel } from "./util/util";
import { openEditorAndRevealRange } from "./util/vscode";
import { VsCodeIde } from "./VsCodeIde";

import { DEFAULT_DOC_GENERATE_MODEL_CONFIG } from "core/config/default";
import { AgentManager } from "./agents/AgentManager";
import { ReviewCommentManager } from "./codeReview/reviewCommentManager";
import { HandleModeSet } from "./codeReview/setHandleMode";
import { WeCodeExs } from "./docCheck/utils/wecodeEx";
import { DocCheck, MsgHandler } from "./docCheck/view";
import { SecretStorageManager } from "./stubs/SecretStorage";
import { ascendOperator } from "./utGen/utGen/handler";
import { AscendOperatorView } from "./utGen/utGen/view";
import { CultureUtil } from "./utGen/utils/cultureUtil";
import { WeCodeEx } from "./utGen/utils/wecodeEx";
import { filterSelectFolder } from "./utGen/utWorkflow/reviews/selectFolder";
import { MsgHandlers, UtWorkflowView } from "./utGen/utWorkflow/view";
import {
  FileReviewService,
  getFileContext,
  PanelManager,
  requireLogin,
} from "./util/commandUtil";

let reviewManager: ReviewCommentManager | null = null;

let fullScreenPanel: vscode.WebviewPanel | undefined;

function getFullScreenTab() {
  const tabs = vscode.window.tabGroups.all.flatMap((tabGroup) => tabGroup.tabs);
  return tabs.find((tab) =>
    (tab.input as any)?.viewType?.endsWith("cannbot.GUIView"),
  );
}

type TelemetryCaptureParams = Parameters<typeof Telemetry.capture>;

/**
 * Helper method to add the `isCommandEvent` to all telemetry captures
 */
function captureCommandTelemetry(
  commandName: TelemetryCaptureParams[0],
  properties: TelemetryCaptureParams[1] = {},
) {
  Telemetry.capture(commandName, { isCommandEvent: true, ...properties });
}

function focusGUI() {
  const fullScreenTab = getFullScreenTab();
  if (fullScreenTab) {
    // focus fullscreen
    fullScreenPanel?.reveal();
  } else {
    // focus sidebar
    vscode.commands.executeCommand("cannbot.GUIView.focus");
    // vscode.commands.executeCommand("workbench.action.focusAuxiliaryBar");
  }
}

function hideGUI() {
  const fullScreenTab = getFullScreenTab();
  if (fullScreenTab) {
    // focus fullscreen
    fullScreenPanel?.dispose();
  } else {
    // focus sidebar
    vscode.commands.executeCommand("workbench.action.closeAuxiliaryBar");
    // vscode.commands.executeCommand("workbench.action.toggleAuxiliaryBar");
  }
}

function waitForSidebarReady(
  sidebar: ContinueGUIWebviewViewProvider,
  timeout: number,
  interval: number,
): Promise<boolean> {
  return new Promise((resolve) => {
    const startTime = Date.now();

    const checkReadyState = () => {
      if (sidebar.isReady) {
        resolve(true);
      } else if (Date.now() - startTime >= timeout) {
        resolve(false); // Timed out
      } else {
        setTimeout(checkReadyState, interval);
      }
    };

    checkReadyState();
  });
}

// Copy everything over from extension.ts
const getCommandsMap: (
  ide: VsCodeIde,
  extensionContext: vscode.ExtensionContext,
  sidebar: ContinueGUIWebviewViewProvider,
  consoleView: ContinueConsoleWebviewViewProvider,
  configHandler: ConfigHandler,
  verticalDiffManager: VerticalDiffManager,
  battery: Battery,
  quickEdit: QuickEdit,
  core: Core,
  editDecorationManager: EditDecorationManager,
) => { [command: string]: (...args: any) => any } = (
  ide,
  extensionContext,
  sidebar,
  consoleView,
  configHandler,
  verticalDiffManager,
  battery,
  quickEdit,
  core,
  editDecorationManager,
) => {
  /**
   * Streams an inline edit to the vertical diff manager.
   *
   * This function retrieves the configuration, determines the appropriate model title,
   * increments the FTC count, and then streams an edit to the
   * vertical diff manager.
   *
   * @param  promptName - The key for the prompt in the context menu configuration.
   * @param  fallbackPrompt - The prompt to use if the configured prompt is not available.
   * @param  [range] - Optional. The range to edit if provided.
   * @returns
   */
  async function streamInlineEdit(
    promptName: keyof ContextMenuConfig,
    fallbackPrompt: string,
    range?: vscode.Range,
  ) {
    const { config } = await configHandler.loadConfig();
    if (!config) {
      throw new Error("Config not loaded");
    }

    const llm =
      config.selectedModelByRole.edit ?? config.selectedModelByRole.chat;

    if (!llm) {
      throw new Error("No edit or chat model selected");
    }

    void sidebar.webviewProtocol.request("incrementFtc", undefined);

    await verticalDiffManager.streamEdit({
      input:
        config.experimental?.contextMenuPrompts?.[promptName] ?? fallbackPrompt,
      llm,
      range,
      rulesToInclude: config.rules,
      isApply: false,
    });
  }

  return {
    "cannbot.acceptDiff": async (newFileUri?: string, streamId?: string) => {
      captureCommandTelemetry("acceptDiff");
      void processDiff(
        "accept",
        sidebar,
        ide,
        core,
        verticalDiffManager,
        newFileUri,
        streamId,
      );
    },

    "cannbot.rejectDiff": async (newFileUri?: string, streamId?: string) => {
      captureCommandTelemetry("rejectDiff");
      void processDiff(
        "reject",
        sidebar,
        ide,
        core,
        verticalDiffManager,
        newFileUri,
        streamId,
      );
    },
    "cannbot.acceptVerticalDiffBlock": (fileUri?: string, index?: number) => {
      captureCommandTelemetry("acceptVerticalDiffBlock");
      verticalDiffManager.acceptRejectVerticalDiffBlock(true, fileUri, index);
    },
    "cannbot.rejectVerticalDiffBlock": (fileUri?: string, index?: number) => {
      captureCommandTelemetry("rejectVerticalDiffBlock");
      verticalDiffManager.acceptRejectVerticalDiffBlock(false, fileUri, index);
    },
    "cannbot.quickFix": async (
      range: vscode.Range,
      diagnosticMessage: string,
    ) => {
      captureCommandTelemetry("quickFix");

      const prompt = `Please explain the cause of this error and how to solve it: ${diagnosticMessage}`;

      addCodeToContextFromRange(range, sidebar.webviewProtocol, prompt);

      vscode.commands.executeCommand("cannbot.GUIView.focus");
    },
    // Passthrough for telemetry purposes
    "cannbot.defaultQuickAction": async (args: QuickEditShowParams) => {
      captureCommandTelemetry("defaultQuickAction");
      vscode.commands.executeCommand("cannbot.focusEdit", args);
    },
    "cannbot.customQuickActionSendToChat": async (
      prompt: string,
      range: vscode.Range,
    ) => {
      captureCommandTelemetry("customQuickActionSendToChat");

      addCodeToContextFromRange(range, sidebar.webviewProtocol, prompt);

      vscode.commands.executeCommand("cannbot.GUIView.focus");
    },
    "cannbot.customQuickActionStreamInlineEdit": async (
      prompt: string,
      range: vscode.Range,
    ) => {
      captureCommandTelemetry("customQuickActionStreamInlineEdit");

      streamInlineEdit("docstring", prompt, range);
    },
    "cannbot.codebaseForceReIndex": async () => {
      core.invoke("index/forceReIndex", undefined);
    },
    "cannbot.rebuildCodebaseIndex": async () => {
      core.invoke("index/forceReIndex", { shouldClearIndexes: true });
    },
    "cannbot.docsIndex": async () => {
      core.invoke("context/indexDocs", { reIndex: false });
    },
    "cannbot.docsReIndex": async () => {
      core.invoke("context/indexDocs", { reIndex: true });
    },
    "cannbot.focusCANNASSISTInput": async () => {
      const isContinueInputFocused = await sidebar.webviewProtocol.request(
        "isContinueInputFocused",
        undefined,
        false,
      );

      // This is a temporary fix—sidebar.webviewProtocol.request is blocking
      // when the GUI hasn't yet been setup and we should instead be
      // immediately throwing an error, or returning a Result object
      focusGUI();
      if (!sidebar.isReady) {
        const isReady = await waitForSidebarReady(sidebar, 5000, 100);
        if (!isReady) {
          return;
        }
      }

      const historyLength = await sidebar.webviewProtocol.request(
        "getWebviewHistoryLength",
        undefined,
        false,
      );

      if (isContinueInputFocused) {
        if (historyLength === 0) {
          hideGUI();
        } else {
          void sidebar.webviewProtocol?.request(
            "focusContinueInputWithNewSession",
            undefined,
            false,
          );
        }
      } else {
        focusGUI();
        sidebar.webviewProtocol?.request(
          "focusContinueInputWithNewSession",
          undefined,
          false,
        );
        void addHighlightedCodeToContext(sidebar.webviewProtocol);
      }
    },
    "cannbot.focusCANNASSISTInputWithoutClear": async () => {
      const isContinueInputFocused = await sidebar.webviewProtocol.request(
        "isContinueInputFocused",
        undefined,
        false,
      );

      // This is a temporary fix—sidebar.webviewProtocol.request is blocking
      // when the GUI hasn't yet been setup and we should instead be
      // immediately throwing an error, or returning a Result object
      focusGUI();
      if (!sidebar.isReady) {
        const isReady = await waitForSidebarReady(sidebar, 5000, 100);
        if (!isReady) {
          return;
        }
      }

      if (isContinueInputFocused) {
        hideGUI();
      } else {
        focusGUI();

        sidebar.webviewProtocol?.request(
          "focusContinueInputWithoutClear",
          undefined,
        );

        void addHighlightedCodeToContext(sidebar.webviewProtocol);
      }
    },
    // QuickEditShowParams are passed from CodeLens, temp fix
    // until we update to new params specific to Edit
    "cannbot.focusEdit": async (args?: QuickEditShowParams) => {
      captureCommandTelemetry("focusEdit");
      focusGUI();
      sidebar.webviewProtocol?.request("focusEdit", undefined);
    },
    "cannbot.exitEditMode": async () => {
      captureCommandTelemetry("exitEditMode");
      editDecorationManager.clear();
      void sidebar.webviewProtocol?.request("exitEditMode", undefined);
    },
    "cannbot.generateRule": async () => {
      captureCommandTelemetry("generateRule");
      focusGUI();
      void sidebar.webviewProtocol?.request("generateRule", undefined);
    },
    "cannbot.writeCommentsForCode": async () => {
      captureCommandTelemetry("writeCommentsForCode");

      streamInlineEdit(
        "comment",
        "Write comments for this code. Do not change anything about the code itself.",
      );
    },
    "cannbot.writeDocstringForCode": async () => {
      captureCommandTelemetry("writeDocstringForCode");

      void streamInlineEdit(
        "docstring",
        "Write a docstring for this code. Do not change anything about the code itself.",
      );
    },
    "cannbot.fixCode": async () => {
      captureCommandTelemetry("fixCode");

      streamInlineEdit(
        "fix",
        "Fix this code. If it is already 100% correct, simply rewrite the code.",
      );
    },
    "cannbot.optimizeCode": async () => {
      captureCommandTelemetry("optimizeCode");
      streamInlineEdit("optimize", "Optimize this code");
    },
    "cannbot.fixGrammar": async () => {
      captureCommandTelemetry("fixGrammar");
      streamInlineEdit(
        "fixGrammar",
        "If there are any grammar or spelling mistakes in this writing, fix them. Do not make other large changes to the writing.",
      );
    },
    "cannbot.clearConsole": async () => {
      consoleView.clearLog();
    },
    "cannbot.viewLogs": async () => {
      captureCommandTelemetry("viewLogs");
      vscode.commands.executeCommand("workbench.action.toggleDevTools");
    },
    "cannbot.debugTerminal": async () => {
      captureCommandTelemetry("debugTerminal");

      const terminalContents = await ide.getTerminalContents();

      vscode.commands.executeCommand("cannbot.GUIView.focus");

      sidebar.webviewProtocol?.request("userInput", {
        input: `I got the following error, can you please help explain how to fix it?\n\n${terminalContents.trim()}`,
      });
    },
    "cannbot.hideInlineTip": () => {
      vscode.workspace
        .getConfiguration(EXTENSION_NAME)
        .update("showInlineTip", false, vscode.ConfigurationTarget.Global);
    },

    // Commands without keyboard shortcuts
    "cannbot.addModel": () => {
      captureCommandTelemetry("addModel");

      vscode.commands.executeCommand("cannbot.GUIView.focus");
      sidebar.webviewProtocol?.request("addModel", undefined);
    },
    "cannbot.newSession": () => {
      sidebar.webviewProtocol?.request("newSession", undefined);
    },

    "cannbot.shareSession": async (sessionId: string | undefined) => {
      if (!sessionId) {
        sessionId = await sidebar.webviewProtocol?.request(
          "getCurrentSessionId",
          undefined,
        );
      }
      if (!sessionId) {
        void vscode.window.showErrorMessage(
          "No session ID found. Please start a new session first.",
        );
        return;
      }
      //let user select the destination folder
      const destinationFolder = await vscode.window.showOpenDialog({
        canSelectFolders: true,
        canSelectFiles: false,
        canSelectMany: false,
        openLabel: "Select Destination Folder",
      });
      if (!destinationFolder || destinationFolder.length === 0) {
        return;
      }

      try {
        // despite core.invoke not being async, we still need to await it, because the 'history/share' command is async
        // if not awaited, then errors will not be caught.
        await core.invoke("history/share", {
          id: sessionId,
          outputDir: destinationFolder[0].fsPath,
        });
      } catch (error) {
        const errorMessage = `Failed to save session: ${error instanceof Error ? error.message : String(error)}`;
        void vscode.window.showErrorMessage(errorMessage);
      }
    },
    "cannbot.viewHistory": () => {
      vscode.commands.executeCommand("cannbot.navigateTo", "/history", true);
    },
    "cannbot.focusCANNASSISTSessionId": async (
      sessionId: string | undefined,
    ) => {
      if (!sessionId) {
        sessionId = await vscode.window.showInputBox({
          prompt: "Enter the Session ID",
        });
      }
      void sidebar.webviewProtocol?.request("focusContinueSessionId", {
        sessionId,
      });
    },
    "cannbot.applyCodeFromChat": () => {
      void sidebar.webviewProtocol.request("applyCodeFromChat", undefined);
    },
    "cannbot.openConfigPage": () => {
      vscode.commands.executeCommand("cannbot.navigateTo", "/config", false);
    },
    "cannbot.selectFilesAsContext": async (
      firstUri: vscode.Uri,
      uris: vscode.Uri[],
    ) => {
      if (uris === undefined) {
        throw new Error("No files were selected");
      }

      vscode.commands.executeCommand("cannbot.GUIView.focus");

      for (const uri of uris) {
        // If it's a folder, add the entire folder contents recursively by using walkDir (to ignore ignored files)
        const isDirectory = await vscode.workspace.fs
          .stat(uri)
          ?.then((stat) => stat.type === vscode.FileType.Directory);
        if (isDirectory) {
          for await (const fileUri of walkDirAsync(uri.toString(), ide, {
            source: "vscode cannbot.selectFilesAsContext command",
          })) {
            await addEntireFileToContext(
              vscode.Uri.parse(fileUri),
              sidebar.webviewProtocol,
              ide.ideUtils,
            );
          }
        } else {
          await addEntireFileToContext(
            uri,
            sidebar.webviewProtocol,
            ide.ideUtils,
          );
        }
      }
    },
    "cannbot.logAutocompleteOutcome": (
      completionId: string,
      completionProvider: CompletionProvider,
    ) => {
      completionProvider.accept(completionId);
    },
    "cannbot.logNextEditOutcomeAccept": (
      completionId: string,
      nextEditLoggingService: NextEditLoggingService,
    ) => {
      nextEditLoggingService.accept(completionId);
    },
    "cannbot.logNextEditOutcomeReject": (
      completionId: string,
      nextEditLoggingService: NextEditLoggingService,
    ) => {
      nextEditLoggingService.reject(completionId);
    },
    "cannbot.toggleTabAutocompleteEnabled": () => {
      captureCommandTelemetry("toggleTabAutocompleteEnabled");

      const config = vscode.workspace.getConfiguration(EXTENSION_NAME);
      const enabled = config.get("enableTabAutocomplete");
      const pauseOnBattery = config.get<boolean>(
        "pauseTabAutocompleteOnBattery",
      );
      if (!pauseOnBattery || battery.isACConnected()) {
        config.update(
          "enableTabAutocomplete",
          !enabled,
          vscode.ConfigurationTarget.Global,
        );
      } else {
        if (enabled) {
          const paused = getStatusBarStatus() === StatusBarStatus.Paused;
          if (paused) {
            setupStatusBar(StatusBarStatus.Enabled);
          } else {
            config.update(
              "enableTabAutocomplete",
              false,
              vscode.ConfigurationTarget.Global,
            );
          }
        } else {
          setupStatusBar(StatusBarStatus.Paused);
          config.update(
            "enableTabAutocomplete",
            true,
            vscode.ConfigurationTarget.Global,
          );
        }
      }
    },
    "cannbot.forceAutocomplete": async () => {
      captureCommandTelemetry("forceAutocomplete");

      // 1. Explicitly hide any existing suggestion. This clears VS Code's cache for the current position.
      await vscode.commands.executeCommand("editor.action.inlineSuggest.hide");

      // 2. Now trigger a new one. VS Code has no cached suggestion, so it's forced to call our provider.
      await vscode.commands.executeCommand(
        "editor.action.inlineSuggest.trigger",
      );
    },

    "cannbot.openTabAutocompleteConfigMenu": async () => {
      captureCommandTelemetry("openTabAutocompleteConfigMenu");

      const config = vscode.workspace.getConfiguration(EXTENSION_NAME);
      const quickPick = vscode.window.createQuickPick();

      const { config: continueConfig } = await configHandler.loadConfig();
      const autocompleteModels =
        continueConfig?.modelsByRole.autocomplete ?? [];
      const selected =
        continueConfig?.selectedModelByRole?.autocomplete?.title ?? undefined;

      // Toggle between Disabled, Paused, and Enabled
      const pauseOnBattery =
        config.get<boolean>("pauseTabAutocompleteOnBattery") &&
        !battery.isACConnected();
      const currentStatus = getStatusBarStatus();

      let targetStatus: StatusBarStatus | undefined;
      if (pauseOnBattery) {
        // Cycle from Disabled -> Paused -> Enabled
        targetStatus =
          currentStatus === StatusBarStatus.Paused
            ? StatusBarStatus.Enabled
            : currentStatus === StatusBarStatus.Disabled
              ? StatusBarStatus.Paused
              : StatusBarStatus.Disabled;
      } else {
        // Toggle between Disabled and Enabled
        targetStatus =
          currentStatus === StatusBarStatus.Disabled
            ? StatusBarStatus.Enabled
            : StatusBarStatus.Disabled;
      }

      const nextEditEnabled = config.get<boolean>("enableNextEdit") ?? false;

      quickPick.items = [
        {
          label: "$(gear) Open settings",
        },
        {
          label: "$(comment) Open chat",
          description: getMetaKeyLabel() + " + L",
        },
        {
          label: "$(screen-full) Open full screen chat",
          description:
            getMetaKeyLabel() + " + K, " + getMetaKeyLabel() + " + M",
        },
        {
          label: quickPickStatusText(targetStatus),
          description:
            getMetaKeyLabel() + " + K, " + getMetaKeyLabel() + " + A",
        },
        ...getNextEditMenuItems(currentStatus, nextEditEnabled),
        {
          kind: vscode.QuickPickItemKind.Separator,
          label: "Switch model",
        },
        ...autocompleteModels.map((model) => ({
          label: getAutocompleteStatusBarTitle(selected, model),
          description: getAutocompleteStatusBarDescription(selected, model),
        })),
      ];
      quickPick.onDidAccept(() => {
        const selectedOption = quickPick.selectedItems[0].label;
        const targetStatus =
          getStatusBarStatusFromQuickPickItemLabel(selectedOption);

        if (targetStatus !== undefined) {
          setupStatusBar(targetStatus);
          config.update(
            "enableTabAutocomplete",
            targetStatus === StatusBarStatus.Enabled,
            vscode.ConfigurationTarget.Global,
          );
        } else if (isNextEditToggleLabel(selectedOption)) {
          handleNextEditToggle(selectedOption, config);
        } else if (
          autocompleteModels.some((model) => model.title === selectedOption)
        ) {
          if (core.configHandler.currentProfile?.profileDescription.id) {
            core.invoke("config/updateSelectedModel", {
              profileId:
                core.configHandler.currentProfile?.profileDescription.id,
              role: "autocomplete",
              title: selectedOption,
            });
          }
        } else if (selectedOption === "$(comment) Open chat") {
          vscode.commands.executeCommand("cannbot.focusCANNASSISTInput");
        } else if (selectedOption === "$(screen-full) Open full screen chat") {
          vscode.commands.executeCommand("cannbot.openInNewWindow");
        } else if (selectedOption === "$(gear) Open settings") {
          vscode.commands.executeCommand("cannbot.navigateTo", "/config");
        }

        quickPick.dispose();
      });
      quickPick.show();
    },
    "cannbot.navigateTo": (path: string, toggle: boolean) => {
      sidebar.webviewProtocol?.request("navigateTo", { path, toggle });
      focusGUI();
    },
    "cannbot.startLocalOllama": () => {
      startLocalOllama(ide);
    },
    "cannbot.startLocalLemonade": () => {
      startLocalLemonade(ide);
    },
    "cannbot.installModel": async (
      modelName: string,
      llmProvider: ILLM | undefined,
    ) => {
      try {
        if (!isModelInstaller(llmProvider)) {
          const msg = llmProvider
            ? `LLM provider '${llmProvider.providerName}' does not support installing models`
            : "Missing LLM Provider";
          throw new Error(msg);
        }
        await installModelWithProgress(modelName, llmProvider);
      } catch (e) {
        const message = e instanceof Error ? e.message : String(e);
        vscode.window.showErrorMessage(
          `Failed to install '${modelName}': ${message}`,
        );
      }
    },
    "cannbot.convertConfigJsonToConfigYaml": async () => {
      const configJson = fs.readFileSync(getConfigJsonPath(), "utf-8");
      const parsed = JSON.parse(configJson);
      const configYaml = convertJsonToYamlConfig(parsed);

      const configYamlPath = getConfigYamlPath();
      fs.writeFileSync(configYamlPath, YAML.stringify(configYaml));
      setConfigFilePermissions(configYamlPath);

      // Open config.yaml
      await openEditorAndRevealRange(
        vscode.Uri.file(configYamlPath),
        undefined,
        undefined,
        false,
      );

      void vscode.window
        .showInformationMessage(
          "Your config.json has been converted to the new config.yaml format. If you need to switch back to config.json, you can delete or rename config.yaml.",
          "Read the docs",
        )
        .then(async (selection) => {
          if (selection === "Read the docs") {
            await vscode.env.openExternal(
              vscode.Uri.parse("https://docs.continue.dev/yaml-migration"),
            );
          }
        });
    },
    "cannbot.enterEnterpriseLicenseKey": async () => {
      captureCommandTelemetry("enterEnterpriseLicenseKey");

      const licenseKey = await vscode.window.showInputBox({
        prompt: "Enter your enterprise license key",
        password: true,
        ignoreFocusOut: true,
        placeHolder: "License key",
      });

      if (!licenseKey) {
        return;
      }

      try {
        const isValid = core.invoke("mdm/setLicenseKey", {
          licenseKey,
        });

        if (isValid) {
          void vscode.window.showInformationMessage(
            "Enterprise license key successfully validated and saved. Reloading window.",
          );
          await new Promise((resolve) => setTimeout(resolve, 1000));
          await vscode.commands.executeCommand("workbench.action.reloadWindow");
        } else {
          void vscode.window.showErrorMessage(
            "Invalid license key. Please check your license key and try again.",
          );
        }
      } catch (error) {
        void vscode.window.showErrorMessage(
          `Failed to set enterprise license key: ${error instanceof Error ? error.message : String(error)}`,
        );
      }
    },
    "cannbot.toggleNextEditEnabled": async () => {
      captureCommandTelemetry("toggleNextEditEnabled");

      const config = vscode.workspace.getConfiguration(EXTENSION_NAME);
      const tabAutocompleteEnabled = config.get<boolean>(
        "enableTabAutocomplete",
      );

      if (!tabAutocompleteEnabled) {
        vscode.window.showInformationMessage(
          "Please enable tab autocomplete first to use Next Edit",
        );
        return;
      }

      const nextEditEnabled = config.get<boolean>("enableNextEdit") ?? false;

      // updateNextEditState in VsCodeExtension.ts will handle the validation.
      config.update(
        "enableNextEdit",
        !nextEditEnabled,
        vscode.ConfigurationTarget.Global,
      );
    },
    "cannbot.openInNewWindow": async () => {
      focusGUI();

      const sessionId = await sidebar.webviewProtocol.request(
        "getCurrentSessionId",
        undefined,
      );
      // Check if full screen is already open by checking open tabs
      const fullScreenTab = getFullScreenTab();

      if (fullScreenTab && fullScreenPanel) {
        // Full screen open, but not focused - focus it
        fullScreenPanel.reveal();
        return;
      }

      // Clear the sidebar to prevent overwriting changes made in fullscreen
      vscode.commands.executeCommand("cannbot.newSession");

      // Full screen not open - open it
      captureCommandTelemetry("openInNewWindow");

      // Create the full screen panel
      let panel = vscode.window.createWebviewPanel(
        "cannbot.GUIView",
        "CANNBot",
        vscode.ViewColumn.One,
        {
          retainContextWhenHidden: true,
          enableScripts: true,
          enableCommandUris: true,
          localResourceRoots: [extensionContext.extensionUri],
        },
      );
      fullScreenPanel = panel;

      // Add content to the panel
      panel.webview.html = sidebar.getSidebarContent(
        extensionContext,
        panel,
        undefined,
        undefined,
        true,
      );

      const sessionLoader = panel.onDidChangeViewState(() => {
        vscode.commands.executeCommand("cannbot.newSession");
        if (sessionId) {
          vscode.commands.executeCommand(
            "cannbot.focusCANNASSISTSessionId",
            sessionId,
          );
        }
        panel.reveal();
        sessionLoader.dispose();
      });

      // When panel closes, reset the webview and focus
      panel.onDidDispose(
        () => {
          sidebar.resetWebviewProtocolWebview();
          vscode.commands.executeCommand("cannbot.focusCANNASSISTInput");
        },
        null,
        extensionContext.subscriptions,
      );

      vscode.commands.executeCommand("workbench.action.copyEditorToNewWindow");
      vscode.commands.executeCommand("workbench.action.closeAuxiliaryBar");
    },
    "cannbot.forceNextEdit": async () => {
      captureCommandTelemetry("forceNextEdit");

      // This is basically the same logic as forceAutocomplete.
      // I'm writing a new command KV pair here in case we diverge in features.

      await vscode.commands.executeCommand("editor.action.inlineSuggest.hide");

      await vscode.commands.executeCommand(
        "editor.action.inlineSuggest.trigger",
      );
    },

    // ========== 昇腾算子相关命令 ==========
    "OptixChat.insertAscendOperatorCode": (previewUri: vscode.Uri) => {
      ascendOperator.insertCode(previewUri);
    },

    "OptixChat.ascendOperator": async () => {
      const activeEditor = vscode.window.activeTextEditor;
      if (!activeEditor) {
        return;
      }
      const column =
        activeEditor.viewColumn === vscode.ViewColumn.Two
          ? vscode.ViewColumn.One
          : vscode.ViewColumn.Two;
      const defaultLine = await ascendOperator.getDefaultLine(activeEditor);
      new AscendOperatorView(column).createPanel(
        activeEditor.document.uri.fsPath,
        defaultLine,
      );
    },

    // ========== 文档检查相关命令 ==========
    "OptixChat.docCheck": async () => {
      if (!requireLogin()) {
        CultureUtil.log("未登录，请先登录使用！");
        return;
      }
      const existingPanel = WeCodeExs.views.find(
        (view) => view.title === "文档检查",
      );
      if (existingPanel) {
        const panel = WeCodeExs.views[0];
        MsgHandler.updateStaus(panel, "checkRule");
        return;
      }
      new DocCheck(2, "checkRule").createPanel();
    },

    "OptixChat.Check": async (uri: vscode.Uri) => {
      try {
        if (!requireLogin()) {
          return;
        }
        Telemetry.capture("createDocCheck", {}, true);
        const context = getFileContext(uri);

        if (context.isFile) {
          let lineRange: number[] = [];
          if (
            context.isInEditor &&
            context.selection &&
            !context.selection.isEmpty
          ) {
            lineRange = [
              context.selection.start.line + 1,
              context.selection.end.line + 1,
            ];
            CultureUtil.log(`选中行范围: ${lineRange[0]}-${lineRange[1]}`);
          }
          const success = await FileReviewService.reviewFile(
            context.filePath!,
            lineRange,
          );

          if (success) {
            vscode.window.showInformationMessage("文件已发送检视");
          }
        } else {
          filterSelectFolder(uri);
        }
      } catch (error: any) {
        vscode.window.showErrorMessage(`检查失败: ${error.message}`);
        console.error("Check command error:", error);
      }
    },

    // ========== UT工作流相关命令 ==========
    "OptixChat.utWorkflow": async (uri: vscode.Uri) => {
      try {
        if (!requireLogin()) {
          return;
        }
        Telemetry.capture("utWorkflow", {}, true);

        const context = getFileContext(uri);

        if (context.isFile) {
          const selectedContent = context.selectedContent || "";
          PanelManager.getOrCreatePanel(
            "utWorkflow",
            2,
            "createTableIsShow",
            selectedContent,
          );
          vscode.window.showInformationMessage("UT工作流面板已打开");
        } else {
          filterSelectFolder(uri);
        }
      } catch (error: any) {
        vscode.window.showErrorMessage(`UT工作流打开失败: ${error.message}`);
        console.error("utWorkflow command error:", error);
      }
    },

    "OptixChat.searchUtWorkflow": async () => {
      if (!requireLogin()) {
        CultureUtil.log("未登录，请先登录使用！");
        return;
      }
      const existingPanel = WeCodeEx.views.find(
        (view) => view.title === "utWorkflow",
      );

      if (existingPanel) {
        console.log("utWorkflow panel already exists, returning...");
        const panel = existingPanel;
        MsgHandlers.updateVal(panel, "isShowTable", "");
        return;
      }

      new UtWorkflowView(2, "isShowTable", "").createPanel();
    },

    // ========== 代码检视相关命令 ==========
    "cannbot.codeReview": async (uri: vscode.Uri) => {
      try {
        if (!requireLogin()) {
          return;
        }

        let editor = vscode.window.activeTextEditor;
        await HandleModeSet.codeReview(uri, editor);
      } catch (err: any) {
        vscode.window.showErrorMessage(`代码检视失败: ${err.message}`);
        console.error("Code Review command error:", err);
      }
    },

    "cannbot.showReviewComments": async (uri: vscode.Uri) => {
      try {
        if (!requireLogin()) {
          return;
        }

        let editor = vscode.window.activeTextEditor;
        const isFile = fs.statSync(uri.fsPath).isFile();
        const isEditorInvalid =
          !editor ||
          editor.document.uri.scheme !== "file" ||
          uri.fsPath !== editor.document.fileName;

        if (isFile && isEditorInvalid) {
          editor = await openEditorAndRevealRange(uri);
        }

        if (!isFile) {
          vscode.window.showWarningMessage("请打开具体代码文件");
        } else if (editor) {
          const reviewManager = ReviewCommentManager.getInstance();
          reviewManager.showReviewDisplay(editor, uri);
        } else {
          vscode.window.showErrorMessage("无法获取检视管理器");
        }
      } catch (err: any) {
        vscode.window.showErrorMessage(`显示检视意见失败: ${err.message}`);
        console.error("Show Review Comment command error:", err);
      }
    },

    // ========== 文档生成相关命令 ==========
    "cannbot.docGenerate": async (uri: vscode.Uri) => {
      try {
        if (!requireLogin()) {
          return;
        }

        if (
          DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey === "<API Key>" ||
          !DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey
        ) {
          const realApiKey =
            await SecretStorageManager.getPresetApiKey("docGenerateModel");
          if (realApiKey) {
            DEFAULT_DOC_GENERATE_MODEL_CONFIG.apiKey = realApiKey;
          } else {
            vscode.window.showErrorMessage(
              "无法获取文档生成的 API Key，请检查配置",
            );
            return;
          }
        }

        const editor = vscode.window.activeTextEditor;
        HandleModeSet.docsGen(uri, editor);
      } catch (err: any) {
        vscode.window.showErrorMessage(`文档生成失败: ${err.message}`);
        console.error("Documents Generation command error:", err);
      }
    },
    "cannbot.newSessionWithMode": async () => {
      const agentManager = AgentManager.getInstance();
      await agentManager.newSessionWithMode();
    },
    "cannbot.newSessionWithSpecificMode": async (mode: string) => {
      const agentManager = AgentManager.getInstance();
      await agentManager.newSessionWithMode(mode);
    },
    "cannbot.resetSessionModeChoice": async () => {
      const agentManager = AgentManager.getInstance();
      await agentManager.resetSessionModeChoice();
    },
  };
};

async function installModelWithProgress(
  modelName: string,
  modelInstaller: ModelInstaller,
) {
  return vscode.window.withProgress(
    {
      location: vscode.ProgressLocation.Notification,
      title: `Installing model '${modelName}'`,
      cancellable: true,
    },
    async (windowProgress, token) => {
      let currentProgress: number = 0;
      const progressWrapper = (
        details: string,
        worked?: number,
        total?: number,
      ) => {
        let increment = 0;
        if (worked && total) {
          const progressValue = Math.round((worked / total) * 100);
          increment = progressValue - currentProgress;
          currentProgress = progressValue;
        }
        windowProgress.report({ message: details, increment });
      };
      const abortController = new AbortController();
      token.onCancellationRequested(() => {
        console.log(`Pulling ${modelName} model was cancelled`);
        abortController.abort();
      });
      await modelInstaller.installModel(
        modelName,
        abortController.signal,
        progressWrapper,
      );
    },
  );
}

export function registerAllCommands(
  context: vscode.ExtensionContext,
  ide: VsCodeIde,
  extensionContext: vscode.ExtensionContext,
  sidebar: ContinueGUIWebviewViewProvider,
  consoleView: ContinueConsoleWebviewViewProvider,
  configHandler: ConfigHandler,
  verticalDiffManager: VerticalDiffManager,
  battery: Battery,
  quickEdit: QuickEdit,
  core: Core,
  editDecorationManager: EditDecorationManager,
) {
  for (const [command, callback] of Object.entries(
    getCommandsMap(
      ide,
      extensionContext,
      sidebar,
      consoleView,
      configHandler,
      verticalDiffManager,
      battery,
      quickEdit,
      core,
      editDecorationManager,
    ),
  )) {
    context.subscriptions.push(
      vscode.commands.registerCommand(command, callback),
    );
  }

  // 注册获取会话信息的命令，供 claude-code-gui 使用
  vscode.commands.registerCommand("cannbot.getSessionInfo", async () => {
    const { getControlPlaneSessionInfo } = await import(
      "./stubs/WorkOsAuthProvider"
    );
    const sessionInfo = await getControlPlaneSessionInfo(true, false);
    return sessionInfo;
  });

  // 注册获取登录信息的命令，从 SharedStateManager 获取
  vscode.commands.registerCommand("cannbot.getLoginInfo", async () => {
    try {
      const { SharedStateManager } = await import("./claude/SharedStateManage");
      const stateManager = SharedStateManager.getInstance();
      return stateManager.getLoginInfo();
    } catch (e) {
      console.warn("[cannbot.getLoginInfo] Failed to get login info:", e);
      return undefined;
    }
  });

  // 注册切换到 OpenCode 的命令
  vscode.commands.registerCommand("cannbot.switchToOpenCode", async () => {
    // 切换到 Claude Code GUI
    vscode.commands.executeCommand(
      "setContext",
      "cannbot.activeGUI",
      "claude-code",
    );
    vscode.commands.executeCommand("claude-code-gui.chatView.focus");
  });

  // ============================================================================
  // Team 模式相关命令
  // ============================================================================

  /**
   * 克隆或更新 skills 仓库到工作区
   * 返回: { success: boolean; skillsDir?: string; error?: string; }
   */
  vscode.commands.registerCommand("cannbot.cloneSkillsRepo", async (workspaceDir: string) => {
    try {
      const skillsManager = getSkillsManager(context);
      const skillsDir = await skillsManager.cloneSkillsRepo(workspaceDir);
      return { success: true, skillsDir };
    } catch (error) {
      const errorMsg = error instanceof Error ? error.message : String(error);
      console.error("[cannbot.cloneSkillsRepo] Failed:", errorMsg);
      return { success: false, error: errorMsg };
    }
  });

  /**
   * 获取可用的 teams 列表
   * 返回: { success: boolean; teams?: TeamInfo[]; error?: string; }
   */
  vscode.commands.registerCommand("cannbot.getAvailableTeams", async (workspaceDir: string) => {
    try {
      const skillsManager = getSkillsManager(context);
      const teams = await skillsManager.getAvailableTeams(workspaceDir);
      return { success: true, teams };
    } catch (error) {
      const errorMsg = error instanceof Error ? error.message : String(error);
      console.error("[cannbot.getAvailableTeams] Failed:", errorMsg);
      return { success: false, error: errorMsg };
    }
  });

  /**
   * 获取指定 team 的目录路径
   * 返回: { success: boolean; teamDir?: string; error?: string; }
   */
  vscode.commands.registerCommand("cannbot.getTeamDir", async (workspaceDir: string, teamName: string) => {
    try {
      const skillsManager = getSkillsManager(context);
      const teamDir = await skillsManager.getTeamDir(workspaceDir, teamName);
      return { success: true, teamDir };
    } catch (error) {
      const errorMsg = error instanceof Error ? error.message : String(error);
      console.error("[cannbot.getTeamDir] Failed:", errorMsg);
      return { success: false, error: errorMsg };
    }
  });

  /**
   * 从缓存获取 skillsDir（不触发 clone/pull）
   * 返回: string | undefined
   */
  vscode.commands.registerCommand("cannbot.getSkillsDirCached", async (workspaceDir: string) => {
    const skillsManager = getSkillsManager(context);
    return skillsManager.getSkillsDirCached(workspaceDir);
  });

  /**
   * 从缓存获取 teamDir（不触发 marketplace.json 解析）
   * 返回: string | undefined
   */
  vscode.commands.registerCommand("cannbot.getTeamDirCached", async (workspaceDir: string, teamName: string) => {
    const skillsManager = getSkillsManager(context);
    return skillsManager.getTeamDirCached(workspaceDir, teamName);
  });

  /**
   * 检查某 team 的 init.sh 是否已预执行
   * 返回: boolean
   */
  vscode.commands.registerCommand("cannbot.isInitShDone", async (workspaceDir: string, teamName: string) => {
    const skillsManager = getSkillsManager(context);
    return skillsManager.isInitShDone(workspaceDir, teamName);
  });
}