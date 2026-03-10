import { describe, it, expect } from "vitest";
import { FILE_LIMITS, MESSAGE_LIMITS, HISTORY_LIMITS } from "../../shared/constants/limits";

describe("limits constants", () => {
    it("should export FILE_LIMITS", () => {
        expect(FILE_LIMITS).toBeDefined();
        expect(typeof FILE_LIMITS).toBe("object");
        expect(FILE_LIMITS.MAX_ATTACHMENT_SIZE).toBe(10 * 1024 * 1024);
    });

    it("should export MESSAGE_LIMITS", () => {
        expect(MESSAGE_LIMITS).toBeDefined();
        expect(typeof MESSAGE_LIMITS).toBe("object");
        expect(MESSAGE_LIMITS.MAX_LENGTH).toBe(100000);
    });

    it("should export HISTORY_LIMITS", () => {
        expect(HISTORY_LIMITS).toBeDefined();
        expect(typeof HISTORY_LIMITS).toBe("object");
        expect(HISTORY_LIMITS.MAX_CONVERSATIONS).toBe(1000);
    });
});
