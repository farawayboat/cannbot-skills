import { describe, it, expect } from "vitest";
import * as constants from "../../webview/utils/constants";

describe("webview utils constants", () => {
    it("should export constants", () => {
        expect(constants).toBeDefined();
    });
});
