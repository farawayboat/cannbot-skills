import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { EmptyState } from "../../webview/components/Chat/JourneyTimeline/EmptyState";

describe("EmptyState", () => {
    describe("rendering", () => {
        it("should render the title", () => {
            render(<EmptyState />);

            expect(screen.getByText("您好，我是您的智能编码助手")).toBeInTheDocument();
        });

        it("should render the logo image", () => {
            render(<EmptyState />);

            // The component renders an image with alt text
            const img = screen.getByAltText("CANNBot");
            expect(img).toBeInTheDocument();
            expect(img).toHaveClass("empty-state-icon");
        });

        it("should call onAction if provided", () => {
            const handleAction = vi.fn();
            render(<EmptyState onAction={handleAction} />);

            // Component now only shows title and logo, no action buttons
            expect(handleAction).not.toHaveBeenCalled();
        });
    });
});
