import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { ConversationInProgressModal } from "../../webview/components/Modals/ConversationInProgressModal";

describe("ConversationInProgressModal", () => {
    const defaultProps = {
        isOpen: true,
        onClose: vi.fn(),
        actionType: "new_chat" as const,
    };

    beforeEach(() => {
        vi.clearAllMocks();
    });

    describe("rendering", () => {
        it("should render when isOpen is true", () => {
            render(<ConversationInProgressModal {...defaultProps} />);

            expect(screen.getByText("Active Conversation")).toBeInTheDocument();
        });

        it("should not render when isOpen is false", () => {
            render(<ConversationInProgressModal {...defaultProps} isOpen={false} />);

            expect(screen.queryByText("Active Conversation")).not.toBeInTheDocument();
        });

        it("should render warning banner with icon", () => {
            render(<ConversationInProgressModal {...defaultProps} />);

            expect(screen.getByText("Active Conversation in Progress")).toBeInTheDocument();
            const svg = document.querySelector("svg");
            expect(svg).toBeInTheDocument();
        });

        it("should render correct action text for new_chat", () => {
            render(<ConversationInProgressModal {...defaultProps} actionType="new_chat" />);

            expect(screen.getByText(/start a new chat/)).toBeInTheDocument();
        });

        it("should render correct action text for open_history", () => {
            render(<ConversationInProgressModal {...defaultProps} actionType="open_history" />);

            expect(screen.getByText(/open chat history/)).toBeInTheDocument();
        });

        it("should render termination instructions", () => {
            render(<ConversationInProgressModal {...defaultProps} />);

            expect(screen.getByText(/How to terminate:/)).toBeInTheDocument();
            expect(
                screen.getByText(/Wait for the current conversation to complete/),
            ).toBeInTheDocument();
            expect(screen.getByText(/use the stop button if available/)).toBeInTheDocument();
        });

        it("should render I Understand button", () => {
            render(<ConversationInProgressModal {...defaultProps} />);

            expect(screen.getByText("I Understand")).toBeInTheDocument();
        });
    });

    describe("interactions", () => {
        it("should call onClose when I Understand button is clicked", () => {
            const onClose = vi.fn();
            render(<ConversationInProgressModal {...defaultProps} onClose={onClose} />);

            const button = screen.getByText("I Understand");
            fireEvent.click(button);

            expect(onClose).toHaveBeenCalledTimes(1);
        });

        it("should not close on backdrop click (closeOnBackdrop is false)", () => {
            const onClose = vi.fn();
            const { container } = render(
                <ConversationInProgressModal {...defaultProps} onClose={onClose} />,
            );

            const backdrop = container.querySelector(".fixed.inset-0");
            expect(backdrop).toBeInTheDocument();

            if (backdrop) {
                fireEvent.click(backdrop);
            }

            expect(onClose).not.toHaveBeenCalled();
        });
    });

    describe("accessibility", () => {
        it("should have proper ARIA attributes", () => {
            render(<ConversationInProgressModal {...defaultProps} />);

            const dialog = document.querySelector('[role="dialog"]');
            expect(dialog).toBeInTheDocument();
            expect(dialog).toHaveAttribute("aria-modal", "true");
            expect(dialog).toHaveAttribute("aria-labelledby", "modal-title");
        });

        it("should have proper title element", () => {
            render(<ConversationInProgressModal {...defaultProps} />);

            const title = document.getElementById("modal-title");
            expect(title).toBeInTheDocument();
            expect(title).toHaveTextContent("Active Conversation");
        });
    });
});
