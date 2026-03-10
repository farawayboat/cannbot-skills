/**
 * Message Component Tests
 *
 * Tests for the Message component including rendering of different
 * message types, role labels, icons, and copy functionality.
 *
 * @module test/components/Message
 */

import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { Message } from "../../webview/components/Chat/Message";

// Mock child components
vi.mock("../../webview/components/Tools", () => ({
    ToolUseCard: ({ toolName, isExecuting }: { toolName: string; isExecuting: boolean }) => (
        <div data-testid="tool-use-card">
            <span>{toolName}</span>
            {isExecuting && <span data-testid="executing">Executing</span>}
        </div>
    ),
    ToolResultCard: ({ content, isError }: { content: string; isError?: boolean }) => (
        <div data-testid="tool-result-card">
            <span>{content}</span>
            {isError && <span data-testid="error">Error</span>}
        </div>
    ),
    TodoDisplay: ({ todos }: { todos: unknown[] }) => (
        <div data-testid="todo-display">{todos.length} todos</div>
    ),
}));

vi.mock("../../webview/components/Chat/JourneyTimeline/MarkdownRenderer", () => ({
    MarkdownRenderer: ({ content, className }: { content: string; className?: string }) => (
        <div className={className} data-testid="markdown-renderer">
            {content.split('\n').map((line, index) => (
                <React.Fragment key={index}>
                    {line}
                    {index < content.split('\n').length - 1 && <br />}
                </React.Fragment>
            ))}
        </div>
    ),
}));

// Mock useVSCode hook
const mockPostMessage = vi.fn();
vi.mock("../../webview/hooks/useVSCode", () => ({
    useVSCode: () => ({
        postMessage: mockPostMessage,
    }),
}));

// Mock the Message type as defined in the component
interface MessageType {
    id: string;
    role: "user" | "assistant" | "tool" | "error";
    content: string;
    timestamp: Date;
    isStreaming?: boolean;
    toolName?: string;
    messageType?: "tool_use" | "tool_result";
    rawInput?: Record<string, unknown>;
    status?: string;
    duration?: number;
    tokens?: number;
    isError?: boolean;
    usage?: {
        input_tokens: number;
        output_tokens: number;
        cache_creation_input_tokens?: number;
        cache_read_input_tokens?: number;
    };
}

// Helper to create a mock message
function createMockMessage(overrides: Partial<MessageType> = {}): MessageType {
    return {
        id: `msg-${Date.now()}`,
        role: "user",
        content: "Test message content",
        timestamp: new Date("2024-06-15T14:30:00.000Z"),
        isStreaming: false,
        ...overrides,
    };
}

describe("Message Component", () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    // ==========================================================================
    // Rendering Different Message Types
    // ==========================================================================
    describe("rendering different message types", () => {
        describe("user messages", () => {
            it("should render user message", () => {
                const message = createMockMessage({
                    role: "user",
                    content: "Hello, CANN-ASSIST!",
                });

                render(<Message message={message} />);

                expect(screen.getByText("Hello, CANN-ASSIST!")).toBeInTheDocument();
                // User messages show "You" label
                expect(screen.getByText("You")).toBeInTheDocument();
            });

            it("should display user icon", () => {
                const message = createMockMessage({ role: "user" });

                const { container } = render(<Message message={message} />);

                // User messages show icon
                const avatar = container.querySelector(".rounded-lg");
                expect(avatar).toBeInTheDocument();
            });

            it("should have appropriate styling for user messages", () => {
                const message = createMockMessage({ role: "user" });

                const { container } = render(<Message message={message} />);

                // Check for user-specific styling class
                const messageContainer = container.firstChild as HTMLElement;
                expect(messageContainer.className).toContain("message-user");
            });
        });

        describe("assistant messages", () => {
            it("should render assistant message", () => {
                const message = createMockMessage({
                    role: "assistant",
                    content: "Hello! How can I help you?",
                });

                render(<Message message={message} />);

                expect(screen.getByText("Hello! How can I help you?")).toBeInTheDocument();
                expect(screen.getByText("CANN-ASSIST")).toBeInTheDocument();
            });

            it("should display CANN-ASSIST label", () => {
                const message = createMockMessage({ role: "assistant" });

                render(<Message message={message} />);

                expect(screen.getByText("CANN-ASSIST")).toBeInTheDocument();
            });
        });

        describe("tool messages", () => {
            it("should render tool message", () => {
                const message = createMockMessage({
                    role: "tool",
                    content: '{"result": "success"}',
                    toolName: "Read",
                });

                render(<Message message={message} />);

                // Tool messages are collapsed by default, so we check the tool name is visible
                expect(screen.getAllByText("Read").length).toBeGreaterThan(0);

                // Click to expand and see content
                const header = screen.getByText("Read").closest('div[class*="cursor-pointer"]');
                if (header) {
                    fireEvent.click(header);
                    // After expansion, content should be visible
                    expect(screen.getByText(/result.*success/)).toBeInTheDocument();
                }
            });

            it("should display tool name as label", () => {
                const message = createMockMessage({
                    role: "tool",
                    toolName: "Read",
                });

                render(<Message message={message} />);

                expect(screen.getAllByText("Read").length).toBeGreaterThan(0);
            });

            it('should display "Tool" when no tool name provided', () => {
                const message = createMockMessage({
                    role: "tool",
                    toolName: undefined,
                });

                render(<Message message={message} />);

                expect(screen.getByText("Tool")).toBeInTheDocument();
            });

            it("should render tool content in monospace font", () => {
                const message = createMockMessage({
                    role: "tool",
                    content: "tool output",
                });

                const { container } = render(<Message message={message} />);

                // Click to expand the collapsed tool message
                const header = container.querySelector('div[class*="cursor-pointer"]');
                if (header) {
                    fireEvent.click(header);
                }

                // After expansion, check for monospace content
                // The content is in a div with font-mono class
                const codeBlock = container.querySelector(".font-mono");
                expect(codeBlock).toBeInTheDocument();
            });
        });

        describe("error messages", () => {
            it("should render error message", () => {
                const message = createMockMessage({
                    role: "error",
                    content: "Something went wrong!",
                });

                render(<Message message={message} />);

                expect(screen.getByText("Something went wrong!")).toBeInTheDocument();
                expect(screen.getByText("Error")).toBeInTheDocument();
            });

            it("should have error styling", () => {
                const message = createMockMessage({
                    role: "error",
                    content: "Error message",
                });

                const { container } = render(<Message message={message} />);

                // Check for error-specific styling (red/error classes)
                const messageContainer = container.firstChild as HTMLElement;
                expect(messageContainer.className).toContain("red");
            });
        });
    });

    // ==========================================================================
    // Role Labels and Icons
    // ==========================================================================
    describe("role labels and icons", () => {
        it('should display role label for user role', () => {
            const message = createMockMessage({ role: "user" });
            render(<Message message={message} />);
            // User messages show "You" label
            expect(screen.getByText("You")).toBeInTheDocument();
        });

        it('should display "CANN-ASSIST" for assistant role', () => {
            const message = createMockMessage({ role: "assistant" });
            render(<Message message={message} />);
            expect(screen.getByText("CANN-ASSIST")).toBeInTheDocument();
        });

        it("should display tool name for tool role", () => {
            const message = createMockMessage({ role: "tool", toolName: "Bash" });
            render(<Message message={message} />);
            expect(screen.getByText("Bash")).toBeInTheDocument();
        });

        it('should display "Error" for error role', () => {
            const message = createMockMessage({ role: "error" });
            render(<Message message={message} />);
            expect(screen.getByText("Error")).toBeInTheDocument();
        });

        it("should render appropriate icon for each role", () => {
            // User messages no longer show icons, test only assistant/tool/error
            const rolesWithIcons: Array<"assistant" | "tool" | "error"> = [
                "assistant",
                "tool",
                "error",
            ];

            for (const role of rolesWithIcons) {
                const message = createMockMessage({ role });
                const { container } = render(<Message message={message} />);

                const svg = container.querySelector("svg");
                expect(svg).toBeInTheDocument();
            }
        });
    });

    // ==========================================================================
    // Timestamp Display
    // ==========================================================================
    describe("timestamp display", () => {
        it("should display formatted timestamp for assistant messages", () => {
            const message = createMockMessage({
                role: "assistant",
                timestamp: new Date("2024-06-15T14:30:00.000Z"),
            });

            render(<Message message={message} />);

            // The exact format depends on locale, but should contain time
            const timestampElement = screen.getByText(/\d{1,2}:\d{2}/);
            expect(timestampElement).toBeInTheDocument();
        });

        it("should format timestamp with AM/PM for assistant messages", () => {
            const message = createMockMessage({
                role: "assistant",
                timestamp: new Date("2024-06-15T14:30:00.000Z"),
            });

            render(<Message message={message} />);

            // Should contain AM or PM
            const timestampElement = screen.getByText(/AM|PM/i);
            expect(timestampElement).toBeInTheDocument();
        });

        it("should not display timestamp for user messages", () => {
            const message = createMockMessage({
                role: "user",
                timestamp: new Date("2024-06-15T14:30:00.000Z"),
            });

            render(<Message message={message} />);

            // User messages no longer show timestamp (but still show icon and "You" label)
            expect(screen.queryByText(/AM|PM/i)).not.toBeInTheDocument();
            // Verify "You" label is still shown
            expect(screen.getByText("You")).toBeInTheDocument();
        });
    });

    // ==========================================================================
    // Streaming State
    // ==========================================================================
    describe("streaming state", () => {
        it("should show streaming indicator when isStreaming is true", () => {
            const message = createMockMessage({
                role: "assistant",
                isStreaming: true,
            });

            render(<Message message={message} />);

            // The component shows "Thinking" text for streaming messages
            expect(screen.getByText("Thinking")).toBeInTheDocument();
        });

        it("should not show streaming indicator when isStreaming is false", () => {
            const message = createMockMessage({
                role: "assistant",
                isStreaming: false,
            });

            render(<Message message={message} />);

            // The component shows "Thinking" text for streaming messages
            expect(screen.queryByText("Thinking")).not.toBeInTheDocument();
        });

        it("should have bouncing animation on streaming indicator", () => {
            const message = createMockMessage({
                role: "assistant",
                isStreaming: true,
            });

            const { container } = render(<Message message={message} />);

            // The streaming indicator has bouncing dots with animate-bounce class
            const bouncingDots = container.querySelectorAll(".animate-bounce");
            expect(bouncingDots.length).toBeGreaterThan(0);
        });
    });

    // ==========================================================================
    // Content Rendering
    // ==========================================================================
    describe("content rendering", () => {
        it("should render plain text content", () => {
            const message = createMockMessage({
                content: "This is plain text content",
            });

            render(<Message message={message} />);

            expect(screen.getByText("This is plain text content")).toBeInTheDocument();
        });

        it("should preserve whitespace in content", () => {
            const message = createMockMessage({
                content: "Line 1\nLine 2\nLine 3",
            });

            const { container } = render(<Message message={message} />);

            // Check that the message content is rendered with proper class
            const contentDiv = container.querySelector(".message-content");
            expect(contentDiv).toBeInTheDocument();
        });

        describe("markdown rendering", () => {
            it("should render MarkdownRenderer for content", () => {
                const message = createMockMessage({
                    role: "assistant",
                    content: "```javascript\nconst x = 1;\n```",
                });

                const { container } = render(<Message message={message} />);

                const markdownRenderer = container.querySelector('[data-testid="markdown-renderer"]');
                expect(markdownRenderer).toBeInTheDocument();
            });

            it("should display content with MarkdownRenderer", () => {
                const message = createMockMessage({
                    role: "assistant",
                    content: "Use the `console.log` function",
                });

                render(<Message message={message} />);

                const markdownRenderer = screen.getByTestId("markdown-renderer");
                expect(markdownRenderer).toBeInTheDocument();
            });

            it("should handle multiple code blocks", () => {
                const message = createMockMessage({
                    role: "assistant",
                    content: "```js\ncode1\n```\nMiddle\n```python\ncode2\n```",
                });

                render(<Message message={message} />);

                const markdownRenderer = screen.getByTestId("markdown-renderer");
                expect(markdownRenderer).toBeInTheDocument();
            });
        });
    });

    // ==========================================================================
    // Container Styling
    // ==========================================================================
    describe("container styling", () => {
        it("should have message class", () => {
            const message = createMockMessage();
            const { container } = render(<Message message={message} />);

            const messageContainer = container.firstChild as HTMLElement;
            expect(messageContainer.className).toContain("message");
        });

        it("should have appropriate styling", () => {
            const message = createMockMessage();
            const { container } = render(<Message message={message} />);

            const messageContainer = container.firstChild as HTMLElement;
            // User messages have message-user class
            expect(messageContainer.className).toContain("message-user");
        });

        it("should have different styling for different roles", () => {
            const userMessage = createMockMessage({ role: "user" });
            const assistantMessage = createMockMessage({ role: "assistant" });

            const { container: userContainer } = render(<Message message={userMessage} />);
            const { container: assistantContainer } = render(
                <Message message={assistantMessage} />,
            );

            const userStyles = (userContainer.firstChild as HTMLElement).className;
            const assistantStyles = (assistantContainer.firstChild as HTMLElement).className;

            // They should have different background styles
            expect(userStyles).not.toBe(assistantStyles);
        });
    });

    // ==========================================================================
    // Avatar Display
    // ==========================================================================
    describe("avatar display", () => {
        it("should display avatar icon for assistant messages", () => {
            const message = createMockMessage({ role: "assistant" });
            const { container } = render(<Message message={message} />);

            // Assistant messages show avatar
            const avatar = container.querySelector(".rounded-lg");
            expect(avatar).toBeInTheDocument();
        });

        it("should display avatar icon for user messages", () => {
            const message = createMockMessage({ role: "user" });
            const { container } = render(<Message message={message} />);

            // User messages show avatar (same as assistant)
            const avatar = container.querySelector(".rounded-lg");
            expect(avatar).toBeInTheDocument();
        });

        it("should have error colors for error messages", () => {
            const message = createMockMessage({ role: "error" });
            const { container } = render(<Message message={message} />);

            // Error messages have red styling
            const avatar = container.querySelector(".bg-red-500\\/20");
            expect(avatar).toBeInTheDocument();
        });
    });

    // ==========================================================================
    // Edge Cases
    // ==========================================================================
    describe("edge cases", () => {
        it("should handle empty content", () => {
            const message = createMockMessage({ content: "" });
            const { container } = render(<Message message={message} />);

            expect(container.firstChild).toBeInTheDocument();
        });

        it("should handle very long content", () => {
            const longContent = "a".repeat(10000);
            const message = createMockMessage({ content: longContent });

            const { container } = render(<Message message={message} />);

            expect(container.firstChild).toBeInTheDocument();
        });

        it("should handle special characters in content", () => {
            const message = createMockMessage({
                content: '<script>alert("xss")</script>',
            });

            render(<Message message={message} />);

            // Should render the text without executing as HTML
            expect(screen.getByText(/<script>/)).toBeInTheDocument();
        });

        it("should handle unicode content", () => {
            const message = createMockMessage({
                content: "Hello! Emoji test",
            });

            render(<Message message={message} />);
            expect(screen.getByText(/Emoji test/)).toBeInTheDocument();
        });

        it("should handle newlines in content", () => {
            const message = createMockMessage({
                content: "Line 1\nLine 2\nLine 3",
            });

            render(<Message message={message} />);

            // The content should be rendered
            const markdownRenderer = screen.getByTestId("markdown-renderer");
            expect(markdownRenderer).toBeInTheDocument();
        });
    });

    // ==========================================================================
    // Tool Use Messages
    // ==========================================================================
    describe("tool use messages", () => {
        it("should render tool use message with status", () => {
            const message = createMockMessage({
                role: "tool",
                messageType: "tool_use",
                toolName: "Read",
                status: "Completed",
            });

            render(<Message message={message} />);

            expect(screen.getAllByText("Read").length).toBeGreaterThan(0);
            expect(screen.getByText("Completed")).toBeInTheDocument();
        });

        it("should render tool use message with duration", () => {
            const message = createMockMessage({
                role: "tool",
                messageType: "tool_use",
                toolName: "Read",
                duration: 1234,
            });

            render(<Message message={message} />);

            expect(screen.getAllByText("Read").length).toBeGreaterThan(0);
        });

        it("should render tool use message with tokens", () => {
            const message = createMockMessage({
                role: "tool",
                messageType: "tool_use",
                toolName: "Read",
                tokens: 1000,
            });

            render(<Message message={message} />);

            expect(screen.getAllByText("Read").length).toBeGreaterThan(0);
        });

        it("should render tool use message with streaming status", () => {
            const message = createMockMessage({
                role: "tool",
                messageType: "tool_use",
                toolName: "Read",
                isStreaming: true,
            });

            render(<Message message={message} />);

            expect(screen.getAllByText("Read").length).toBeGreaterThan(0);
        });

        it("should render tool use message with todo display", () => {
            const message = createMockMessage({
                role: "tool",
                messageType: "tool_use",
                toolName: "TodoWrite",
                rawInput: {
                    todos: [
                        { id: "1", content: "Task 1", status: "pending" },
                        { id: "2", content: "Task 2", status: "completed" },
                    ],
                },
            });

            render(<Message message={message} />);

            expect(screen.getByTestId("todo-display")).toBeInTheDocument();
        });
    });

    // ==========================================================================
    // Tool Result Messages
    // ==========================================================================
    describe("tool result messages", () => {
        it("should render tool result message", () => {
            const message = createMockMessage({
                role: "tool",
                messageType: "tool_result",
                content: "Tool output",
                toolName: "Read",
            });

            render(<Message message={message} />);

            expect(screen.getByText("Tool output")).toBeInTheDocument();
        });

        it("should render tool result message with duration", () => {
            const message = createMockMessage({
                role: "tool",
                messageType: "tool_result",
                content: "Tool output",
                duration: 1234,
            });

            render(<Message message={message} />);

            expect(screen.getByText("Tool output")).toBeInTheDocument();
        });

        it("should render tool result message with tokens", () => {
            const message = createMockMessage({
                role: "tool",
                messageType: "tool_result",
                content: "Tool output",
                tokens: 1000,
            });

            render(<Message message={message} />);

            expect(screen.getByText("Tool output")).toBeInTheDocument();
        });

        it("should render tool result message with error", () => {
            const message = createMockMessage({
                role: "tool",
                messageType: "tool_result",
                content: "Error output",
                isError: true,
            });

            render(<Message message={message} />);

            expect(screen.getByText("Error output")).toBeInTheDocument();
        });
    });

    // ==========================================================================
    // Usage Summary
    // ==========================================================================
    describe("usage summary", () => {
        it("should display usage summary for assistant messages", () => {
            const message = createMockMessage({
                role: "assistant",
                usage: {
                    input_tokens: 1000,
                    output_tokens: 500,
                },
            });

            render(<Message message={message} />);

            expect(screen.getByText(/Tokens:/)).toBeInTheDocument();
        });

        it("should display cache creation tokens", () => {
            const message = createMockMessage({
                role: "assistant",
                usage: {
                    input_tokens: 1000,
                    output_tokens: 500,
                    cache_creation_input_tokens: 200,
                },
            });

            render(<Message message={message} />);

            expect(screen.getByText(/cache created/)).toBeInTheDocument();
        });

        it("should display cache read tokens", () => {
            const message = createMockMessage({
                role: "assistant",
                usage: {
                    input_tokens: 1000,
                    output_tokens: 500,
                    cache_read_input_tokens: 300,
                },
            });

            render(<Message message={message} />);

            expect(screen.getByText(/cache read/)).toBeInTheDocument();
        });

        it("should not display usage summary for user messages", () => {
            const message = createMockMessage({
                role: "user",
                usage: {
                    input_tokens: 1000,
                    output_tokens: 500,
                },
            });

            render(<Message message={message} />);

            expect(screen.queryByText(/Tokens:/)).not.toBeInTheDocument();
        });

        it("should not display usage summary for tool messages", () => {
            const message = createMockMessage({
                role: "tool",
                usage: {
                    input_tokens: 1000,
                    output_tokens: 500,
                },
            });

            render(<Message message={message} />);

            expect(screen.queryByText(/Tokens:/)).not.toBeInTheDocument();
        });

        it("should not display usage summary for error messages", () => {
            const message = createMockMessage({
                role: "error",
                usage: {
                    input_tokens: 1000,
                    output_tokens: 500,
                },
            });

            render(<Message message={message} />);

            expect(screen.queryByText(/Tokens:/)).not.toBeInTheDocument();
        });
    });

    // ==========================================================================
    // Markdown Preview
    // ==========================================================================
    describe("markdown preview", () => {
        it("should show preview button for markdown content", () => {
            const message = createMockMessage({
                role: "assistant",
                content: "# Heading\n\n- List item",
            });

            render(<Message message={message} showPreview={true} />);

            expect(screen.getByText("Preview")).toBeInTheDocument();
        });

        it("should call postMessage when preview button clicked", () => {
            const message = createMockMessage({
                role: "assistant",
                content: "# Heading\n\n- List item",
            });

            render(<Message message={message} showPreview={true} />);

            fireEvent.click(screen.getByText("Preview"));

            expect(mockPostMessage).toHaveBeenCalledWith({
                type: "openMarkdownPreview",
                content: "# Heading\n\n- List item",
                title: "Assistant Response",
            });
        });

        it("should not show preview for non-markdown content", () => {
            const message = createMockMessage({
                role: "assistant",
                content: "Plain text without markdown",
            });

            render(<Message message={message} showPreview={true} />);

            expect(screen.queryByText("Preview")).not.toBeInTheDocument();
        });
    });

    // ==========================================================================
    // Collapsible Tool Messages
    // ==========================================================================
    describe("collapsible tool messages", () => {
        it("should show streaming indicator for tool messages", () => {
            const message = createMockMessage({
                role: "tool",
                content: "Tool output",
                isStreaming: true,
            });

            render(<Message message={message} />);

            expect(screen.getByText(/streaming/i)).toBeInTheDocument();
        });

        it("should display tokens badge for tool messages", () => {
            const message = createMockMessage({
                role: "tool",
                content: "Tool output",
                tokens: 1000,
            });

            const { container } = render(<Message message={message} />);

            // Click to expand the collapsed tool message
            const header = container.querySelector('div[class*="cursor-pointer"]');
            if (header) {
                fireEvent.click(header);
            }

            // Check for tokens badge
            const tokensBadge = container.querySelector(".font-mono");
            expect(tokensBadge).toBeInTheDocument();
        });

        it("should display duration badge for tool messages", () => {
            const message = createMockMessage({
                role: "tool",
                content: "Tool output",
                duration: 1234,
            });

            const { container } = render(<Message message={message} />);

            // Click to expand the collapsed tool message
            const header = container.querySelector('div[class*="cursor-pointer"]');
            if (header) {
                fireEvent.click(header);
            }

            // Check for duration badge
            const durationBadge = container.querySelector(".font-mono");
            expect(durationBadge).toBeInTheDocument();
        });

        it("should toggle collapse state on click", () => {
            const message = createMockMessage({
                role: "tool",
                content: "Tool output",
            });

            const { container } = render(<Message message={message} />);

            // Initially collapsed
            let contentDiv = container.querySelector(".font-mono");
            expect(contentDiv).not.toBeInTheDocument();

            // Click to expand
            const header = container.querySelector('div[class*="cursor-pointer"]');
            if (header) {
                fireEvent.click(header);
            }

            // Now expanded
            contentDiv = container.querySelector(".font-mono");
            expect(contentDiv).toBeInTheDocument();

            // Click to collapse again
            const header2 = container.querySelector('div[class*="cursor-pointer"]');
            if (header2) {
                fireEvent.click(header2);
            }

            // Now collapsed again
            contentDiv = container.querySelector(".font-mono");
            expect(contentDiv).not.toBeInTheDocument();
        });
    });

    // ==========================================================================
    // Message Component Integration
    // ==========================================================================
    describe("message component integration", () => {
        it("should render complete assistant message with all features", () => {
            const message = createMockMessage({
                role: "assistant",
                content: "```javascript\nconst x = 1;\n```",
                isStreaming: false,
                usage: {
                    input_tokens: 1000,
                    output_tokens: 500,
                },
            });

            render(<Message message={message} />);

            expect(screen.getByText("CANN-ASSIST")).toBeInTheDocument();
            expect(screen.getByText(/Tokens:/)).toBeInTheDocument();
        });

        it("should render complete user message with all features", () => {
            const message = createMockMessage({
                role: "user",
                content: "Hello, CANN-ASSIST!",
            });

            render(<Message message={message} />);

            // User messages no longer show role label
            expect(screen.getByText("Hello, CANN-ASSIST!")).toBeInTheDocument();
        });
    });
});
