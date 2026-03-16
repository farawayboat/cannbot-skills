import { describe, it, expect } from "vitest";
import { ContextCompressor, CompressedContext } from "../../extension/services/ContextCompressor";

describe("ContextCompressor", () => {
    it("should return full context for small conversations", () => {
        const compressor = new ContextCompressor({
            maxFullMessages: 3,
            maxSummaryMessages: 10,
            maxContextTokens: 1000,
        });

        const messages = [
            { type: "userInput", data: "Hello" },
            { type: "output", text: "Hi there!" },
        ];
        const tokenCount = 50;

        const result = compressor.compress(messages, tokenCount);

        expect(result.level).toBe("full");
        expect(result.messages).toEqual(messages);
        expect(result.tokenCount).toBe(tokenCount);
    });

    it("should return summary for medium conversations", () => {
        const compressor = new ContextCompressor({
            maxFullMessages: 2,
            maxSummaryMessages: 10,
            maxContextTokens: 1000,
        });

        const messages = Array(5)
            .fill(null)
            .map((_, i) => ({
                type: i % 2 === 0 ? "userInput" : "output",
                data: i % 2 === 0 ? `User message ${i}` : undefined,
                text: i % 2 === 1 ? `Assistant response ${i}` : undefined,
            }));
        const tokenCount = 500;

        const result = compressor.compress(messages, tokenCount);

        expect(result.level).toBe("summary");
        expect(result.summary).toBeDefined();
        expect(result.tokenCount).toBeGreaterThan(0);
    });

    it("should return key info only for large conversations", () => {
        const compressor = new ContextCompressor({
            maxFullMessages: 2,
            maxSummaryMessages: 5,
            maxContextTokens: 1000,
        });

        const messages = Array(10)
            .fill(null)
            .map((_, i) => ({
                type: i % 2 === 0 ? "userInput" : "output",
                data: i % 2 === 0 ? `User message ${i}` : undefined,
                text: i % 2 === 1 ? `Assistant response ${i}` : undefined,
            }));
        const tokenCount = 2000;

        const result = compressor.compress(messages, tokenCount);

        expect(result.level).toBe("keyinfo");
        expect(result.keyInfo).toBeDefined();
    });

    it("should handle empty conversations", () => {
        const compressor = new ContextCompressor();
        const messages: any[] = [];
        const tokenCount = 0;

        const result = compressor.compress(messages, tokenCount);

        expect(result.level).toBe("full");
        expect(result.messages).toEqual([]);
        expect(result.tokenCount).toBe(0);
    });
});
