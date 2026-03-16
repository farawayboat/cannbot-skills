import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { Header } from "../../webview/components/Header/Header";
import { useUsageStore } from "../../webview/stores/usageStore";
import { useChatStore } from "../../webview/stores/chatStore";

// Mock the usage store
vi.mock("../../webview/stores/usageStore", () => ({
    useUsageStore: vi.fn(),
}));

// Mock the chat store
vi.mock("../../webview/stores/chatStore", () => ({
    useChatStore: vi.fn(),
}));

describe("Header", () => {
    const defaultProps = {
        session: null,
        onNewChat: vi.fn(),
        onToggleHistory: vi.fn(),
        isHistoryOpen: false,
        onOpenUsage: vi.fn(),
        onShowConversationInProgressModal: vi.fn(),
    };

    // Helper to mock store with correct selector structure
    const mockUsageStore = (data: any, isRefreshing = false) => {
        vi.mocked(useUsageStore).mockImplementation((selector) => {
            const state = { data, isRefreshing };
            return selector ? selector(state) : state;
        });
    };

    // Helper to mock chat store
    const mockChatStore = (isProcessing = false) => {
        vi.mocked(useChatStore).mockImplementation((selector) => {
            const state = { isProcessing };
            return selector ? selector(state) : state;
        });
    };

    beforeEach(() => {
        vi.clearAllMocks();
        mockUsageStore(null);
        mockChatStore(false);
    });

    it("renders the header with app name", () => {
        render(<Header {...defaultProps} />);
        expect(screen.getByText("CANNBot")).toBeInTheDocument();
    });

    it("renders the New Chat button", () => {
        render(<Header {...defaultProps} />);
        expect(screen.getByTitle("新建聊天")).toBeInTheDocument();
    });

    it("renders the History button with correct title when closed", () => {
        render(<Header {...defaultProps} isHistoryOpen={false} />);
        expect(screen.getByTitle("聊天历史")).toBeInTheDocument();
    });

    it("renders the History button with correct title when open", () => {
        render(<Header {...defaultProps} isHistoryOpen={true} />);
        expect(screen.getByTitle("关闭历史")).toBeInTheDocument();
    });

    it("calls onNewChat when New Chat button is clicked", () => {
        const onNewChat = vi.fn();
        render(<Header {...defaultProps} onNewChat={onNewChat} />);
        fireEvent.click(screen.getByTitle("新建聊天"));
        expect(onNewChat).toHaveBeenCalledTimes(1);
    });

    // Usage button test removed - API rate limit feature temporarily disabled
    // it("calls onOpenUsage when Usage button is clicked", () => {
    //     const onOpenUsage = vi.fn();
    //     mockUsageStore({
    //         currentSession: {
    //             usageCost: 0.5,
    //             costLimit: 1,
    //             resetsIn: "2h",
    //         },
    //         weekly: {
    //             costLikely: 0.25,
    //             costLimit: 1,
    //             resetsAt: "Thu",
    //         },
    //     });
    //     render(<Header {...defaultProps} onOpenUsage={onOpenUsage} />);
    //     fireEvent.click(screen.getByRole("button", { name: "View Usage Details" }));
    //     expect(onOpenUsage).toHaveBeenCalledTimes(1);
    // });

    it("calls onToggleHistory when History button is clicked", () => {
        const onToggleHistory = vi.fn();
        render(<Header {...defaultProps} onToggleHistory={onToggleHistory} />);
        fireEvent.click(screen.getByTitle("聊天历史"));
        expect(onToggleHistory).toHaveBeenCalledTimes(1);
    });

    // Usage data display tests removed - API rate limit feature temporarily disabled
    // describe("usage data display", () => {
    //     it("should show N/A usage when no usage data", () => {
    //         mockUsageStore(null);
    //         render(<Header {...defaultProps} />);
    //         expect(screen.getByText("N/A")).toBeInTheDocument();
    //         expect(screen.getByText(/Resets in N\/A/)).toBeInTheDocument();
    //     });
    //
    //     it("should show usage stats when usage data is available", () => {
    //         mockUsageStore({
    //             currentSession: {
    //                 usageCost: 0.5,
    //                 costLimit: 1,
    //                 resetsIn: "2h 30m",
    //             },
    //             weekly: {
    //                 costLikely: 0.25,
    //                 costLimit: 1,
    //                 resetsAt: "Thu",
    //             },
    //         });
    //
    //         render(<Header {...defaultProps} />);
    //         // Current Session is always visible
    //         expect(screen.getByText("Current Session")).toBeInTheDocument();
    //         // Usage stats
    //         expect(screen.getByText(/50%/)).toBeInTheDocument();
    //         expect(screen.getByText(/Resets in 2h 30m/)).toBeInTheDocument();
    //     });
    //
    //     it("should calculate correct percentage for 75% usage", () => {
    //         mockUsageStore({
    //             currentSession: {
    //                 usageCost: 0.75,
    //                 costLimit: 1,
    //                 resetsIn: "1h",
    //             },
    //             weekly: {
    //                 costLikely: 0.5,
    //                 costLimit: 1,
    //                 resetsAt: "Fri",
    //             },
    //         });
    //
    //         render(<Header {...defaultProps} />);
    //         expect(screen.getByText(/75%/)).toBeInTheDocument();
    //     });
    //
    //     it("should show reset time from usage data", () => {
    //         mockUsageStore({
    //             currentSession: {
    //                 usageCost: 0.25,
    //                 costLimit: 1,
    //                 resetsIn: "4h 15m",
    //             },
    //             weekly: {
    //                 costLikely: 0.1,
    //                 costLimit: 1,
    //                 resetsAt: "Mon",
    //             },
    //         });
    //
    //         render(<Header {...defaultProps} />);
    //         expect(screen.getByText(/4h 15m/)).toBeInTheDocument();
    //     });
    // });

    // Usage button tests removed - API rate limit feature temporarily disabled
    // describe("usage button visibility", () => {
    //     it("should render usage button even when onOpenUsage is not provided", () => {
    //         render(<Header {...defaultProps} onOpenUsage={undefined} />);
    //         expect(screen.getByRole("button", { name: "View Usage Details" })).toBeInTheDocument();
    //     });
    //
    //     it("should render usage button when onOpenUsage is provided", () => {
    //         // Provide usage data for predictable labels
    //         mockUsageStore({
    //             currentSession: { usageCost: 0, costLimit: 1, resetsIn: "1h" },
    //             weekly: { costLikely: 0, costLimit: 1, resetsAt: "Mon" },
    //         });
    //         render(<Header {...defaultProps} onOpenUsage={vi.fn()} />);
    //         expect(screen.getByRole("button", { name: "View Usage Details" })).toBeInTheDocument();
    //     });
    // });

    describe("history button styling", () => {
        it("should have active styling when history is open", () => {
            const { container } = render(<Header {...defaultProps} isHistoryOpen={true} />);
            const activeButton = container.querySelector(".bg-white\\/10");
            expect(activeButton).toBeInTheDocument();
        });

        it("should not have active styling when history is closed", () => {
            const { container } = render(<Header {...defaultProps} isHistoryOpen={false} />);
            const historyButton = screen.getByTitle("聊天历史");
            expect(historyButton).not.toHaveClass("bg-white/10");
        });
    });

    describe("conversation in progress modal", () => {
        it("should disable New Chat button when conversation is in progress", () => {
            mockChatStore(true);
            render(<Header {...defaultProps} />);

            const newChatButton = screen.getByTitle("新建聊天");
            expect(newChatButton).toBeDisabled();
            expect(newChatButton).toHaveClass("opacity-50");
            expect(newChatButton).toHaveClass("cursor-not-allowed");
        });

        it("should enable New Chat button when conversation is not in progress", () => {
            mockChatStore(false);
            render(<Header {...defaultProps} />);

            const newChatButton = screen.getByTitle("新建聊天");
            expect(newChatButton).not.toBeDisabled();
        });

        it("should call onNewChat when clicking New Chat while conversation is not in progress", () => {
            mockChatStore(false);
            const onNewChat = vi.fn();
            render(<Header {...defaultProps} onNewChat={onNewChat} />);

            fireEvent.click(screen.getByTitle("新建聊天"));
            expect(onNewChat).toHaveBeenCalledTimes(1);
        });

        it("should call onShowConversationInProgressModal when clicking History while conversation is in progress", () => {
            mockChatStore(true);
            const onToggleHistory = vi.fn();
            const onShowConversationInProgressModal = vi.fn();
            render(
                <Header
                    {...defaultProps}
                    onToggleHistory={onToggleHistory}
                    onShowConversationInProgressModal={onShowConversationInProgressModal}
                />,
            );

            const historyButton = screen.getByTitle("聊天历史");
            expect(historyButton).toBeDisabled();
            expect(onShowConversationInProgressModal).not.toHaveBeenCalled();
            expect(onToggleHistory).not.toHaveBeenCalled();
        });

        it("should call onToggleHistory when clicking History while conversation is not in progress", () => {
            mockChatStore(false);
            const onToggleHistory = vi.fn();
            render(<Header {...defaultProps} onToggleHistory={onToggleHistory} />);

            fireEvent.click(screen.getByTitle("聊天历史"));
            expect(onToggleHistory).toHaveBeenCalledTimes(1);
        });
    });
});
