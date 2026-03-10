import { describe, it, expect } from "vitest";
import { AdaptiveCacheManager } from "../../extension/services/AdaptiveCacheManager";

describe("AdaptiveCacheManager", () => {
    it("should initialize with default configuration", () => {
        const cacheManager = new AdaptiveCacheManager();

        const stats = cacheManager.getStats();
        expect(stats.l1).toBeDefined();
        expect(stats.l2).toBeDefined();
        expect(stats.l3).toBeDefined();
    });

    it("should accept custom configuration", () => {
        const config = {
            l1Size: 200,
            l2Size: 100,
            l3Size: 20,
        };

        const cacheManager = new AdaptiveCacheManager(config);
        const managerConfig = cacheManager.getConfig();

        expect(managerConfig.l1Size).toBe(200);
        expect(managerConfig.l2Size).toBe(100);
        expect(managerConfig.l3Size).toBe(20);
    });

    it("should manage cache hierarchy", async () => {
        const cacheManager = new AdaptiveCacheManager({
            l1Size: 10,
            l2Size: 50,
            l3Size: 5,
        });

        const sessionId = "adaptive-test-1";
        const testData = { value: "test-data", timestamp: Date.now() };

        await cacheManager.set(sessionId, testData, "L1");
        const retrievedFromL1 = await cacheManager.get(sessionId, "L1");
        expect(retrievedFromL1).toEqual(testData);

        await cacheManager.set(sessionId, testData, "L2");
        const retrievedFromL2 = await cacheManager.get(sessionId, "L2");
        expect(retrievedFromL2).toEqual(testData);

        const compressedContext = {
            level: "summary",
            summary: "Test summary",
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 100,
        };
        await cacheManager.set(sessionId, compressedContext, "L3");
        const retrievedFromL3 = await cacheManager.get(sessionId, "L3");
        expect(retrievedFromL3).toEqual(compressedContext);
    });

    it("should provide cache statistics", () => {
        const cacheManager = new AdaptiveCacheManager();

        const stats = cacheManager.getStats();
        expect(stats.l1).toBeDefined();
        expect(stats.l2).toBeDefined();
        expect(stats.l3).toBeDefined();
        expect(stats.systemMemoryUsage).toBeGreaterThanOrEqual(0);
        expect(stats.systemMemoryUsage).toBeLessThanOrEqual(100);
    });

    it("should handle cache cleanup", async () => {
        const cacheManager = new AdaptiveCacheManager({
            l1Size: 5,
            l2Size: 50,
            l3Size: 3,
        });

        for (let i = 0; i < 10; i++) {
            await cacheManager.set(`session-${i}`, { data: `value-${i}` }, "L1");
        }

        const stats = cacheManager.getStats();
        expect(stats.l1.size).toBeLessThanOrEqual(5);
    });
});
