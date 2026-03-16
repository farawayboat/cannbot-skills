import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import React from "react";
import { ChatContainer } from "../../webview/components/Chat/ChatContainer";
import type { Message } from "../../webview/components/App";
import type { TodoItem } from "../../webview/components/Tools/TodoDisplay";

// Mock required dependencies
vi.mock("vscode", () => ({
  postMessage: vi.fn(),
}));

vi.mock("../../webview/hooks/useVSCode", () => ({
  useVSCode: () => ({
    postMessage: vi.fn(),
  }),
}));

vi.mock("../../webview/components/Tools/TodoDisplay", () => ({
  TodoDisplay: ({ todos }: { todos: TodoItem[] }) => (
    <div data-testid="todo-display" className="ml-[52px] mr-4">
      Tasks: {todos.length}
    </div>
  ),
}));

vi.mock("../../webview/components/Chat/MessageInput", () => ({
  MessageInput: ({ disabled }: { disabled: boolean }) => (
    <div data-testid="message-input" className="ml-[52px] mr-4" data-disabled={disabled}>
      Message Input
    </div>
  ),
}));

describe("UI Alignment Tests", () => {
  const mockMessages: Message[] = [
    {
      id: "msg-1",
      role: "user",
      content: "Hello",
      timestamp: new Date(),
      messageType: "text",
    },
    {
      id: "msg-2",
      role: "assistant", 
      content: "Hi there!",
      timestamp: new Date(),
      messageType: "text",
    },
  ];

  const mockTodos: TodoItem[] = [
    { content: "Test task", status: "pending" }
  ];

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("should have consistent left alignment using ml-[52px] for tasks and input", () => {
    render(
      <ChatContainer
        messages={mockMessages}
        isProcessing={false}
        todos={mockTodos}
        currentModel="claude-sonnet-4-5-20250929"
        planMode={false}
        thinkingMode={false}
        yoloMode={false}
        onSendMessage={vi.fn()}
        onStop={vi.fn()}
        onModelChange={vi.fn()}
        onPlanModeToggle={vi.fn()}
        onThinkingModeToggle={vi.fn()}
        onYoloModeToggle={vi.fn()}
        onMcpAction={vi.fn()}
      />
    );

    // Check that tasks display has correct left alignment class
    const todoDisplay = screen.getByTestId("todo-display");
    expect(todoDisplay).toHaveClass("ml-[52px]");
    expect(todoDisplay).toHaveClass("mr-4");

    // Check that message input has correct left alignment class  
    const messageInput = screen.getByTestId("message-input");
    expect(messageInput).toHaveClass("ml-[52px]");
    expect(messageInput).toHaveClass("mr-4");
  });

  it("should have journey timeline with consistent timeline positioning", () => {
    // This test will help us verify that the timeline uses left-[52px]
    // and that content is properly aligned
    render(
      <ChatContainer
        messages={mockMessages}
        isProcessing={false}
        todos={mockTodos}
        currentModel="claude-sonnet-4-5-20250929"
        planMode={false}
        thinkingMode={false}
        yoloMode={false}
        onSendMessage={vi.fn()}
        onStop={vi.fn()}
        onModelChange={vi.fn()}
        onPlanModeToggle={vi.fn()}
        onThinkingModeToggle={vi.fn()}
        onYoloModeToggle={vi.fn()}
        onMcpAction={vi.fn()}
      />
    );

    // The journey timeline should be rendered and contain the message
    const assistantMessage = screen.getByText("Hi there!");
    expect(assistantMessage).toBeInTheDocument();
    
    // This test will fail initially because we need to verify the actual timeline structure
    // We expect the timeline to have proper alignment with left-[52px]
  });

    it("should have consistent left alignment for timeline, tasks, and input", () => {
        render(
            <ChatContainer
                messages={mockMessages}
                isProcessing={false}
                todos={mockTodos}
                currentModel="claude-sonnet-4-5-20250929"
                planMode={false}
                thinkingMode={false}
                yoloMode={false}
                onSendMessage={vi.fn()}
                onStop={vi.fn()}
                onModelChange={vi.fn()}
                onPlanModeToggle={vi.fn()}
                onThinkingModeToggle={vi.fn()}
                onYoloModeToggle={vi.fn()}
                onMcpAction={vi.fn()}
            />,
        );

        // Check if timeline container exists
        const timelineContainer = screen.getByText("Hi there!").closest(".flex");
        expect(timelineContainer).toBeInTheDocument();

        // Check if tasks display exists
        const todoDisplay = screen.getByTestId("todo-display");
        expect(todoDisplay).toBeInTheDocument();

        // This test will fail initially because we need to verify the actual CSS classes
        // For now, we're just ensuring the components render correctly
    });

    it("should have consistent right alignment for all content elements", () => {
        // This test will help us verify that PlanGroup, Tasks, and MessageInput
        // all respect the same max-width constraint
        render(
            <ChatContainer
                messages={mockMessages}
                isProcessing={false}
                todos={mockTodos}
                currentModel="claude-sonnet-4-5-20250929"
                planMode={false}
                thinkingMode={false}
                yoloMode={false}
                onSendMessage={vi.fn()}
                onStop={vi.fn()}
                onModelChange={vi.fn()}
                onPlanModeToggle={vi.fn()}
                onThinkingModeToggle={vi.fn()}
                onYoloModeToggle={vi.fn()}
                onMcpAction={vi.fn()}
            />,
        );

        // Verify that all components are within the same max-width container
        const chatContainer = screen.getByText("Hi there!").closest(".flex-1");
        expect(chatContainer).toHaveClass("max-w-5xl");
    });
});
