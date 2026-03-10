import { describe, it, expect, beforeEach, vi } from "vitest";
import { renderHook, act, waitFor } from "@testing-library/react";
import { useSaveConversation } from "../../webview/mutations/useConversationMutations";
import { useConversationStore } from "../../webview/stores/conversationStore";

// Mock localStorage
const localStorageMock = (() => {
    let store: Record<string, string> = {};
    return {
        getItem: vi.fn((key: string) => store[key] || null),
        setItem: vi.fn((key: string, value: string) => {
            store[key] = value;
        }),
        removeItem: vi.fn((key: string) => {
            delete store[key];
        }),
        clear: vi.fn(() => {
            store = {};
        }),
    };
})();

Object.defineProperty(globalThis, "localStorage", { value: localStorageMock });

describe("Simple Test", () => {
    beforeEach(() => {
        localStorageMock.clear();
        vi.clearAllMocks();
        useConversationStore.setState({
            conversations: [],
            currentConversation: null,
            isLoading: false,
            maxConversations: 100,
        });
    });

    it("should save a conversation", async () => {
        const { result } = renderHook(() => useSaveConversation());
        
        console.log("Before mutate");
        console.log("isPending:", result.current.isPending);
        console.log("isSuccess:", result.current.isSuccess);
        console.log("isError:", result.current.isError);

        act(() => {
            result.current.mutate({ messages: [{ id: "1", type: "user", content: "Hello" }], title: "Test Chat" });
        });

        console.log("After mutate");
        console.log("isPending:", result.current.isPending);
        console.log("isSuccess:", result.current.isSuccess);
        console.log("isError:", result.current.isError);

        try {
            await waitFor(() => {
                console.log("In waitFor");
                console.log("isPending:", result.current.isPending);
                console.log("isSuccess:", result.current.isSuccess);
                console.log("isError:", result.current.isError);
                expect(result.current.isSuccess).toBe(true);
            }, { timeout: 5000 });
        } catch (error) {
            console.log("Error in waitFor:", error);
            console.log("Final isPending:", result.current.isPending);
            console.log("Final isSuccess:", result.current.isSuccess);
            console.log("Final isError:", result.current.isError);
            throw error;
        }

        expect(result.current.data).toBeDefined();
        expect(useConversationStore.getState().conversations.length).toBe(1);
    });
});
