import { ConfigHandler } from "core/config/ConfigHandler";
import * as vscode from "vscode";

import { getTheme } from "./util/getTheme";
import { getExtensionVersion } from "./util/util";
import { getExtensionUri, getNonce, getUniqueId } from "./util/vscode";
import { VsCodeWebviewProtocol } from "./webviewProtocol";

import type { FileEdit } from "core";

export class ContinueGUIWebviewViewProvider
  implements vscode.WebviewViewProvider
{
  public static readonly viewType = "cann-assist.GUIView";
  public webviewProtocol: VsCodeWebviewProtocol;

  public get isReady(): boolean {
    return !!this.webview;
  }

  private _webview?: vscode.Webview;
  private _webviewView?: vscode.WebviewView;

  resolveWebviewView(
    webviewView: vscode.WebviewView,
    _context: vscode.WebviewViewResolveContext,
    _token: vscode.CancellationToken,
  ): void | Thenable<void> {
    this._webviewView = webviewView;
    this._webview = webviewView.webview;
    this.webviewProtocol.webview = webviewView.webview;
    webviewView.webview.html = this.getSidebarContent(
      this.extensionContext,
      webviewView,
    );
  }

  get isVisible() {
    return this._webviewView?.visible;
  }

  get webview() {
    return this._webview;
  }

  public resetWebviewProtocolWebview(): void {
    if (this._webview) {
      this.webviewProtocol.webview = this._webview;
    } else {
      console.warn("no webview found during reset");
    }
  }

  sendMainUserInput(input: string) {
    this.webview?.postMessage({
      type: "userInput",
      input,
    });
  }

  constructor(
    private readonly configHandlerPromise: Promise<ConfigHandler>,
    private readonly windowId: string,
    private readonly extensionContext: vscode.ExtensionContext,
  ) {
    this.webviewProtocol = new VsCodeWebviewProtocol(
      (async () => {
        const configHandler = await this.configHandlerPromise;
        return configHandler.reloadConfig();
      }).bind(this),
    );
  }

  getSidebarContent(
    context: vscode.ExtensionContext | undefined,
    panel: vscode.WebviewPanel | vscode.WebviewView,
    page: string | undefined = undefined,
    edits: FileEdit[] | undefined = undefined,
    isFullScreen = false,
  ): string {
    const extensionUri = getExtensionUri();
    let scriptUri: string;
    let styleMainUri: string;
    const vscMediaUrl: string = panel.webview
      .asWebviewUri(vscode.Uri.joinPath(extensionUri, "gui"))
      .toString();

    const inDevelopmentMode =
      context?.extensionMode === vscode.ExtensionMode.Development;
    if (!inDevelopmentMode) {
      scriptUri = panel.webview
        .asWebviewUri(vscode.Uri.joinPath(extensionUri, "gui/assets/index.js"))
        .toString();
      styleMainUri = panel.webview
        .asWebviewUri(vscode.Uri.joinPath(extensionUri, "gui/assets/index.css"))
        .toString();
    } else {
      scriptUri = "http://localhost:5173/src/main.tsx";
      styleMainUri = "http://localhost:5173/src/index.css";
    }

    panel.webview.options = {
      enableScripts: true,
      localResourceRoots: [
        vscode.Uri.joinPath(extensionUri, "gui"),
        vscode.Uri.joinPath(extensionUri, "assets"),
        vscode.Uri.joinPath(extensionUri, "media"),
      ],
      enableCommandUris: true,
      portMapping: [
        {
          webviewPort: 65433,
          extensionHostPort: 65433,
        },
      ],
    };

    const nonce = getNonce();

    const currentTheme = getTheme();
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (
        e.affectsConfiguration("workbench.colorTheme") ||
        e.affectsConfiguration("window.autoDetectColorScheme") ||
        e.affectsConfiguration("window.autoDetectHighContrast") ||
        e.affectsConfiguration("workbench.preferredDarkColorTheme") ||
        e.affectsConfiguration("workbench.preferredLightColorTheme") ||
        e.affectsConfiguration("workbench.preferredHighContrastColorTheme") ||
        e.affectsConfiguration("workbench.preferredHighContrastLightColorTheme")
      ) {
        // Send new theme to GUI to update embedded Monaco themes
        this.webviewProtocol?.request("setTheme", { theme: getTheme() });
      }
    });

    this.webviewProtocol.webview = panel.webview;

    return `<!DOCTYPE html>
    <html lang="en">
      <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <script>const vscode = acquireVsCodeApi();</script>
        <link href="${styleMainUri}" rel="stylesheet">

        <title>CANN-ASSIST</title>
        <style>
          :root {
            --skel-bg: #181818;
            --skel-bg-2: #212121;
            --skel-bg-3: #282828;
            --skel-border: #2e2e2e;
            --skel-accent: rgba(251, 146, 60, 0.2);
          }
          
          #root { min-height: 100vh; }
          
          .skel-wrap {
            position: fixed;
            inset: 0;
            z-index: 9999;
            display: flex;
            flex-direction: column;
            background: var(--skel-bg);
            transition: opacity 0.3s ease-out;
          }
          .skel-wrap.hidden { opacity: 0; pointer-events: none; }
          
          .skel-header {
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 12px 16px;
            border-bottom: 1px solid var(--skel-border);
          }
          .skel-header-icon { width: 24px; height: 24px; background: linear-gradient(90deg, var(--skel-bg-3) 25%, var(--skel-bg-2) 50%, var(--skel-bg-3) 75%); background-size: 200% 100%; animation: skel-shimmer 1.5s infinite; border-radius: 6px; }
          .skel-header-title { width: 100px; height: 16px; background: linear-gradient(90deg, var(--skel-bg-3) 25%, var(--skel-bg-2) 50%, var(--skel-bg-3) 75%); background-size: 200% 100%; animation: skel-shimmer 1.5s infinite; border-radius: 4px; }
          .skel-header-spacer { flex: 1; }
          .skel-modes { display: flex; align-items: center; gap: 4px; }
          .skel-pill { padding: 4px 12px; border-radius: 9999px; }
          .skel-pill.active { background: rgba(251, 146, 60, 0.15); }
          .skel-pill.inactive { background: transparent; }
          .skel-pill-label { height: 12px; border-radius: 2px; }
          .skel-pill-label.active { background: transparent; }
          .skel-pill-label.inactive { background: linear-gradient(90deg, var(--skel-bg-3) 25%, var(--skel-bg-2) 50%, var(--skel-bg-3) 75%); background-size: 200% 100%; animation: skel-shimmer 1.5s infinite; }
          
          .skel-content { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 32px; }
          .skel-welcome-icon { width: 64px; height: 64px; margin-bottom: 16px; background: linear-gradient(90deg, var(--skel-accent) 25%, rgba(251, 146, 60, 0.15) 50%, var(--skel-accent) 75%); background-size: 200% 100%; animation: skel-shimmer 1.5s infinite; border-radius: 16px; }
          .skel-welcome-title { width: 200px; height: 24px; margin-bottom: 12px; background: linear-gradient(90deg, var(--skel-bg-3) 25%, var(--skel-bg-2) 50%, var(--skel-bg-3) 75%); background-size: 200% 100%; animation: skel-shimmer 1.5s infinite; border-radius: 4px; }
          .skel-welcome-text { width: 280px; height: 14px; margin-bottom: 8px; background: linear-gradient(90deg, var(--skel-bg-3) 25%, var(--skel-bg-2) 50%, var(--skel-bg-3) 75%); background-size: 200% 100%; animation: skel-shimmer 1.5s infinite; border-radius: 4px; }
          
          .skel-input { border-top: 1px solid var(--skel-border); padding: 12px; }
          .skel-input-box { display: flex; align-items: center; gap: 8px; background: var(--skel-bg-2); border-radius: 12px; padding: 12px; }
          .skel-input-icon { width: 20px; height: 20px; background: linear-gradient(90deg, var(--skel-bg-3) 25%, var(--skel-bg-2) 50%, var(--skel-bg-3) 75%); background-size: 200% 100%; animation: skel-shimmer 1.5s infinite; border-radius: 4px; }
          .skel-input-field { flex: 1; height: 16px; background: linear-gradient(90deg, var(--skel-bg-3) 25%, var(--skel-bg-2) 50%, var(--skel-bg-3) 75%); background-size: 200% 100%; animation: skel-shimmer 1.5s infinite; border-radius: 4px; }
          .skel-send { width: 32px; height: 32px; background: linear-gradient(90deg, var(--skel-accent) 25%, rgba(251, 146, 60, 0.15) 50%, var(--skel-accent) 75%); background-size: 200% 100%; animation: skel-shimmer 1.5s infinite; border-radius: 8px; }
          
          .skel-loader { position: fixed; bottom: 100px; left: 50%; transform: translateX(-50%); display: flex; align-items: center; gap: 8px; padding: 8px 16px; background: var(--skel-bg-2); border-radius: 20px; border: 1px solid var(--skel-border); font-size: 12px; color: rgba(255,255,255,0.6); }
          .skel-spinner { width: 14px; height: 14px; border: 2px solid var(--skel-border); border-top-color: rgba(255,255,255,0.6); border-radius: 50%; animation: skel-spin 0.8s linear infinite; }
          
          @keyframes skel-shimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
          @keyframes skel-spin { to { transform: rotate(360deg); } }
        </style>
      </head>
      <body>
        <div id="skel" class="skel-wrap">
          <div class="skel-header">
            <div class="skel-header-icon"></div>
            <div class="skel-header-title"></div>
            <div class="skel-header-spacer"></div>
            <div class="skel-modes">
              <div class="skel-pill active"><div class="skel-pill-label active" style="width:28px"></div></div>
              <div class="skel-pill inactive"><div class="skel-pill-label inactive" style="width:50px"></div></div>
              <div class="skel-pill inactive"><div class="skel-pill-label inactive" style="width:56px"></div></div>
            </div>
          </div>
          <div class="skel-content">
            <div class="skel-welcome-icon"></div>
            <div class="skel-welcome-title"></div>
            <div class="skel-welcome-text"></div>
            <div class="skel-welcome-text" style="width:220px"></div>
          </div>
          <div class="skel-input">
            <div class="skel-input-box">
              <div class="skel-input-icon"></div>
              <div class="skel-input-field"></div>
              <div class="skel-send"></div>
            </div>
          </div>
          <div class="skel-loader"><div class="skel-spinner"></div><span>Loading...</span></div>
        </div>
        <div id="root"></div>

        ${
          inDevelopmentMode
            ? `<script type="module">
          import RefreshRuntime from "http://localhost:5173/@react-refresh"
          RefreshRuntime.injectIntoGlobalHook(window)
          window.$RefreshReg$ = () => {}
          window.$RefreshSig$ = () => (type) => type
          window.__vite_plugin_react_preamble_installed__ = true
          </script>`
            : ""
        }

        <script type="module" nonce="${nonce}" src="${scriptUri}"></script>

        <script>localStorage.setItem("ide", '"vscode"')</script>
        <script>localStorage.setItem("extensionVersion", '"${getExtensionVersion()}"')</script>
        <script>window.windowId = "${this.windowId}"</script>
        <script>window.vscMachineId = "${getUniqueId()}"</script>
        <script>window.vscMediaUrl = "${vscMediaUrl}"</script>
        <script>window.ide = "vscode"</script>
        <script>window.fullColorTheme = ${JSON.stringify(currentTheme)}</script>
        <script>window.colorThemeName = "dark-plus"</script>
        <script>window.workspacePaths = ${JSON.stringify(
          vscode.workspace.workspaceFolders?.map((folder) =>
            folder.uri.toString(),
          ) || [],
        )}</script>
        <script>window.isFullScreen = ${isFullScreen}</script>

        <script nonce="${nonce}">
          // 后备方案：5秒后自动隐藏骨架屏
          setTimeout(function() {
            var skel = document.getElementById('skel');
            if (skel && !skel.classList.contains('hidden')) {
              skel.classList.add('hidden');
              setTimeout(function() { skel.remove(); }, 300);
            }
          }, 5000);
        </script>

        ${
          edits
            ? `<script>window.edits = ${JSON.stringify(edits)}</script>`
            : ""
        }
        ${page ? `<script>window.location.pathname = "${page}"</script>` : ""}
      </body>
    </html>`;
  }
}
