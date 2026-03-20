import * as vscode from "vscode";

/**
 * Generates the HTML content for the webview
 * This loads the React application bundle
 */
export function getHtml(
    webview: vscode.Webview,
    extensionUri: vscode.Uri,
    targetMode?: "claude" | "opencode",
): string {
    const scriptUri = webview.asWebviewUri(
        vscode.Uri.joinPath(extensionUri, "dist", "webview", "main.js"),
    );

    const styleUri = webview.asWebviewUri(
        vscode.Uri.joinPath(extensionUri, "dist", "webview", "main.css"),
    );

    const nonce = getNonce();

    return `<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src ${webview.cspSource} 'unsafe-inline'; script-src 'nonce-${nonce}' 'wasm-unsafe-eval'; img-src ${webview.cspSource} https: data:; font-src ${webview.cspSource};">
    <link href="${styleUri}" rel="stylesheet">
    <title>Claude Code GUI</title>
    <style>
        :root {
            --bg-primary: #181818;
            --bg-secondary: #212121;
            --bg-tertiary: #282828;
            --border-color: #2e2e2e;
            --text-primary: #ffffff;
            --text-muted: #afafaf;
            --accent-orange: rgba(251, 146, 60, 0.2);
            --accent-orange-border: rgba(251, 146, 60, 0.3);
        }

        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            margin: 0;
            padding: 0;
            overflow: hidden;
            background-color: var(--bg-primary);
            color: var(--text-primary);
            font-family: var(--vscode-font-family, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif);
            font-size: var(--vscode-font-size, 13px);
        }

        #root {
            width: 100vw;
            height: 100vh;
            display: flex;
            flex-direction: column;
        }

        /* Skeleton Loading Screen */
        .skeleton-loading {
            display: flex;
            flex-direction: column;
            height: 100vh;
            background-color: var(--bg-primary);
            opacity: 1;
            transition: opacity 0.3s ease-out;
        }

        .skeleton-loading.fade-out {
            opacity: 0;
        }

        /* Header Skeleton */
        .skeleton-header {
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 12px;
            border-bottom: 1px solid var(--border-color);
        }

        .skeleton-header-icon {
            width: 24px;
            height: 24px;
            background: linear-gradient(90deg, var(--bg-tertiary) 25%, var(--bg-secondary) 50%, var(--bg-tertiary) 75%);
            background-size: 200% 100%;
            animation: shimmer 1.5s infinite;
            border-radius: 4px;
        }

        .skeleton-header-title {
            height: 16px;
            width: 120px;
            background: linear-gradient(90deg, var(--bg-tertiary) 25%, var(--bg-secondary) 50%, var(--bg-tertiary) 75%);
            background-size: 200% 100%;
            animation: shimmer 1.5s infinite;
            border-radius: 4px;
        }

        .skeleton-header-spacer {
            flex: 1;
        }

        .skeleton-modes {
            display: flex;
            align-items: center;
            gap: 4px;
        }

        .skeleton-pill {
            padding: 4px 12px;
            border-radius: 9999px;
        }

        .skeleton-pill.active {
            background: rgba(251, 146, 60, 0.15);
        }

        .skeleton-pill.inactive {
            background: transparent;
        }

        .skeleton-pill-label {
            height: 12px;
            border-radius: 2px;
        }

        .skeleton-pill-label.active {
            background: transparent;
        }

        .skeleton-pill-label.inactive {
            background: linear-gradient(90deg, var(--bg-tertiary) 25%, var(--bg-secondary) 50%, var(--bg-tertiary) 75%);
            background-size: 200% 100%;
            animation: shimmer 1.5s infinite;
        }

        /* Chat Area Skeleton */
        .skeleton-chat {
            flex: 1;
            overflow: hidden;
            padding: 16px;
        }

        .skeleton-message {
            display: flex;
            gap: 12px;
            padding: 16px;
            animation: fadeIn 0.3s ease-out;
        }

        .skeleton-message.user {
            flex-direction: row-reverse;
        }

        .skeleton-avatar {
            width: 32px;
            height: 32px;
            border-radius: 50%;
            background: linear-gradient(90deg, var(--bg-tertiary) 25%, var(--bg-secondary) 50%, var(--bg-tertiary) 75%);
            background-size: 200% 100%;
            animation: shimmer 1.5s infinite;
            flex-shrink: 0;
        }

        .skeleton-avatar.user {
            background: linear-gradient(90deg, var(--accent-orange) 25%, rgba(251, 146, 60, 0.15) 50%, var(--accent-orange) 75%);
            background-size: 200% 100%;
        }

        .skeleton-message-content {
            flex: 1;
            max-width: 70%;
        }

        .skeleton-message-line {
            height: 12px;
            background: linear-gradient(90deg, var(--bg-tertiary) 25%, var(--bg-secondary) 50%, var(--bg-tertiary) 75%);
            background-size: 200% 100%;
            animation: shimmer 1.5s infinite;
            border-radius: 6px;
            margin-bottom: 8px;
        }

        .skeleton-message-line:last-child {
            margin-bottom: 0;
        }

        .skeleton-message-line.short {
            width: 60%;
        }

        .skeleton-message-line.medium {
            width: 80%;
        }

        /* Input Area Skeleton */
        .skeleton-input {
            border-top: 1px solid var(--border-color);
            padding: 12px;
        }

        .skeleton-input-box {
            display: flex;
            align-items: center;
            gap: 8px;
            background: var(--bg-secondary);
            border-radius: 12px;
            padding: 12px;
        }

        .skeleton-input-icon {
            width: 24px;
            height: 24px;
            background: linear-gradient(90deg, var(--bg-tertiary) 25%, var(--bg-secondary) 50%, var(--bg-tertiary) 75%);
            background-size: 200% 100%;
            animation: shimmer 1.5s infinite;
            border-radius: 4px;
        }

        .skeleton-input-field {
            flex: 1;
            height: 16px;
            background: linear-gradient(90deg, var(--bg-tertiary) 25%, var(--bg-secondary) 50%, var(--bg-tertiary) 75%);
            background-size: 200% 100%;
            animation: shimmer 1.5s infinite;
            border-radius: 4px;
        }

        .skeleton-send-btn {
            width: 32px;
            height: 32px;
            background: linear-gradient(90deg, var(--accent-orange) 25%, rgba(251, 146, 60, 0.15) 50%, var(--accent-orange) 75%);
            background-size: 200% 100%;
            animation: shimmer 1.5s infinite;
            border-radius: 8px;
        }

        .skeleton-input-toolbar {
            display: flex;
            align-items: center;
            gap: 8px;
            margin-top: 8px;
            padding: 0 4px;
        }

        .skeleton-toolbar-icon {
            width: 24px;
            height: 24px;
            background: linear-gradient(90deg, var(--bg-tertiary) 25%, var(--bg-secondary) 50%, var(--bg-tertiary) 75%);
            background-size: 200% 100%;
            animation: shimmer 1.5s infinite;
            border-radius: 4px;
        }

        /* Animations */
        @keyframes shimmer {
            0% {
                background-position: 200% 0;
            }
            100% {
                background-position: -200% 0;
            }
        }

        @keyframes fadeIn {
            from {
                opacity: 0;
                transform: translateY(8px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        @keyframes spin {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
        }

        /* Loading indicator for delayed loads */
        .loading-indicator {
            position: fixed;
            bottom: 80px;
            left: 50%;
            transform: translateX(-50%);
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 8px 16px;
            background: var(--bg-secondary);
            border-radius: 20px;
            border: 1px solid var(--border-color);
            font-size: 12px;
            color: var(--text-muted);
        }

        .loading-spinner {
            width: 14px;
            height: 14px;
            border: 2px solid var(--border-color);
            border-top: 2px solid var(--text-muted);
            border-radius: 50%;
            animation: spin 0.8s linear infinite;
        }

        /* Scrollbar styling */
        ::-webkit-scrollbar {
            width: 10px;
            height: 10px;
        }

        ::-webkit-scrollbar-track {
            background: var(--bg-secondary);
        }

        ::-webkit-scrollbar-thumb {
            background: var(--bg-tertiary);
            border-radius: 5px;
        }

        ::-webkit-scrollbar-thumb:hover {
            background: var(--border-color);
        }
    </style>
</head>
<body>
    <div id="root">
        <div class="skeleton-loading" id="skeleton">
            <div class="skeleton-header">
                <div class="skeleton-header-icon"></div>
                <div class="skeleton-header-title"></div>
                <div class="skeleton-header-spacer"></div>
                <div class="skeleton-modes">
                    <div class="skeleton-pill inactive"><div class="skeleton-pill-label inactive" style="width:28px"></div></div>
                    <div class="skeleton-pill inactive"><div class="skeleton-pill-label inactive" style="width:50px"></div></div>
                    <div class="skeleton-pill active"><div class="skeleton-pill-label active" style="width:56px"></div></div>
                </div>
            </div>
            <div class="skeleton-chat">
                <div class="skeleton-message user" style="animation-delay: 0s;">
                    <div class="skeleton-avatar user"></div>
                    <div class="skeleton-message-content">
                        <div class="skeleton-message-line medium"></div>
                        <div class="skeleton-message-line short"></div>
                    </div>
                </div>
                <div class="skeleton-message" style="animation-delay: 0.1s;">
                    <div class="skeleton-avatar"></div>
                    <div class="skeleton-message-content">
                        <div class="skeleton-message-line"></div>
                        <div class="skeleton-message-line medium"></div>
                        <div class="skeleton-message-line short"></div>
                    </div>
                </div>
                <div class="skeleton-message user" style="animation-delay: 0.2s;">
                    <div class="skeleton-avatar user"></div>
                    <div class="skeleton-message-content">
                        <div class="skeleton-message-line short"></div>
                    </div>
                </div>
            </div>
            <div class="skeleton-input">
                <div class="skeleton-input-box">
                    <div class="skeleton-input-icon"></div>
                    <div class="skeleton-input-field"></div>
                    <div class="skeleton-send-btn"></div>
                </div>
                <div class="skeleton-input-toolbar">
                    <div class="skeleton-toolbar-icon"></div>
                    <div class="skeleton-toolbar-icon"></div>
                    <div class="skeleton-toolbar-icon"></div>
                </div>
            </div>
            <div class="loading-indicator" id="loadingIndicator">
                <div class="loading-spinner"></div>
                <span>Loading...</span>
            </div>
        </div>
    </div>
    <script nonce="${nonce}">
        // 骨架屏消失由 React 应用控制 (main.tsx)
        // 这里设置一个超时作为后备方案，防止 React 初始化失败导致骨架屏永久显示
        window.skeletonTimeout = setTimeout(function() {
            var skeleton = document.getElementById('skeleton');
            if (skeleton && !skeleton.classList.contains('fade-out')) {
                console.log('[Skeleton] Timeout reached, hiding skeleton');
                skeleton.classList.add('fade-out');
                setTimeout(function() {
                    skeleton.style.display = 'none';
                }, 300);
            }
        }, 5000);
        
        // 注入目标模式（用于视图切换时确定初始模式）
        ${targetMode ? `window.__TARGET_MODE__ = "${targetMode}";` : ""}
    </script>
    <script nonce="${nonce}" src="${scriptUri}"></script>
</body>
</html>`;
}

function getNonce(): string {
    let text = "";
    const possible = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    for (let i = 0; i < 32; i++) {
        text += possible.charAt(Math.floor(Math.random() * possible.length));
    }
    return text;
}
