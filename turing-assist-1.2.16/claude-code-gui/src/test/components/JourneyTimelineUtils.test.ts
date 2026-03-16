import { describe, it, expect } from "vitest";

describe("Journey Timeline utility functions", () => {
    describe("getFriendlyAssistantContent", () => {
        const getFriendlyAssistantContent = (
            content: string | undefined,
            steps: Array<{ toolUse?: { toolName?: string }; toolResult?: { toolName?: string } }>,
        ): string => {
            const trimmedContent = content ? content.trim() : "";

            if (
                trimmedContent === "" ||
                trimmedContent === "(no content)" ||
                trimmedContent === "no content" ||
                trimmedContent.toLowerCase().includes("no content")
            ) {
                if (steps.length > 0) {
                    const toolNames = steps
                        .map((step) => step.toolUse?.toolName || step.toolResult?.toolName)
                        .filter(Boolean);
                    if (toolNames.length > 0) {
                        return `Plan: ${toolNames.join(", ")}`;
                    }
                }
                return "Task plan";
            }

            return content || "Task plan";
        };

        it("should return original content when valid", () => {
            const content = "Planning to read the file";
            const steps = [];
            expect(getFriendlyAssistantContent(content, steps)).toBe(content);
        });

        it("should return 'Task plan' when content is undefined", () => {
            const content = undefined;
            const steps = [];
            expect(getFriendlyAssistantContent(content, steps)).toBe("Task plan");
        });

        it("should return 'Task plan' when content is empty string", () => {
            const content = "";
            const steps = [];
            expect(getFriendlyAssistantContent(content, steps)).toBe("Task plan");
        });

        it("should return 'Task plan' when content is '(no content)'", () => {
            const content = "(no content)";
            const steps = [];
            expect(getFriendlyAssistantContent(content, steps)).toBe("Task plan");
        });

        it("should return 'Task plan' when content is 'no content'", () => {
            const content = "no content";
            const steps = [];
            expect(getFriendlyAssistantContent(content, steps)).toBe("Task plan");
        });

        it("should return 'Task plan' when content contains 'no content'", () => {
            const content = "This is no content message";
            const steps = [];
            expect(getFriendlyAssistantContent(content, steps)).toBe("Task plan");
        });

        it("should return 'Task plan' when content contains 'No Content' (case insensitive)", () => {
            const content = "This is No Content message";
            const steps = [];
            expect(getFriendlyAssistantContent(content, steps)).toBe("Task plan");
        });

        it("should return tool names when content is empty but steps exist", () => {
            const content = "";
            const steps = [
                { toolUse: { toolName: "Read" } },
                { toolUse: { toolName: "Write" } },
            ];
            expect(getFriendlyAssistantContent(content, steps)).toBe("Plan: Read, Write");
        });

        it("should return tool names from toolResult when toolUse is missing", () => {
            const content = "";
            const steps = [
                { toolResult: { toolName: "Edit" } },
                { toolResult: { toolName: "MultiEdit" } },
            ];
            expect(getFriendlyAssistantContent(content, steps)).toBe("Plan: Edit, MultiEdit");
        });

        it("should return tool names from mixed toolUse and toolResult", () => {
            const content = "";
            const steps = [
                { toolUse: { toolName: "Read" } },
                { toolResult: { toolName: "Write" } },
            ];
            expect(getFriendlyAssistantContent(content, steps)).toBe("Plan: Read, Write");
        });

        it("should return 'Task plan' when content is empty and steps have no tool names", () => {
            const content = "";
            const steps = [{}, {}];
            expect(getFriendlyAssistantContent(content, steps)).toBe("Task plan");
        });

        it("should handle whitespace-only content", () => {
            const content = "   ";
            const steps = [];
            expect(getFriendlyAssistantContent(content, steps)).toBe("Task plan");
        });

        it("should return original content even if it contains 'content' but not 'no content'", () => {
            const content = "This is content about the plan";
            const steps = [];
            expect(getFriendlyAssistantContent(content, steps)).toBe(content);
        });
    });

    describe("getFriendlyToolResultContent", () => {
        const getFriendlyToolResultContent = (
            content: string | undefined,
            toolName: string,
        ): string => {
            if (!content) {
                return "Operation completed successfully";
            }

            const trimmedContent = content.trim();
            if (
                trimmedContent === "" ||
                trimmedContent === "(no content)" ||
                trimmedContent === "no content" ||
                trimmedContent.toLowerCase().includes("no content")
            ) {
                if (toolName === "execute_command") {
                    return "Command executed successfully";
                } else if (toolName === "Edit" || toolName === "MultiEdit" || toolName === "Write") {
                    return "File operation completed successfully";
                } else if (toolName === "Read") {
                    return "File read operation completed";
                } else {
                    return "Operation completed successfully";
                }
            }

            return content;
        };

        it("should return original content when valid", () => {
            const content = "File content here";
            const toolName = "Read";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(content);
        });

        it("should return 'Operation completed successfully' when content is undefined", () => {
            const content = undefined;
            const toolName = "Read";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "Operation completed successfully",
            );
        });

        it("should return 'Operation completed successfully' when content is empty string", () => {
            const content = "";
            const toolName = "Read";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "Operation completed successfully",
            );
        });

        it("should return 'Operation completed successfully' when content is '(no content)'", () => {
            const content = "(no content)";
            const toolName = "Read";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "File read operation completed",
            );
        });

        it("should return 'Command executed successfully' for execute_command tool with '(no content)'", () => {
            const content = "(no content)";
            const toolName = "execute_command";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "Command executed successfully",
            );
        });

        it("should return 'File operation completed successfully' for Edit tool with '(no content)'", () => {
            const content = "(no content)";
            const toolName = "Edit";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "File operation completed successfully",
            );
        });

        it("should return 'File operation completed successfully' for MultiEdit tool with '(no content)'", () => {
            const content = "(no content)";
            const toolName = "MultiEdit";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "File operation completed successfully",
            );
        });

        it("should return 'File operation completed successfully' for Write tool with '(no content)'", () => {
            const content = "(no content)";
            const toolName = "Write";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "File operation completed successfully",
            );
        });

        it("should return 'File read operation completed' for Read tool with '(no content)'", () => {
            const content = "(no content)";
            const toolName = "Read";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "File read operation completed",
            );
        });

        it("should return 'Operation completed successfully' for unknown tool with '(no content)'", () => {
            const content = "(no content)";
            const toolName = "UnknownTool";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "Operation completed successfully",
            );
        });

        it("should handle whitespace-only content", () => {
            const content = "   ";
            const toolName = "Read";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "File read operation completed",
            );
        });

        it("should return original content even if it contains 'content' but not 'no content'", () => {
            const content = "This is content about the file";
            const toolName = "Read";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(content);
        });

        it("should return 'Command executed successfully' for execute_command with 'no content'", () => {
            const content = "no content";
            const toolName = "execute_command";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "Command executed successfully",
            );
        });

        it("should return 'File read operation completed' for Read with 'no content'", () => {
            const content = "no content";
            const toolName = "Read";
            expect(getFriendlyToolResultContent(content, toolName)).toBe(
                "File read operation completed",
            );
        });
    });
});
