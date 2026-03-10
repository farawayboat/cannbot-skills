import { describe, it, expect, vi } from "vitest";
import { renderHook, act, waitFor } from "@testing-library/react";
import { useMutation } from "../../webview/mutations/useMutation";

describe("Basic Mutation Test", () => {
    it("should execute a simple mutation", async () => {
        let mutationCalled = false;
        
        const { result } = renderHook(() => 
            useMutation({
                mutationFn: async () => {
                    mutationCalled = true;
                    return "test-id";
                },
                onSuccess: (data) => {
                    console.log("Mutation succeeded:", data);
                },
                onError: (error) => {
                    console.error("Mutation failed:", error);
                }
            })
        );
        
        console.log("Before mutate");
        console.log("isPending:", result.current.isPending);
        console.log("isSuccess:", result.current.isSuccess);
        console.log("isError:", result.current.isError);

        // Use mutateAsync which returns a Promise
        await act(async () => {
            await result.current.mutateAsync({});
        });

        console.log("After mutateAsync");
        console.log("isPending:", result.current.isPending);
        console.log("isSuccess:", result.current.isSuccess);
        console.log("isError:", result.current.isError);
        console.log("data:", result.current.data);

        expect(mutationCalled).toBe(true);
        expect(result.current.isSuccess).toBe(true);
        expect(result.current.data).toBe("test-id");
    });

    it("should handle mutation error", async () => {
        let mutationCalled = false;
        
        const { result } = renderHook(() => 
            useMutation({
                mutationFn: async () => {
                    mutationCalled = true;
                    throw new Error("Mutation failed");
                },
                onSuccess: (data) => {
                    console.log("Mutation succeeded:", data);
                },
                onError: (error) => {
                    console.error("Mutation failed:", error);
                }
            })
        );
        
        console.log("Before mutateAsync");

        // Use mutateAsync which returns a Promise
        let mutationError: Error | undefined;
        await act(async () => {
            try {
                await result.current.mutateAsync({});
            } catch (error) {
                mutationError = error as Error;
                console.log("Caught error:", error);
            }
        });

        // Check if error was caught
        expect(mutationError).toBeDefined();
        // Check if isError is true
        expect(result.current.isError).toBe(true);

        console.log("After mutateAsync");
        console.log("isPending:", result.current.isPending);
        console.log("isSuccess:", result.current.isSuccess);
        console.log("isError:", result.current.isError);
        console.log("error:", result.current.error);

        expect(mutationCalled).toBe(true);
        expect(result.current.error).toBeDefined();
    });
});
