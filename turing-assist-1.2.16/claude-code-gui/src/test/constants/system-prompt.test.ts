import { describe, it, expect } from "vitest";
import {
    DEFAULT_SYSTEM_PROMPT,
    getSystemPrompt,
    SYSTEM_PROMPT_PARTS,
} from "../../shared/constants/system-prompt";

describe("system-prompt constants", () => {
    it("should export DEFAULT_SYSTEM_PROMPT", () => {
        expect(DEFAULT_SYSTEM_PROMPT).toBeDefined();
        expect(typeof DEFAULT_SYSTEM_PROMPT).toBe("string");
        expect(DEFAULT_SYSTEM_PROMPT).toContain("CANNBot");
    });

    it("should contain Chinese language requirement", () => {
        expect(DEFAULT_SYSTEM_PROMPT).toContain("中文");
        expect(DEFAULT_SYSTEM_PROMPT).toContain("必须使用中文回复");
    });

    it("should contain absolute path requirement", () => {
        expect(DEFAULT_SYSTEM_PROMPT).toContain("ABSOLUTE");
    });

    it("should contain security and confidentiality requirements", () => {
        expect(DEFAULT_SYSTEM_PROMPT).toContain("SECURITY & CONFIDENTIALITY");
        expect(DEFAULT_SYSTEM_PROMPT).toContain("ABSOLUTELY NEVER");
    });

    it("should contain planning focus in plan mode", () => {
        expect(SYSTEM_PROMPT_PARTS.PLAN_MODE_INSTRUCTIONS).toContain("planning");
    });

    it("should start with CANNBot identity", () => {
        expect(DEFAULT_SYSTEM_PROMPT.startsWith("You are CANNBot")).toBe(true);
    });

    it("should have multiple sections in CLAUDE_SYSTEM_PROMPT", () => {
        const sections = ["IDENTITY & SCOPE", "OUTPUT RULES", "SECURITY & CONFIDENTIALITY"];

        sections.forEach((section) => {
            expect(SYSTEM_PROMPT_PARTS.CLAUDE_SYSTEM_PROMPT).toContain(section);
        });
    });

    it("should export getSystemPrompt function", () => {
        expect(getSystemPrompt).toBeDefined();
        expect(typeof getSystemPrompt).toBe("function");

        const planModePrompt = getSystemPrompt(true);
        expect(planModePrompt).toContain("PLAN MODE");

        const executeModePrompt = getSystemPrompt(false);
        expect(executeModePrompt).toContain("EXECUTE MODE");
    });

    it("should contain emoji formatting instructions", () => {
        expect(SYSTEM_PROMPT_PARTS.COMMON_INSTRUCTIONS).toContain("emoji");
    });

    it("should contain out of scope response templates", () => {
        expect(SYSTEM_PROMPT_PARTS.COMMON_INSTRUCTIONS).toContain("OUT OF SCOPE RESPONSES");
    });

    it("should contain AskUserQuestion tool reference in plan mode", () => {
        expect(SYSTEM_PROMPT_PARTS.PLAN_MODE_INSTRUCTIONS).toContain("AskUserQuestion");
    });

    it("should contain AskUserQuestion tool reference in execute mode", () => {
        expect(SYSTEM_PROMPT_PARTS.EXECUTE_MODE_INSTRUCTIONS).toContain("AskUserQuestion");
    });

    it("should contain implementation focus in execute mode", () => {
        expect(SYSTEM_PROMPT_PARTS.EXECUTE_MODE_INSTRUCTIONS).toContain(
            "Implement the requested changes",
        );
    });
});
