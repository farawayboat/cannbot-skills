import { describe, it, expect, beforeEach, vi, afterEach } from "vitest";
import { renderHook, act, waitFor } from "@testing-library/react";
import { useFileMention } from "../../webview/hooks/useFileMention";

describe("useFileMention", () => {
    const mockOnInsertText = vi.fn();
    const mockPostMessage = vi.fn();

    beforeEach(() => {
        vi.clearAllMocks();
        localStorage.clear();
        window.postMessage = mockPostMessage;
        (window as any).acquireVsCodeApi = vi.fn(() => ({
            postMessage: mockPostMessage,
            getState: vi.fn(),
            setState: vi.fn(),
        }));
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    describe("@ trigger detection", () => {
        it("should detect @ trigger when focused", async () => {
            const { result } = renderHook(() => useFileMention("@", mockOnInsertText));
            expect(result.current.isActive).toBe(false);
            
            act(() => { result.current.handleFocus(); });
            
            await waitFor(() => {
                expect(result.current.isActive).toBe(true);
            });
        });

        it("should extract search query after @", async () => {
            const { result } = renderHook(() => useFileMention("@src", mockOnInsertText));
            act(() => { result.current.handleFocus(); });
            
            await waitFor(() => {
                expect(result.current.isActive).toBe(true);
            });
            expect(result.current.query).toBe("src");
        });

        it("should not activate without @ symbol", () => {
            const { result } = renderHook(() => useFileMention("hello", mockOnInsertText));
            expect(result.current.isActive).toBe(false);
        });
    });

    describe("file selection", () => {
        it("should call onInsertText when file is selected", async () => {
            const mockFile = { path: "src/App.tsx", name: "App.tsx", type: "file" as const };
            const { result } = renderHook(() => useFileMention("@", mockOnInsertText));
            
            act(() => { result.current.handleFocus(); });
            await waitFor(() => { expect(result.current.isActive).toBe(true); });

            act(() => { result.current.selectFile(mockFile); });
            expect(mockOnInsertText).toHaveBeenCalledWith("@src/App.tsx ");
        });

        it("should close dropdown after content change", async () => {
            const { result, rerender } = renderHook(
                ({ content }) => useFileMention(content, mockOnInsertText),
                { initialProps: { content: "@file" } }
            );
            
            act(() => { result.current.handleFocus(); });
            await waitFor(() => { expect(result.current.isActive).toBe(true); });

            rerender({ content: "@src/utils.ts " });
            await waitFor(() => { expect(result.current.isActive).toBe(false); });
        });
    });

    describe("close functionality", () => {
        it("should reset state when content changes to remove @", async () => {
            const { result, rerender } = renderHook(
                ({ content }) => useFileMention(content, mockOnInsertText),
                { initialProps: { content: "@test" } }
            );
            
            act(() => { result.current.handleFocus(); });
            await waitFor(() => { expect(result.current.isActive).toBe(true); });

            rerender({ content: "test" });
            await waitFor(() => { expect(result.current.isActive).toBe(false); });
        });
    });

    describe("message handling", () => {
        it("should handle fileMentionResponse messages", async () => {
            const mockFiles = [{ path: "src/App.tsx", name: "App.tsx", type: "file" as const }];
            const { result } = renderHook(() => useFileMention("@", mockOnInsertText));
            
            act(() => { result.current.handleFocus(); });
            await waitFor(() => { expect(result.current.isActive).toBe(true); });

            act(() => {
                window.dispatchEvent(new MessageEvent("message", {
                    data: { type: "fileMentionResponse", files: mockFiles }
                }));
            });

            expect(result.current.files).toEqual(mockFiles);
        });
    });

    describe("re-trigger after close", () => {
        it("should allow re-triggering @ after content change", async () => {
            const { result, rerender } = renderHook(
                ({ content }) => useFileMention(content, mockOnInsertText),
                { initialProps: { content: "some text " } }
            );
            
            act(() => { result.current.handleFocus(); });
            expect(result.current.isActive).toBe(false);
            
            rerender({ content: "some text @" });
            await waitFor(() => { expect(result.current.isActive).toBe(true); });
        });
    });
});
