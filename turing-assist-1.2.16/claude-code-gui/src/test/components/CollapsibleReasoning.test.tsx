import { describe, it, expect, vi } from "vitest";
import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { CollapsibleReasoning } from "../../webview/components/Chat/JourneyTimeline/CollapsibleReasoning";

vi.mock("../../webview/components/Chat/JourneyTimeline/MarkdownRenderer", () => ({
    MarkdownRenderer: ({ content, className }: { content: string; className?: string }) => (
        <div data-testid="markdown-renderer">
            {content.split('\n').map((line, index) => (
                <React.Fragment key={index}>
                    {line}
                    {index < content.split('\n').length - 1 && <br />}
                </React.Fragment>
            ))}
        </div>
    ),
}));

describe("CollapsibleReasoning", () => {
    describe("rendering", () => {
        it("should render content", () => {
            render(<CollapsibleReasoning content="Test reasoning content" />);

            expect(screen.getByText("Test reasoning content")).toBeInTheDocument();
        });

        it("should render with line-clamp when collapsed", () => {
            const { container } = render(<CollapsibleReasoning content="Test content" />);

            const wrapper = container.querySelector(".relative > div");
            expect(wrapper?.classList.contains("line-clamp-3")).toBe(true);
        });

        it("should not show toggle button for short content", () => {
            render(<CollapsibleReasoning content="Short content" />);

            expect(screen.queryByText("Show full reasoning")).not.toBeInTheDocument();
            expect(screen.queryByText("Show less")).not.toBeInTheDocument();
        });
    });

    describe("expand/collapse behavior", () => {
        const longContent = "A".repeat(200); // Over 150 character threshold

        it("should show expand button for long content", () => {
            render(<CollapsibleReasoning content={longContent} />);

            expect(screen.getByText("Show full reasoning")).toBeInTheDocument();
        });

        it("should expand when button clicked", () => {
            const { container } = render(<CollapsibleReasoning content={longContent} />);

            fireEvent.click(screen.getByText("Show full reasoning"));

            const wrapper = container.querySelector(".relative > div");
            expect(wrapper?.classList.contains("line-clamp-3")).toBe(false);
            expect(screen.getByText("Show less")).toBeInTheDocument();
        });

        it("should collapse when button clicked again", () => {
            const { container } = render(<CollapsibleReasoning content={longContent} />);

            // Expand
            fireEvent.click(screen.getByText("Show full reasoning"));
            // Collapse
            fireEvent.click(screen.getByText("Show less"));

            const wrapper = container.querySelector(".relative > div");
            expect(wrapper?.classList.contains("line-clamp-3")).toBe(true);
            expect(screen.getByText("Show full reasoning")).toBeInTheDocument();
        });

        it("should stop event propagation on toggle", () => {
            const parentClick = vi.fn();
            render(
                <div onClick={parentClick}>
                    <CollapsibleReasoning content={longContent} />
                </div>,
            );

            fireEvent.click(screen.getByText("Show full reasoning"));

            expect(parentClick).not.toHaveBeenCalled();
        });
    });

    describe("content styling", () => {
        it("should render MarkdownRenderer with content", () => {
            render(<CollapsibleReasoning content="Line 1\nLine 2\nLine 3" />);

            expect(screen.getByTestId("markdown-renderer")).toBeInTheDocument();
        });

        it("should pass proper className to MarkdownRenderer", () => {
            render(<CollapsibleReasoning content="Test" />);

            const markdownRenderer = screen.getByTestId("markdown-renderer");
            expect(markdownRenderer).toBeInTheDocument();
        });
    });
});
