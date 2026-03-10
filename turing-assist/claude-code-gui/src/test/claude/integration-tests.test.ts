import { describe, it, expect } from "vitest";
import { SessionStateManager } from "../../extension/services/SessionStateManager";
import { L1MemoryCache } from "../../extension/services/cache/L1MemoryCache";
import { L2DiskCache } from "../../extension/services/cache/L2DiskCache";
import { L3SummaryCache } from "../../extension/services/cache/L3SummaryCache";
import { ContextCompressor } from "../../extension/services/ContextCompressor";

describe("Integration Tests", () => {
    it("should demonstrate end-to-end caching workflow", () => {
        const sessionManager = new SessionStateManager();
        const l1Cache = new L1MemoryCache(100);
        const l2Cache = new L2DiskCache("/tmp/test-cache", 50);
        const l3Cache = new L3SummaryCache(10);
        const compressor = new ContextCompressor();

        const sessionId = "integration-test-1";
        const processInstanceId = "process-1";
        sessionManager.registerSession(sessionId, processInstanceId);

        const testData = { value: "test-data", timestamp: Date.now() };
        l1Cache.set(sessionId, testData);

        const retrievedFromL1 = l1Cache.get(sessionId);
        expect(retrievedFromL1).toEqual(testData);

        const messages = [
            { type: "userInput", data: "Test message" },
            { type: "output", text: "Test response" },
        ];
        const compressedContext = compressor.compress(messages, 100);
        l3Cache.storeCompressedContext(sessionId, compressedContext);

        const retrievedFromL3 = l3Cache.getCompressedContext(sessionId);
        expect(retrievedFromL3).toBeDefined();
        expect(retrievedFromL3!.tokenCount).toBe(100);

        const sessionState = sessionManager.getSessionState(sessionId);
        expect(sessionState).not.toBeNull();
        expect(sessionState!.sessionId).toBe(sessionId);
        expect(sessionState!.processInstanceId).toBe(processInstanceId);
    });

    it("should handle cache hierarchy properly", () => {
        const l1Cache = new L1MemoryCache(10);
        const l3Cache = new L3SummaryCache(5);

        for (let i = 0; i < 15; i++) {
            l1Cache.set(`session-${i}`, { data: `value-${i}` });
        }

        const l1Stats = l1Cache.getStats();
        expect(l1Stats.size).toBeLessThanOrEqual(10);

        const compressor = new ContextCompressor();
        const messages = [{ type: "userInput", data: "Test" }];
        const compressedContext = compressor.compress(messages, 50);

        for (let i = 0; i < 8; i++) {
            l3Cache.storeCompressedContext(`session-${i}`, compressedContext);
        }

        const l3Stats = l3Cache.getStats();
        expect(l3Stats.size).toBeLessThanOrEqual(5);
    });
});
