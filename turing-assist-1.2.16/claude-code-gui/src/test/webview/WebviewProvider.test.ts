import { describe, it, expect, beforeEach, vi } from "vitest";
import * as vscode from "vscode";
import { WebviewProvider } from "../../extension/webview/WebviewProvider";
import { PanelProvider } from "../../extension/webview/PanelProvider";

vi.mock("vscode", () => ({
    window: {
        createWebviewPanel: vi.fn(),
    },
    Uri: {
        joinPath: vi.fn(),
    },
}));

describe("WebviewProvider", () => {
    let webviewProvider: WebviewProvider;
    let mockExtensionUri: vscode.Uri;
    let mockContext: vscode.ExtensionContext;
    let mockPanelProvider: PanelProvider;

    beforeEach(() => {
        vi.clearAllMocks();

        mockExtensionUri = { fsPath: "/mock/extension" } as unknown as vscode.Uri;
        mockContext = {} as unknown as vscode.ExtensionContext;

        mockPanelProvider = {
            showInWebview: vi.fn(),
            closeMainPanel: vi.fn(),
            reinitializeWebview: vi.fn(),
        } as unknown as PanelProvider;

        webviewProvider = new WebviewProvider(mockExtensionUri, mockContext, mockPanelProvider);
    });

    describe("resolveWebviewView", () => {
        it("should configure webview and delegate to panel provider", () => {
            const mockWebviewView = {
                webview: {
                    options: null,
                },
                visible: true,
                onDidChangeVisibility: vi.fn(),
            } as unknown as vscode.WebviewView;

            webviewProvider.resolveWebviewView(mockWebviewView, {} as any, {} as any);

            expect(mockWebviewView.webview.options).toBeDefined();
            expect(mockPanelProvider.showInWebview).toHaveBeenCalled();
        });
    });

    describe("get webviewView", () => {
        it("should return current webview view", () => {
            const mockWebviewView = {} as unknown as vscode.WebviewView;
            // @ts-ignore - Access private property
            webviewProvider._webviewView = mockWebviewView;

            expect(webviewProvider.webviewView).toBe(mockWebviewView);
        });
    });
});
