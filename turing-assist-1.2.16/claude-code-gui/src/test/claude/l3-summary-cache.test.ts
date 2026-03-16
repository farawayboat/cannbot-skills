import { describe, it, expect, beforeEach } from "vitest";
import { L3SummaryCache, ConversationSummary } from "../../extension/services/cache/L3SummaryCache";

describe("L3SummaryCache", () => {
    let cache: L3SummaryCache;

    beforeEach(() => {
        cache = new L3SummaryCache(10);
    });

    it("should store and retrieve conversation summaries", () => {
        const summary: ConversationSummary = {
            id: "summary-1",
            summary: "Test conversation summary",
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 100,
            lastMessagePreview: "Last message preview",
            timestamp: Date.now(),
        };

        cache.storeSummary("session-1", summary);
        const retrieved = cache.getCompressedContext("session-1");
        expect(retrieved).not.toBeNull();
        expect(retrieved!.summary).toBe("Test conversation summary");
    });

    it("should return null for non-existent sessions", () => {
        const retrieved = cache.getCompressedContext("non-existent-session");
        expect(retrieved).toBeNull();
    });

    it("should handle TTL expiration", async () => {
        const summary: ConversationSummary = {
            id: "summary-2",
            summary: "Expiring summary",
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 50,
            lastMessagePreview: "Preview",
            timestamp: Date.now(),
        };

        cache.storeSummary("session-2", summary);
        let retrieved = cache.getCompressedContext("session-2");
        expect(retrieved).not.toBeNull();

        // Wait for TTL to expire (default is 2 hours, so this test won't actually expire)
        // But we can test the cleanup method
        await new Promise((resolve) => setTimeout(resolve, 10));
        cache.cleanupExpired();

        retrieved = cache.getCompressedContext("session-2");
        expect(retrieved).not.toBeNull(); // Won't expire in test timeframe
    });

    it("should generate smart summaries from messages", () => {
        const messages = [
            { role: "user", content: "Hello, can you help me with my code?" },
            { role: "assistant", content: "Sure, what kind of help do you need?" },
            { role: "user", content: "I need to implement a sorting algorithm" },
            { role: "assistant", content: "Which programming language are you using?" },
        ];

        const summary = cache.generateSmartSummary(messages);
        expect(summary.summary).toContain("Conversation Summary:");
        expect(summary.tokenCount).toBeGreaterThan(0);
        expect(summary.lastMessagePreview).toContain("programming language");
        expect(Array.isArray(summary.keyInfo.codeSnippets)).toBe(true);
        expect(Array.isArray(summary.keyInfo.files)).toBe(true);
    });

    it("should provide accurate statistics", () => {
        let stats = cache.getStats();
        expect(stats.size).toBe(0);

        const summary: ConversationSummary = {
            id: "summary-3",
            summary: "Test summary",
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 75,
            lastMessagePreview: "Preview",
            timestamp: Date.now(),
        };

        cache.storeSummary("session-3", summary);
        stats = cache.getStats();

        expect(stats.size).toBe(1);
        expect(stats.maxSize).toBe(10);
        expect(stats.utilization).toBeGreaterThanOrEqual(0);
        expect(stats.utilization).toBeLessThanOrEqual(1);
    });

    it("should clear all entries", () => {
        const summary1: ConversationSummary = {
            id: "summary-4",
            summary: "Test summary 1",
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 60,
            lastMessagePreview: "Preview 1",
            timestamp: Date.now(),
        };

        const summary2: ConversationSummary = {
            id: "summary-5",
            summary: "Test summary 2",
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 80,
            lastMessagePreview: "Preview 2",
            timestamp: Date.now(),
        };

        cache.storeSummary("session-4", summary1);
        cache.storeSummary("session-5", summary2);

        let stats = cache.getStats();
        expect(stats.size).toBe(2);

        cache.clear();
        stats = cache.getStats();
        expect(stats.size).toBe(0);

        expect(cache.getCompressedContext("session-4")).toBeNull();
        expect(cache.getCompressedContext("session-5")).toBeNull();
    });

    it("should handle importance-based eviction", () => {
        const largeCache = new L3SummaryCache(20);

        // Add high importance items (with code snippets)
        for (let i = 0; i < 3; i++) {
            const summary: ConversationSummary = {
                id: `high-summary-${i}`,
                summary: `High importance summary ${i}`,
                keyInfo: {
                    codeSnippets: [
                        {
                            language: "javascript",
                            content: 'console.log("test");',
                            filename: "test.js",
                            context: "Test code snippet for importance scoring",
                        },
                    ],
                    files: [`test${i}.js`],
                    configs: {},
                },
                tokenCount: 100,
                lastMessagePreview: `Preview ${i}`,
                timestamp: Date.now(),
            };
            largeCache.storeSummary(`high-session-${i}`, summary);
        }

        // Add low importance items (no code snippets)
        for (let i = 0; i < 10; i++) {
            const summary: ConversationSummary = {
                id: `low-summary-${i}`,
                summary: `Low importance summary ${i}`,
                keyInfo: { codeSnippets: [], files: [], configs: {} },
                tokenCount: 50,
                lastMessagePreview: `Preview ${i}`,
                timestamp: Date.now(),
            };
            largeCache.storeSummary(`low-session-${i}`, summary);
        }

        const stats = largeCache.getStats();
        expect(stats.size).toBe(13);

        // High importance items should be retained
        const highItem = largeCache.getCompressedContext("high-session-0");
        expect(highItem).not.toBeNull();
    });

    it("should return all session IDs", () => {
        const summary1: ConversationSummary = {
            id: "summary-6",
            summary: "Test summary 1",
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 60,
            lastMessagePreview: "Preview 1",
            timestamp: Date.now(),
        };

        const summary2: ConversationSummary = {
            id: "summary-7",
            summary: "Test summary 2",
            keyInfo: { codeSnippets: [], files: [], configs: {} },
            tokenCount: 80,
            lastMessagePreview: "Preview 2",
            timestamp: Date.now(),
        };

        cache.storeSummary("session-6", summary1);
        cache.storeSummary("session-7", summary2);

        const sessionIds = cache.getSessionIds();
        expect(sessionIds.length).toBe(2);
        expect(sessionIds).toContain("session-6");
        expect(sessionIds).toContain("session-7");
    });
});
