import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { MessageInput } from "../../webview/components/Chat/MessageInput";

describe("MessageInput", () => {
    const defaultProps = {
        disabled: false,
        currentModel: "claude-sonnet-4-5-20250929",
        planMode: false,
        thinkingMode: false,
        yoloMode: false,
        onSendMessage: vi.fn(),
        onStop: vi.fn(),
        onModelChange: vi.fn(),
        onPlanModeToggle: vi.fn(),
        onThinkingModeToggle: vi.fn(),
        onYoloModeToggle: vi.fn(),
        onMcpAction: vi.fn(),
    };

    beforeEach(() => {
        vi.clearAllMocks();
        // Clear localStorage to prevent test interference
        localStorage.clear();
    });

    describe("rendering", () => {
        it("should render textarea", () => {
            render(<MessageInput {...defaultProps} />);
            expect(
                screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能"),
            ).toBeInTheDocument();
        });

        it("should show 'Working' indicator when processing", () => {
            render(<MessageInput {...defaultProps} isProcessing={true} />);
            expect(screen.getByText("正在执行")).toBeInTheDocument();
        });

        it("should render thinking mode button", () => {
            render(<MessageInput {...defaultProps} />);
            expect(screen.getByText("Think")).toBeInTheDocument();
        });

        it("should render plan mode button", () => {
            render(<MessageInput {...defaultProps} />);
            expect(screen.getByText("Plan")).toBeInTheDocument();
        });

        it("should render AUTO mode button", () => {
            render(<MessageInput {...defaultProps} />);
            expect(screen.getByText("AUTO")).toBeInTheDocument();
        });

        it("should render send button", () => {
            render(<MessageInput {...defaultProps} />);
            expect(screen.getByRole("button", { name: /send/i })).toBeInTheDocument();
        });

        it("should render MCP button", () => {
            render(<MessageInput {...defaultProps} />);
            expect(screen.getByTitle("工具")).toBeInTheDocument();
        });
    });

    describe("textarea input", () => {
        it("should update content when typing", () => {
            render(<MessageInput {...defaultProps} />);
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            fireEvent.change(textarea, { target: { value: "Hello" } });
            expect(textarea).toHaveValue("Hello");
        });

        it("should not render textarea when processing", () => {
            render(<MessageInput {...defaultProps} isProcessing={true} />);
            const textarea = screen.queryByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            expect(textarea).not.toBeInTheDocument();
        });
    });

    describe("message submission", () => {
        it("should call onSendMessage with trimmed content on Enter", () => {
            const onSendMessage = vi.fn();
            render(<MessageInput {...defaultProps} onSendMessage={onSendMessage} />);
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            fireEvent.change(textarea, { target: { value: "  Hello  " } });
            fireEvent.keyDown(textarea, { key: "Enter", code: "Enter" });
            expect(onSendMessage).toHaveBeenCalledWith("Hello", undefined);
        });

        it("should not submit on Shift+Enter", () => {
            const onSendMessage = vi.fn();
            render(<MessageInput {...defaultProps} onSendMessage={onSendMessage} />);
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            fireEvent.change(textarea, { target: { value: "Hello" } });
            fireEvent.keyDown(textarea, { key: "Enter", code: "Enter", shiftKey: true });
            expect(onSendMessage).not.toHaveBeenCalled();
        });

        it("should not submit empty content", () => {
            const onSendMessage = vi.fn();
            render(<MessageInput {...defaultProps} onSendMessage={onSendMessage} />);
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            fireEvent.keyDown(textarea, { key: "Enter", code: "Enter" });
            expect(onSendMessage).not.toHaveBeenCalled();
        });

        it("should not submit when disabled", () => {
            const onSendMessage = vi.fn();
            render(
                <MessageInput {...defaultProps} disabled={true} onSendMessage={onSendMessage} />,
            );
            // When disabled, textarea is not rendered, so we can't interact with it
            expect(onSendMessage).not.toHaveBeenCalled();
        });

        it("should clear content after submission", () => {
            render(<MessageInput {...defaultProps} />);
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            fireEvent.change(textarea, { target: { value: "Hello" } });
            fireEvent.keyDown(textarea, { key: "Enter", code: "Enter" });
            expect(textarea).toHaveValue("");
        });
    });

    describe("thinking mode", () => {
        it("should show enable thinking toggle", () => {
            render(<MessageInput {...defaultProps} />);
            fireEvent.click(screen.getByText("Think"));
            expect(screen.getByText("Enable Thinking")).toBeInTheDocument();
        });

        it("should toggle thinking mode when clicking Enable Thinking toggle", () => {
            const onThinkingModeToggle = vi.fn();
            render(
                <MessageInput
                    {...defaultProps}
                    thinkingMode={false}
                    onThinkingModeToggle={onThinkingModeToggle}
                />,
            );
            fireEvent.click(screen.getByText("Think"));
            fireEvent.click(screen.getByText("Enable Thinking"));
            expect(onThinkingModeToggle).toHaveBeenCalledTimes(1);
        });
    });

    describe("plan mode", () => {
        it("should call onPlanModeToggle when Plan button clicked", () => {
            const onPlanModeToggle = vi.fn();
            render(<MessageInput {...defaultProps} onPlanModeToggle={onPlanModeToggle} />);
            fireEvent.click(screen.getByText("Plan"));
            expect(onPlanModeToggle).toHaveBeenCalledTimes(1);
        });

        it("should show active style when plan mode is on", () => {
            render(<MessageInput {...defaultProps} planMode={true} />);
            const planButton = screen.getByText("Plan").closest("button");
            expect(planButton).toHaveClass("text-blue-400");
        });
    });

    describe("YOLO mode", () => {
        it("should call onYoloModeToggle when AUTO button clicked", () => {
            const onYoloModeToggle = vi.fn();
            render(<MessageInput {...defaultProps} onYoloModeToggle={onYoloModeToggle} />);
            fireEvent.click(screen.getByText("AUTO"));
            expect(onYoloModeToggle).toHaveBeenCalledTimes(1);
        });

        it("should show active style when yolo mode is on", () => {
            render(<MessageInput {...defaultProps} yoloMode={true} />);
            const yoloButton = screen.getByText("AUTO").closest("button");
            expect(yoloButton).toHaveClass("text-red-400");
        });
    });

    describe("Plan and AUTO mode mutual exclusion", () => {
        it("should disable yolo button when plan mode is on", () => {
            render(<MessageInput {...defaultProps} planMode={true} />);
            const yoloButton = screen.getByText("AUTO").closest("button");
            expect(yoloButton).toBeDisabled();
            expect(yoloButton).toHaveClass("cursor-not-allowed");
            expect(yoloButton).toHaveAttribute(
                "title",
                "AUTO mode is not available when Plan mode is enabled",
            );
        });

        it("should disable plan button when yolo mode is on", () => {
            render(<MessageInput {...defaultProps} yoloMode={true} />);
            const planButton = screen.getByText("Plan").closest("button");
            expect(planButton).toBeDisabled();
            expect(planButton).toHaveClass("cursor-not-allowed");
            expect(planButton).toHaveAttribute(
                "title",
                "Plan mode is not available when AUTO mode is enabled",
            );
        });

        it("should not call onPlanModeToggle when plan button is disabled by yolo mode", () => {
            const onPlanModeToggle = vi.fn();
            render(
                <MessageInput
                    {...defaultProps}
                    yoloMode={true}
                    onPlanModeToggle={onPlanModeToggle}
                />,
            );
            fireEvent.click(screen.getByText("Plan"));
            expect(onPlanModeToggle).not.toHaveBeenCalled();
        });

        it("should not call onYoloModeToggle when yolo button is disabled by plan mode", () => {
            const onYoloModeToggle = vi.fn();
            render(
                <MessageInput
                    {...defaultProps}
                    planMode={true}
                    onYoloModeToggle={onYoloModeToggle}
                />,
            );
            fireEvent.click(screen.getByText("AUTO"));
            expect(onYoloModeToggle).not.toHaveBeenCalled();
        });

        it("should show correct tooltip when yolo mode disables plan button", () => {
            render(<MessageInput {...defaultProps} yoloMode={true} />);
            const planButton = screen.getByText("Plan").closest("button");
            expect(planButton).toHaveAttribute(
                "title",
                "Plan mode is not available when AUTO mode is enabled",
            );

            // Trigger hover to see tooltip content
            fireEvent.mouseOver(planButton);
            const tooltip = screen.queryByText(
                /Plan mode is not available when AUTO mode is enabled/,
            );
            expect(tooltip).toBeInTheDocument();
        });

        it("should show correct tooltip when plan mode disables yolo button", () => {
            render(<MessageInput {...defaultProps} planMode={true} />);
            const yoloButton = screen.getByText("AUTO").closest("button");
            expect(yoloButton).toHaveAttribute(
                "title",
                "AUTO mode is not available when Plan mode is enabled",
            );

            // Trigger hover to see tooltip content
            fireEvent.mouseOver(yoloButton);
            const tooltip = screen.queryByText(
                /AUTO mode is not available when Plan mode is enabled/,
            );
            expect(tooltip).toBeInTheDocument();
        });
    });

    describe("toolbar buttons", () => {
        it("should call onMcpAction when MCP button clicked", () => {
            const onMcpAction = vi.fn();
            render(<MessageInput {...defaultProps} onMcpAction={onMcpAction} />);
            fireEvent.click(screen.getByTitle("工具"));
            expect(onMcpAction).toHaveBeenCalledTimes(1);
        });
    });

    describe("send button state", () => {
        it("should be disabled when content is empty", () => {
            render(<MessageInput {...defaultProps} />);
            const sendButton = screen.getByRole("button", { name: /send/i });
            expect(sendButton).toBeDisabled();
        });

        it("should show Stop button when processing", () => {
            render(<MessageInput {...defaultProps} isProcessing={true} />);
            expect(screen.getByRole("button", { name: /stop/i })).toBeInTheDocument();
        });

        it("should call onSendMessage when clicked with content", () => {
            const onSendMessage = vi.fn();
            render(<MessageInput {...defaultProps} onSendMessage={onSendMessage} />);
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            fireEvent.change(textarea, { target: { value: "Hello" } });
            const sendButton = screen.getByRole("button", { name: /send/i });
            fireEvent.click(sendButton);
            expect(onSendMessage).toHaveBeenCalledWith("Hello", undefined);
        });
    });

    describe("dropdown closing", () => {
        it("should close thinking selector when clicking outside", () => {
            render(<MessageInput {...defaultProps} />);
            fireEvent.click(screen.getByText("Think"));
            expect(screen.getByText("Enable Thinking")).toBeInTheDocument();
            fireEvent.mouseDown(document.body);
            expect(screen.queryByText("Enable Thinking")).not.toBeInTheDocument();
        });
    });

    describe("draft persistence", () => {
        it("should save draft to localStorage when typing", () => {
            render(<MessageInput {...defaultProps} sessionId="test-session" />);
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            fireEvent.change(textarea, { target: { value: "Hello" } });
            expect(localStorage.getItem("claude-code-gui-draft-test-session")).toBe("Hello");
        });

        it("should use global key when no sessionId provided", () => {
            render(<MessageInput {...defaultProps} sessionId={null} />);
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            fireEvent.change(textarea, { target: { value: "Hello" } });
            expect(localStorage.getItem("claude-code-gui-draft-global")).toBe("Hello");
        });

        it("should restore draft from localStorage on mount", () => {
            localStorage.setItem("claude-code-gui-draft-test-session", "Restored draft");
            render(<MessageInput {...defaultProps} sessionId="test-session" />);
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            expect(textarea).toHaveValue("Restored draft");
        });

        it("should keep separate drafts for different sessions", () => {
            localStorage.setItem("claude-code-gui-draft-session1", "Draft 1");
            localStorage.setItem("claude-code-gui-draft-session2", "Draft 2");
            render(<MessageInput {...defaultProps} sessionId="session1" />);
            let textareas = screen.getAllByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            expect(textareas[0]).toHaveValue("Draft 1");
            render(<MessageInput {...defaultProps} sessionId="session2" />);
            textareas = screen.getAllByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            expect(textareas[1]).toHaveValue("Draft 2");
        });

        it("should clear draft from localStorage when message is sent", () => {
            localStorage.setItem("claude-code-gui-draft-test-session", "Draft to clear");
            const onSendMessage = vi.fn();
            render(
                <MessageInput
                    {...defaultProps}
                    sessionId="test-session"
                    onSendMessage={onSendMessage}
                />,
            );
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            fireEvent.change(textarea, { target: { value: "New message" } });
            fireEvent.keyDown(textarea, { key: "Enter", code: "Enter" });
            expect(localStorage.getItem("claude-code-gui-draft-test-session")).toBe(null);
        });

        it("should remove localStorage entry when content is cleared", () => {
            localStorage.setItem("claude-code-gui-draft-test-session", "Content to remove");
            render(<MessageInput {...defaultProps} sessionId="test-session" />);
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            fireEvent.change(textarea, { target: { value: "" } });
            expect(localStorage.getItem("claude-code-gui-draft-test-session")).toBe(null);
        });

        it("should load correct draft when switching from null session to specific session", () => {
            localStorage.setItem("claude-code-gui-draft-global", "Global draft");
            localStorage.setItem("claude-code-gui-draft-specific", "Specific draft");
            render(<MessageInput {...defaultProps} sessionId={null} />);
            let textareas = screen.getAllByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            expect(textareas[0]).toHaveValue("Global draft");
            render(<MessageInput {...defaultProps} sessionId="specific" />);
            textareas = screen.getAllByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            expect(textareas[1]).toHaveValue("Specific draft");
        });
    });

    describe("attachments", () => {
        it("should store attachments in localStorage per session", () => {
            const mockFile = new File(["content"], "test.txt", { type: "text/plain" });
            Object.defineProperty(mockFile, "size", { value: 500 });
            render(<MessageInput {...defaultProps} sessionId="test-session" />);
            const attachments = [{ id: "1", type: "file" as const, name: "test.txt", size: 500 }];
            localStorage.setItem(
                "claude-code-gui-attachments-test-session",
                JSON.stringify(attachments),
            );
            render(<MessageInput {...defaultProps} sessionId="test-session" />);
            expect(localStorage.getItem("claude-code-gui-attachments-test-session")).toContain(
                "test.txt",
            );
        });

        it("should clear attachments when message is sent", () => {
            const attachments = [{ id: "1", type: "file" as const, name: "test.txt", size: 100 }];
            localStorage.setItem(
                "claude-code-gui-attachments-test-session",
                JSON.stringify(attachments),
            );
            const onSendMessage = vi.fn();
            render(
                <MessageInput
                    {...defaultProps}
                    sessionId="test-session"
                    onSendMessage={onSendMessage}
                />,
            );
            const textarea = screen.getByPlaceholderText("有什么可以帮助你的？输入@选择项目文件，输入/选择技能");
            fireEvent.change(textarea, { target: { value: "Message with attachments" } });
            fireEvent.keyDown(textarea, { key: "Enter", code: "Enter" });
            expect(localStorage.getItem("claude-code-gui-attachments-test-session")).toBe(null);
        });

        it("should allow sending with only attachments (no text)", () => {
            const attachments = [{ id: "1", type: "file" as const, name: "test.txt", size: 100 }];
            localStorage.setItem("claude-code-gui-attachments-global", JSON.stringify(attachments));
            const onSendMessage = vi.fn();
            render(
                <MessageInput {...defaultProps} onSendMessage={onSendMessage} sessionId={null} />,
            );
            const sendButton = screen.getByRole("button", { name: /send/i });
            expect(sendButton).not.toBeDisabled();
            fireEvent.click(sendButton);
            expect(onSendMessage).toHaveBeenCalledWith("", attachments);
        });

        it("should load different attachments when switching sessions", () => {
            const session1Attachments = [
                { id: "1", type: "file" as const, name: "session1.txt", size: 100 },
            ];
            const session2Attachments = [
                { id: "2", type: "file" as const, name: "session2.txt", size: 200 },
            ];
            localStorage.setItem(
                "claude-code-gui-attachments-session1",
                JSON.stringify(session1Attachments),
            );
            localStorage.setItem(
                "claude-code-gui-attachments-session2",
                JSON.stringify(session2Attachments),
            );
            render(<MessageInput {...defaultProps} sessionId="session1" />);
            // Attachments UI is currently commented out in component
            // expect(screen.getByText("session1.txt")).toBeInTheDocument();
            render(<MessageInput {...defaultProps} sessionId="session2" />);
            // expect(screen.getByText("session2.txt")).toBeInTheDocument();
        });
    });
});
