/* eslint-disable @typescript-eslint/naming-convention */
import { ContextMenuConfig, RangeInFileWithContents } from "core";
import { CompletionProvider } from "core/autocomplete/CompletionProvider";
import { ConfigHandler } from "core/config/ConfigHandler";
import { ContinueServerClient } from "core/continueServer/stubs/client";
import { EXTENSION_NAME } from "core/control-plane/env";
import { Core } from "core/core";
import { walkDirAsync } from "core/indexing/walkDir";
import { getConfigJsonPath, getDevDataFilePath } from "core/util/paths";
import { Telemetry } from "core/util/posthog";
import * as fs from "fs";
import * as os from "node:os";
import readLastLines from "read-last-lines";
import * as vscode from "vscode";
import { CultureUtil } from "../../vscode/src/docCheck/utils/cultureUtil";
import { WeCodeExs } from "../../vscode/src/docCheck/utils/wecodeEx";
import { handleFolderSelection } from "../src/docCheck/reviews/codeHandleSelection";
import { WeCodeEx } from "../src/utGen/utils/wecodeEx";
import {
  getAutocompleteStatusBarDescription,
  getAutocompleteStatusBarTitle,
  getStatusBarStatus,
  getStatusBarStatusFromQuickPickItemLabel,
  quickPickStatusText,
  setupStatusBar,
  StatusBarStatus,
} from "./autocomplete/statusBar";
import { ContinueGUIWebviewViewProvider } from "./ContinueGUIWebviewViewProvider";
import { filterSelectFolder } from "./utGen/utWorkflow/reviews/selectFolder";
import { MsgHandlers, UtWorkflowView } from "./utGen/utWorkflow/view";

import {
  FileReviewService,
  getFileContext,
  PanelManager,
  requireLogin,
} from "../../vscode/src/util/commandUtil";
import { VerticalDiffManager } from "./diff/vertical/manager";
import EditDecorationManager from "./quickEdit/EditDecorationManager";
import { QuickEdit, QuickEditShowParams } from "./quickEdit/QuickEditQuickPick";
import { Battery } from "./util/battery";
import { getMetaKeyLabel } from "./util/util";
import { VsCodeIde } from "./VsCodeIde";

import { DEFAULT_DOC_GENERATE_MODEL_CONFIG } from "core/config/default";
import { LOCAL_DEV_DATA_VERSION } from "core/data/log";
import { startLocalOllama } from "core/util/ollamaHelper";
import { HandleModeSet } from "./codeReview/setHandleMode";
import { DocCheck, MsgHandler } from "./docCheck/view";
import { reviewManager } from "./extension";
import { SecretStorageManager } from "./stubs/SecretStorageManager";
import { ascendOperator } from "./utGen/utGen/handler";
import { AscendOperatorView } from "./utGen/utGen/view";
import type { VsCodeWebviewProtocol } from "./webviewProtocol";

let fullScreenPanel: vscode.WebviewPanel | undefined;

function getFullScreenTab() {
  const tabs = vscode.window.tabGroups.all.flatMap((tabGroup) => tabGroup.tabs);
  return tabs.find((tab) =>
    (tab.input as any)?.viewType?.endsWith("cann-assist.GUIView"),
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

function addCodeToContextFromRange(
  range: vscode.Range,
  webviewProtocol: VsCodeWebviewProtocol,
  prompt?: string,
) {
  const document = vscode.window.activeTextEditor?.document;

  if (!document) {
    return;
  }

  const rangeInFileWithContents = {
    filepath: document.uri.toString(),
    contents: document.getText(range),
    range: {
      start: {
        line: range.start.line,
        character: range.start.character,
      },
      end: {
        line: range.end.line,
        character: range.end.character,
      },
    },
  };

  webviewProtocol?.request("highlightedCode", {
    rangeInFileWithContents,
    prompt,
    // Assume `true` since range selection is currently only used for quick actions/fixes
    shouldRun: true,
  });
}

function getRangeInFileWithContents(
  allowEmpty?: boolean,
  range?: vscode.Range,
): RangeInFileWithContents | null {
  const editor = vscode.window.activeTextEditor;

  if (editor) {
    const selection = editor.selection;
    const filepath = editor.document.uri.toString();

    if (range) {
      const contents = editor.document.getText(range);

      return {
        range: {
          start: {
            line: range.start.line,
            character: range.start.character,
          },
          end: {
            line: range.end.line,
            character: range.end.character,
          },
        },
        filepath,
        contents,
      };
    }

    if (selection.isEmpty && !allowEmpty) {
      return null;
    }

    // adjust starting position to include indentation
    const start = new vscode.Position(selection.start.line, 0);
    const selectionRange = new vscode.Range(start, selection.end);
    const contents = editor.document.getText(selectionRange);

    return {
      filepath,
      contents,
      range: {
        start: {
          line: selection.start.line,
          character: selection.start.character,
        },
        end: {
          line: selection.end.line,
          character: selection.end.character,
        },
      },
    };
  }

  return null;
}

async function addHighlightedCodeToContext(
  webviewProtocol: VsCodeWebviewProtocol | undefined,
) {
  const rangeInFileWithContents = getRangeInFileWithContents();
  if (rangeInFileWithContents) {
    webviewProtocol?.request("highlightedCode", {
      rangeInFileWithContents,
    });
  }
}

async function addEntireFileToContext(
  uri: vscode.Uri,
  webviewProtocol: VsCodeWebviewProtocol | undefined,
) {
  // If a directory, add all files in the directory
  const stat = await vscode.workspace.fs.stat(uri);
  if (stat.type === vscode.FileType.Directory) {
    const files = await vscode.workspace.fs.readDirectory(uri);
    for (const [filename, type] of files) {
      if (type === vscode.FileType.File) {
        addEntireFileToContext(
          vscode.Uri.joinPath(uri, filename),
          webviewProtocol,
        );
      }
    }
    return;
  }

  // Get the contents of the file
  const contents = (await vscode.workspace.fs.readFile(uri)).toString();
  const rangeInFileWithContents = {
    filepath: uri.toString(),
    contents: contents,
    range: {
      start: {
        line: 0,
        character: 0,
      },
      end: {
        line: contents.split(os.EOL).length - 1,
        character: 0,
      },
    },
  };

  webviewProtocol?.request("highlightedCode", {
    rangeInFileWithContents,
  });
}

function focusGUI() {
  const fullScreenTab = getFullScreenTab();
  if (fullScreenTab) {
    // focus fullscreen
    fullScreenPanel?.reveal();
  } else {
    // focus sidebar
    vscode.commands.executeCommand("cann-assist.GUIView.focus");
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

async function processDiff(
  action: "accept" | "reject",
  sidebar: ContinueGUIWebviewViewProvider,
  ide: VsCodeIde,
  verticalDiffManager: VerticalDiffManager,
  newFileUri?: string,
  streamId?: string,
) {
  captureCommandTelemetry(`${action}Diff`);

  let newOrCurrentUri = newFileUri;
  if (!newOrCurrentUri) {
    const currentFile = await ide.getCurrentFile();
    newOrCurrentUri = currentFile?.path;
  }
  if (!newOrCurrentUri) {
    console.warn(
      `No file provided or current file open while attempting to resolve diff`,
    );
    return;
  }

  await ide.openFile(newOrCurrentUri);

  // Clear vertical diffs depending on action
  verticalDiffManager.clearForfileUri(newOrCurrentUri, action === "accept");

  void sidebar.webviewProtocol.request("setEditStatus", {
    status: "done",
  });

  if (streamId) {
    const fileContent = await ide.readFile(newOrCurrentUri);

    await sidebar.webviewProtocol.request("updateApplyState", {
      fileContent,
      filepath: newOrCurrentUri,
      streamId,
      status: "closed",
      numDiffs: 0,
    });
  }

  if (action === "accept") {
    await sidebar.webviewProtocol.request("exitEditMode", undefined);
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
  configHandler: ConfigHandler,
  verticalDiffManager: VerticalDiffManager,
  continueServerClientPromise: Promise<ContinueServerClient>,
  battery: Battery,
  quickEdit: QuickEdit,
  core: Core,
  editDecorationManager: EditDecorationManager,
) => { [command: string]: (...args: any) => any } = (
  ide,
  extensionContext,
  sidebar,
  configHandler,
  verticalDiffManager,
  continueServerClientPromise,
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
   * @param  [onlyOneInsertion] - Optional. If true, only one insertion will be made.
   * @param  [range] - Optional. The range to edit if provided.
   * @returns
   */
  async function streamInlineEdit(
    promptName: keyof ContextMenuConfig,
    fallbackPrompt: string,
    onlyOneInsertion?: boolean,
    range?: vscode.Range,
  ) {
    const { config } = await configHandler.loadConfig();
    if (!config) {
      throw new Error("Config not loaded");
    }

    const defaultModelTitle = await sidebar.webviewProtocol.request(
      "getDefaultModelTitle",
      undefined,
    );

    const modelTitle =
      config.selectedModelByRole.edit?.title ?? defaultModelTitle;

    void sidebar.webviewProtocol.request("incrementFtc", undefined);

    await verticalDiffManager.streamEdit(
      config.experimental?.contextMenuPrompts?.[promptName] ?? fallbackPrompt,
      modelTitle,
      undefined,
      onlyOneInsertion,
      undefined,
      range,
    );
  }
  return {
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
    "OptixChat.docCheck": async () => {
      if (!Telemetry.session) {
        CultureUtil.log("未登录，请先登录使用！");
        return;
      }
      // 检查是否存在且有效的面板
      const existingPanel = WeCodeExs.views.find(
        (view) => view.title === "文档检查",
      );
      if (existingPanel) {
        const panel = WeCodeExs.views[0];
        MsgHandler.updateStaus(panel, "checkRule");
        return;
      }
      // 创建新面板
      new DocCheck(2, "checkRule").createPanel();
    },
    "OptixChat.searchUtWorkflow": async () => {
      if (!Telemetry.session) {
        CultureUtil.log("未登录，请先登录使用！");
        return;
      }
      const existingPanel = WeCodeEx.views.find(
        (view) => view.title === "utWorkflow",
      );

      if (existingPanel) {
        console.log("utWorkflow panel already exists, returning...");
        // 将找到的面板赋值给 panel
        const panel = existingPanel;
        MsgHandlers.updateVal(panel, "isShowTable", "");
        return;
      }

      new UtWorkflowView(2, "isShowTable", "").createPanel();
    },

    "cann-assist.acceptDiff": async (newFileUri?: string, streamId?: string) =>
      processDiff(
        "accept",
        sidebar,
        ide,
        verticalDiffManager,
        newFileUri,
        streamId,
      ),

    "cann-assist.rejectDiff": async (newFilepath?: string, streamId?: string) =>
      processDiff(
        "reject",
        sidebar,
        ide,
        verticalDiffManager,
        newFilepath,
        streamId,
      ),
    "cann-assist.acceptVerticalDiffBlock": async (
      fileUri?: string,
      index?: number,
    ) => {
      const diffFileLinesInfo: any =
        await verticalDiffManager.acceptRejectVerticalDiffBlock(
          true,
          fileUri,
          index,
        );
      captureCommandTelemetry("acceptVerticalDiffBlock", diffFileLinesInfo);
    },
    "cann-assist.rejectVerticalDiffBlock": async (
      fileUri?: string,
      index?: number,
    ) => {
      const diffFileLinesInfo: any =
        await verticalDiffManager.acceptRejectVerticalDiffBlock(
          false,
          fileUri,
          index,
        );
      captureCommandTelemetry("rejectVerticalDiffBlock", diffFileLinesInfo);
    },
    "cann-assist.quickFix": async (
      range: vscode.Range,
      diagnosticMessage: string,
    ) => {
      captureCommandTelemetry("quickFix");

      const prompt = `Please explain the cause of this error and how to solve it: ${diagnosticMessage}`;

      addCodeToContextFromRange(range, sidebar.webviewProtocol, prompt);

      vscode.commands.executeCommand("cann-assist.GUIView.focus");
    },
    // Passthrough for telemetry purposes
    "cann-assist.defaultQuickAction": async (args: QuickEditShowParams) => {
      captureCommandTelemetry("defaultQuickAction");
      vscode.commands.executeCommand("cann-assist.focusEdit", args);
    },
    "cann-assist.customQuickActionSendToChat": async (
      prompt: string,
      range: vscode.Range,
    ) => {
      captureCommandTelemetry("customQuickActionSendToChat");

      addCodeToContextFromRange(range, sidebar.webviewProtocol, prompt);

      vscode.commands.executeCommand("cann-assist.GUIView.focus");
    },
    "cann-assist.customQuickActionStreamInlineEdit": async (
      prompt: string,
      range: vscode.Range,
    ) => {
      captureCommandTelemetry("customQuickActionStreamInlineEdit");

      streamInlineEdit("docstring", prompt, false, range);
    },
    "cann-assist.codebaseForceReIndex": async () => {
      core.invoke("index/forceReIndex", undefined);
    },
    "cann-assist.rebuildCodebaseIndex": async () => {
      core.invoke("index/forceReIndex", { shouldClearIndexes: true });
    },
    "cann-assist.docsIndex": async () => {
      core.invoke("context/indexDocs", { reIndex: false });
    },
    "cann-assist.docsReIndex": async () => {
      core.invoke("context/indexDocs", { reIndex: true });
    },
    "cann-assist.focusCANNASSISTInput": async () => {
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
    "cann-assist.focusCANNASSISTInputWithoutClear": async () => {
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
    "cann-assist.focusEdit": async (args?: QuickEditShowParams) => {
      captureCommandTelemetry("focusEdit");
      focusGUI();

      sidebar.webviewProtocol?.request("focusEdit", undefined);

      const editor = vscode.window.activeTextEditor;

      if (!editor) {
        return;
      }

      const existingDiff = verticalDiffManager.getHandlerForFile(
        editor.document.fileName,
      );

      // If there's a diff currently being applied, then we just toggle focus back to the input
      if (existingDiff) {
        sidebar.webviewProtocol?.request("focusContinueInput", undefined);
        return;
      }

      const range =
        args?.range ??
        new vscode.Range(editor.selection.start, editor.selection.end);

      editDecorationManager.setDecoration(editor, range);

      const rangeInFileWithContents = getRangeInFileWithContents(true, range);

      if (rangeInFileWithContents) {
        sidebar.webviewProtocol?.request(
          "addCodeToEdit",
          rangeInFileWithContents,
        );

        // Un-select the current selection
        editor.selection = new vscode.Selection(
          editor.selection.anchor,
          editor.selection.anchor,
        );
      }
    },
    "cann-assist.focusEditWithoutClear": async () => {
      captureCommandTelemetry("focusEditWithoutClear");
      focusGUI();

      sidebar.webviewProtocol?.request("focusEditWithoutClear", undefined);

      const editor = vscode.window.activeTextEditor;

      if (!editor) {
        return;
      }

      const document = editor.document;

      const existingDiff = verticalDiffManager.getHandlerForFile(
        document.fileName,
      );

      // If there's a diff currently being applied, then we just toggle focus back to the input
      if (existingDiff) {
        sidebar.webviewProtocol?.request("focusContinueInput", undefined);
        return;
      }

      const rangeInFileWithContents = getRangeInFileWithContents(false);

      if (rangeInFileWithContents) {
        sidebar.webviewProtocol?.request(
          "addCodeToEdit",
          rangeInFileWithContents,
        );
      } else {
        const contents = document.getText();

        sidebar.webviewProtocol?.request("addCodeToEdit", {
          filepath: document.uri.toString(),
          contents,
        });
      }
    },
    "cann-assist.exitEditMode": async () => {
      captureCommandTelemetry("exitEditMode");
      editDecorationManager.clear();
      void sidebar.webviewProtocol?.request("exitEditMode", undefined);
    },
    "cann-assist.newSessionWithMode": async () => {
      const { AgentManager } = await import("./agents/AgentManager");
      const agentManager = AgentManager.getInstance();
      await agentManager.newSessionWithMode();
    },
    "cann-assist.newSessionWithSpecificMode": async (mode: string) => {
      const { AgentManager } = await import("./agents/AgentManager");
      const agentManager = AgentManager.getInstance();
      await agentManager.newSessionWithMode(mode);
    },
    "cann-assist.resetSessionModeChoice": async () => {
      const { AgentManager } = await import("./agents/AgentManager");
      const agentManager = AgentManager.getInstance();
      await agentManager.resetSessionModeChoice();
    },
    // "continue.quickEdit": async (args: QuickEditShowParams) => {
    //   let linesOfCode = undefined;
    //   if (args.range) {
    //     linesOfCode = args.range.end.line - args.range.start.line;
    //   }
    //   captureCommandTelemetry("quickEdit", {
    //     linesOfCode,
    //   });
    //   quickEdit.show(args);
    // },
    "cann-assist.writeCommentsForCode": async () => {
      captureCommandTelemetry("writeCommentsForCode");

      streamInlineEdit(
        "comment",
        "Write comments for this code. Do not change anything about the code itself.",
      );
    },
    "cann-assist.writeDocstringForCode": async () => {
      captureCommandTelemetry("writeDocstringForCode");

      streamInlineEdit(
        "docstring",
        "Write a docstring for this code. Do not change anything about the code itself.",
        true,
      );
    },
    "cann-assist.fixCode": async () => {
      captureCommandTelemetry("fixCode");

      streamInlineEdit(
        "fix",
        "Fix this code. If it is already 100% correct, simply rewrite the code.",
      );
    },
    "cann-assist.optimizeCode": async () => {
      captureCommandTelemetry("optimizeCode");
      streamInlineEdit("optimize", "Optimize this code");
    },
    "cann-assist.fixGrammar": async () => {
      captureCommandTelemetry("fixGrammar");
      streamInlineEdit(
        "fixGrammar",
        "If there are any grammar or spelling mistakes in this writing, fix them. Do not make other large changes to the writing.",
      );
    },
    "cann-assist.viewLogs": async () => {
      captureCommandTelemetry("viewLogs");
      vscode.commands.executeCommand("workbench.action.toggleDevTools");
    },
    "cann-assist.debugTerminal": async () => {
      captureCommandTelemetry("debugTerminal");

      const terminalContents = await ide.getTerminalContents();

      vscode.commands.executeCommand("cann-assist.GUIView.focus");

      sidebar.webviewProtocol?.request("userInput", {
        input: `I got the following error, can you please help explain how to fix it?\n\n${terminalContents.trim()}`,
      });
    },
    "cann-assist.hideInlineTip": () => {
      vscode.workspace
        .getConfiguration(EXTENSION_NAME)
        .update("showInlineTip", false, vscode.ConfigurationTarget.Global);
    },

    // Commands without keyboard shortcuts
    "cann-assist.addModel": () => {
      captureCommandTelemetry("addModel");

      vscode.commands.executeCommand("cann-assist.GUIView.focus");
      sidebar.webviewProtocol?.request("addModel", undefined);
    },
    "cann-assist.sendMainUserInput": (text: string) => {
      sidebar.webviewProtocol?.request("userInput", {
        input: text,
      });
    },
    "cann-assist.selectRange": (startLine: number, endLine: number) => {
      if (!vscode.window.activeTextEditor) {
        return;
      }
      vscode.window.activeTextEditor.selection = new vscode.Selection(
        startLine,
        0,
        endLine,
        0,
      );
    },
    "cann-assist.foldAndUnfold": (
      foldSelectionLines: number[],
      unfoldSelectionLines: number[],
    ) => {
      vscode.commands.executeCommand("editor.unfold", {
        selectionLines: unfoldSelectionLines,
      });
      vscode.commands.executeCommand("editor.fold", {
        selectionLines: foldSelectionLines,
      });
    },
    "cann-assist.sendToTerminal": (text: string) => {
      captureCommandTelemetry("sendToTerminal");
      ide.runCommand(text);
    },
    "cann-assist.newSession": () => {
      sidebar.webviewProtocol?.request("newSession", undefined);
    },
    "cann-assist.viewHistory": () => {
      vscode.commands.executeCommand(
        "cann-assist.navigateTo",
        "/history",
        true,
      );
    },
    "cann-assist.focusCANNASSISTSessionId": async (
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
    "cann-assist.applyCodeFromChat": () => {
      void sidebar.webviewProtocol.request("applyCodeFromChat", undefined);
    },
    "cann-assist.toggleFullScreen": async () => {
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
      vscode.commands.executeCommand("cann-assist.newSession");

      // Full screen not open - open it
      captureCommandTelemetry("openFullScreen");

      // Create the full screen panel
      let panel = vscode.window.createWebviewPanel(
        "cann-assist.GUIView",
        "CANN-ASSIST",
        vscode.ViewColumn.One,
        {
          retainContextWhenHidden: true,
          enableScripts: true,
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
        vscode.commands.executeCommand("cann-assist.newSession");
        if (sessionId) {
          vscode.commands.executeCommand(
            "cann-assist.focusCANNASSISTSessionId",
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
          vscode.commands.executeCommand("cann-assist.focusCANNASSISTInput");
        },
        null,
        extensionContext.subscriptions,
      );

      vscode.commands.executeCommand("workbench.action.copyEditorToNewWindow");
      vscode.commands.executeCommand("workbench.action.closeAuxiliaryBar");
    },
    "cann-assist.openConfigPage": () => {
      vscode.commands.executeCommand("cann-assist.navigateTo", "/config", true);
    },
    "cann-assist.selectFilesAsContext": async (
      firstUri: vscode.Uri,
      uris: vscode.Uri[],
    ) => {
      if (uris === undefined) {
        throw new Error("No files were selected");
      }

      vscode.commands.executeCommand("cann-assist.GUIView.focus");

      for (const uri of uris) {
        // If it's a folder, add the entire folder contents recursively by using walkDir (to ignore ignored files)
        const isDirectory = await vscode.workspace.fs
          .stat(uri)
          ?.then((stat) => stat.type === vscode.FileType.Directory);
        if (isDirectory) {
          for await (const fileUri of walkDirAsync(uri.toString(), ide)) {
            addEntireFileToContext(
              vscode.Uri.parse(fileUri),
              sidebar.webviewProtocol,
            );
          }
        } else {
          addEntireFileToContext(uri, sidebar.webviewProtocol);
        }
      }
    },
    "cann-assist.logAutocompleteOutcome": (
      completionId: string,
      completionProvider: CompletionProvider,
    ) => {
      completionProvider.accept(completionId);
    },
    "cann-assist.toggleTabAutocompleteEnabled": () => {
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
    "cann-assist.openTabAutocompleteConfigMenu": async () => {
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

      quickPick.items = [
        {
          label: "$(question) Open help center",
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
        },
        {
          label: "$(gear) Configure autocomplete options",
        },
        {
          label: "$(feedback) Give feedback",
        },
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
        } else if (
          selectedOption === "$(gear) Configure autocomplete options"
        ) {
          ide.openFile(vscode.Uri.file(getConfigJsonPath()).toString());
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
        } else if (selectedOption === "$(feedback) Give feedback") {
          vscode.commands.executeCommand(
            "cann-assist.giveAutocompleteFeedback",
          );
        } else if (selectedOption === "$(comment) Open chat (Cmd+L)") {
          vscode.commands.executeCommand("cann-assist.focusCANNASSISTInput");
        } else if (
          selectedOption ===
          "$(screen-full) Open full screen chat (Cmd+K Cmd+M)"
        ) {
          vscode.commands.executeCommand("cann-assist.toggleFullScreen");
        } else if (selectedOption === "$(question) Open help center") {
          focusGUI();
          vscode.commands.executeCommand(
            "cann-assist.navigateTo",
            "/more",
            true,
          );
        }
        quickPick.dispose();
      });
      quickPick.show();
    },
    "cann-assist.giveAutocompleteFeedback": async () => {
      const feedback = await vscode.window.showInputBox({
        ignoreFocusOut: true,
        prompt:
          "Please share what went wrong with the last completion. The details of the completion as well as this message will be sent to the CANN-ASSIST team in order to improve.",
      });
      if (feedback) {
        const client = await continueServerClientPromise;
        const completionsPath = getDevDataFilePath(
          "autocomplete",
          LOCAL_DEV_DATA_VERSION,
        );

        const lastLines = await readLastLines.read(completionsPath, 2);
        client.sendFeedback(feedback, lastLines);
      }
    },
    "cann-assist.openMorePage": () => {
      vscode.commands.executeCommand("cann-assist.navigateTo", "/more", true);
    },
    "cann-assist.navigateTo": (path: string, toggle: boolean) => {
      sidebar.webviewProtocol?.request("navigateTo", { path, toggle });
      focusGUI();
    },
    "cann-assist.startLocalOllama": () => {
      startLocalOllama(ide);
    },
  };
};

const registerCopyBufferSpy = (
  context: vscode.ExtensionContext,
  core: Core,
) => {
  const typeDisposable = vscode.commands.registerCommand(
    "editor.action.clipboardCopyAction",
    async (arg) => doCopy(typeDisposable),
  );

  async function doCopy(typeDisposable: any) {
    typeDisposable.dispose(); // must dispose to avoid endless loops

    await vscode.commands.executeCommand("editor.action.clipboardCopyAction");

    const clipboardText = await vscode.env.clipboard.readText();

    if (clipboardText) {
      core.invoke("clipboardCache/add", {
        content: clipboardText,
      });
    }

    await context.workspaceState.update("cann-assist.copyBuffer", {
      text: clipboardText,
      copiedAt: new Date().toISOString(),
    });

    // re-register to continue intercepting copy commands
    typeDisposable = vscode.commands.registerCommand(
      "editor.action.clipboardCopyAction",
      async () => doCopy(typeDisposable),
    );
    context.subscriptions.push(typeDisposable);
  }

  context.subscriptions.push(typeDisposable);
};

export function registerAllCommands(
  context: vscode.ExtensionContext,
  ide: VsCodeIde,
  extensionContext: vscode.ExtensionContext,
  sidebar: ContinueGUIWebviewViewProvider,
  configHandler: ConfigHandler,
  verticalDiffManager: VerticalDiffManager,
  continueServerClientPromise: Promise<ContinueServerClient>,
  battery: Battery,
  quickEdit: QuickEdit,
  core: Core,
  editDecorationManager: EditDecorationManager,
) {
  registerCopyBufferSpy(context, core);

  for (const [command, callback] of Object.entries(
    getCommandsMap(
      ide,
      extensionContext,
      sidebar,
      configHandler,
      verticalDiffManager,
      continueServerClientPromise,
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

  // 打开编辑器文件
  async function openFileInEditor(
    uri: vscode.Uri,
  ): Promise<vscode.TextEditor | undefined> {
    await vscode.window.showTextDocument(uri);
    const editor = vscode.window.activeTextEditor;
    return editor;
  }

  // 代码检视
  vscode.commands.registerCommand(
    "cann-assist.codeReview",
    async (uri: vscode.Uri) => {
      try {
        if (!requireLogin()) {
          return;
        }

        let editor = vscode.window.activeTextEditor;
        await HandleModeSet.codeReview(uri, editor); // 代码检视

        const isFile = fs.statSync(uri.fsPath).isFile();
        const isEditorInvalid =
          !editor ||
          editor.document.uri.scheme !== "file" ||
          uri.fsPath !== editor.document.fileName;

        if (isFile && isEditorInvalid) {
          editor = await openFileInEditor(uri); // 打开编辑器
        }

        if (!isFile) {
          vscode.window.showWarningMessage("请打开具体代码文件");
        } else if (editor && reviewManager) {
          reviewManager.showReviewDisplay(editor, uri);
        } else {
          vscode.window.showErrorMessage("无法获取检视管理器");
        }
      } catch (err: any) {
        vscode.window.showErrorMessage(`代码检视失败: ${err.message}`);
        console.error("Review command error:", err);
      }
    },
  );

  // 显示检视意见
  vscode.commands.registerCommand(
    "cann-assist.showReviewComments",
    async (uri: vscode.Uri) => {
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
          editor = await openFileInEditor(uri); // 打开编辑器
        }

        if (!isFile) {
          vscode.window.showWarningMessage("请打开具体代码文件");
        } else if (editor && reviewManager) {
          reviewManager.showReviewDisplay(editor, uri); // 显示检视意见
        } else {
          vscode.window.showErrorMessage("无法获取检视管理器");
        }
      } catch (err: any) {
        vscode.window.showErrorMessage(`显示检视意见失败: ${err.message}`);
        console.error("Show Review Comment command error:", err);
      }
    },
  );

  // 文档生成
  vscode.commands.registerCommand(
    "cann-assist.docGenerate",
    async (uri: vscode.Uri) => {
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
  );

  vscode.commands.registerCommand(
    "OptixChat.Check",
    async (uri: vscode.Uri) => {
      try {
        // 1. 登录检查
        if (!requireLogin()) {
          return;
        }
        Telemetry.capture("createDocCheck", {}, true);
        // 2. 获取文件上下文信息
        const context = getFileContext(uri);
        // 3. 根据文件类型处理
        if (context.isFile) {
          // 3.1 计算行范围（如果有选中内容）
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
          // 文件夹处理逻辑 - 保留原来的文件夹处理函数
          handleFolderSelection(uri);
        }
      } catch (error: any) {
        vscode.window.showErrorMessage(`检查失败: ${error.message}`);
        console.error("Check command error:", error);
      }
    },
  );

  vscode.commands.registerCommand(
    "OptixChat.utWorkflow",
    async (uri: vscode.Uri) => {
      try {
        // 1. 登录检查
        if (!requireLogin()) {
          return;
        }
        Telemetry.capture("utWorkflow", {}, true);

        // 2. 获取文件上下文信息
        const context = getFileContext(uri);

        // 3. 根据文件类型处理
        if (context.isFile) {
          // 文件处理逻辑
          // 3.1 获取选中内容（如果有）
          const selectedContent = context.selectedContent || "";

          // 3.2 创建或更新面板
          PanelManager.getOrCreatePanel(
            "utWorkflow", // 面板标题
            2, // 视图类型
            "createTableIsShow", // 状态
            selectedContent, // 内容
          );

          vscode.window.showInformationMessage("UT工作流面板已打开");
        } else {
          // 文件夹处理逻辑 - 保留原来的文件夹处理函数
          filterSelectFolder(uri);
        }
      } catch (error: any) {
        vscode.window.showErrorMessage(`UT工作流打开失败: ${error.message}`);
        console.error("utWorkflow command error:", error);
      }
    },
  );

  // 注册获取会话信息的命令，供 claude-code-gui 使用
  vscode.commands.registerCommand("cann-assist.getSessionInfo", async () => {
    const { getControlPlaneSessionInfo } = await import(
      "./stubs/WorkOsAuthProvider"
    );
    const sessionInfo = await getControlPlaneSessionInfo(true, false);
    return sessionInfo;
  });

  // 注册获取登录信息的命令，从 SharedStateManager 获取
  vscode.commands.registerCommand("cann-assist.getLoginInfo", async () => {
    try {
      const { SharedStateManager } = await import("./claude/SharedStateManage");
      const stateManager = SharedStateManager.getInstance();
      return stateManager.getLoginInfo();
    } catch (e) {
      console.warn("[cann-assist.getLoginInfo] Failed to get login info:", e);
      return undefined;
    }
  });

  // 注册切换到 OpenCode 的命令
  vscode.commands.registerCommand("cann-assist.switchToOpenCode", async () => {
    // 切换到 Claude Code GUI
    vscode.commands.executeCommand(
      "setContext",
      "cann-assist.activeGUI",
      "claude-code",
    );
    vscode.commands.executeCommand("claude-code-gui.chatView.focus");
  });
}
