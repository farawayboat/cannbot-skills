import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { MCPModal } from "../../webview/components/Modals/MCPModal";
import type { MCPServer } from "../../webview/components/Modals/MCPModal";

describe("MCPModal", () => {
    const mockServers: MCPServer[] = [
        {
            id: "server-1",
            name: "test-server",
            type: "http",
            enabled: true,
            url: "https://example.com/mcp",
        },
        {
            id: "server-2",
            name: "stdio-server",
            type: "stdio",
            enabled: false,
            command: "npx",
            args: ["-y", "test-server"],
        },
    ];

    const defaultProps = {
        isOpen: true,
        onClose: vi.fn(),
        servers: mockServers,
        onToggleServer: vi.fn(),
        onDeleteServer: vi.fn(),
        onAddServer: vi.fn(),
    };

    beforeEach(() => {
        vi.clearAllMocks();
    });

    describe("rendering", () => {
        it("should render modal when open", () => {
            render(<MCPModal {...defaultProps} />);

            // Title is now "工具"
            expect(screen.getByText("工具")).toBeInTheDocument();
        });

        it("should not render when closed", () => {
            render(<MCPModal {...defaultProps} isOpen={false} />);

            expect(screen.queryByText("工具")).not.toBeInTheDocument();
        });

        it("should display tabs", () => {
            render(<MCPModal {...defaultProps} />);

            // Tab names are now "Skills" and "MCP"
            expect(screen.getByText("Skills")).toBeInTheDocument();
            expect(screen.getByText("MCP")).toBeInTheDocument();
        });

        it("should show skills tab by default", () => {
            render(<MCPModal {...defaultProps} />);

            // Skills tab is active by default
            expect(screen.getByText("Skills")).toBeInTheDocument();
        });

        it("should switch to servers tab when MCP clicked", () => {
            render(<MCPModal {...defaultProps} />);

            // Click MCP tab
            fireEvent.click(screen.getByText("MCP"));

            // Now on servers tab
            expect(screen.getByText("test-server")).toBeInTheDocument();
            expect(screen.getByText("stdio-server")).toBeInTheDocument();
        });
    });

    describe("server display (on MCP tab)", () => {
        it("should display server names when on MCP tab", () => {
            render(<MCPModal {...defaultProps} />);

            // Switch to MCP tab
            fireEvent.click(screen.getByText("MCP"));

            expect(screen.getByText("test-server")).toBeInTheDocument();
            expect(screen.getByText("stdio-server")).toBeInTheDocument();
        });

        it("should display server types when on MCP tab", () => {
            render(<MCPModal {...defaultProps} />);

            fireEvent.click(screen.getByText("MCP"));

            // Type badges are displayed in the server cards
            const httpBadges = screen.getAllByText("http");
            const stdioBadges = screen.getAllByText("stdio");
            expect(httpBadges.length).toBeGreaterThan(0);
            expect(stdioBadges.length).toBeGreaterThan(0);
        });

        it("should display server URLs for http type when on MCP tab", () => {
            render(<MCPModal {...defaultProps} />);

            fireEvent.click(screen.getByText("MCP"));

            expect(screen.getByText("https://example.com/mcp")).toBeInTheDocument();
        });

        it("should display command for stdio type when on MCP tab", () => {
            render(<MCPModal {...defaultProps} />);

            fireEvent.click(screen.getByText("MCP"));

            // The command and args are displayed inline
            const serverDetails = screen.getByText(/npx -y test-server/);
            expect(serverDetails).toBeInTheDocument();
        });
    });

    describe("server toggle (on MCP tab)", () => {
        it("should show toggle for each server when on MCP tab", () => {
            render(<MCPModal {...defaultProps} />);

            fireEvent.click(screen.getByText("MCP"));

            const checkboxes = screen.getAllByRole("checkbox");
            expect(checkboxes.length).toBe(2);
        });

        it("should show enabled state correctly when on MCP tab", () => {
            render(<MCPModal {...defaultProps} />);

            fireEvent.click(screen.getByText("MCP"));

            const checkboxes = screen.getAllByRole("checkbox");
            expect(checkboxes[0]).toBeChecked();
            expect(checkboxes[1]).not.toBeChecked();
        });

        it("should call onToggleServer when toggle clicked", () => {
            const onToggleServer = vi.fn();
            render(<MCPModal {...defaultProps} onToggleServer={onToggleServer} />);

            fireEvent.click(screen.getByText("MCP"));

            const checkboxes = screen.getAllByRole("checkbox");
            fireEvent.click(checkboxes[0]);

            expect(onToggleServer).toHaveBeenCalledWith("server-1", false);
        });
    });

    describe("server deletion (on MCP tab)", () => {
        it("should show delete button for each server when on MCP tab", () => {
            render(<MCPModal {...defaultProps} />);

            fireEvent.click(screen.getByText("MCP"));

            // Find delete buttons by title
            const deleteButtons = screen.getAllByTitle("删除MCP");
            expect(deleteButtons.length).toBe(2);
        });

        it("should call onDeleteServer when delete clicked", () => {
            const onDeleteServer = vi.fn();
            render(<MCPModal {...defaultProps} onDeleteServer={onDeleteServer} />);

            fireEvent.click(screen.getByText("MCP"));

            const deleteButtons = screen.getAllByTitle("删除MCP");
            fireEvent.click(deleteButtons[0]);

            expect(onDeleteServer).toHaveBeenCalledWith("server-1");
        });
    });

    describe("add server form (on MCP tab)", () => {
        it("should show add form when add button clicked", () => {
            render(<MCPModal {...defaultProps} />);

            fireEvent.click(screen.getByText("MCP"));
            fireEvent.click(screen.getByText("添加自定义MCP"));

            // Form header should be visible
            expect(screen.getByText("添加新MCP")).toBeInTheDocument();
        });

        it("should switch form fields when type button clicked", () => {
            render(<MCPModal {...defaultProps} />);

            fireEvent.click(screen.getByText("MCP"));
            fireEvent.click(screen.getByText("添加自定义MCP"));

            // Should show command field for stdio (default)
            expect(screen.getByPlaceholderText("npx")).toBeInTheDocument();

            // Click http button
            const httpButtons = screen.getAllByText("http");
            const httpButton = httpButtons.find((el) => el.tagName.toLowerCase() === "button");
            if (httpButton) {
                fireEvent.click(httpButton);
            }

            // Should now show URL field
            expect(screen.getByPlaceholderText("https://example.com/mcp")).toBeInTheDocument();
            expect(screen.queryByPlaceholderText("npx")).not.toBeInTheDocument();
        });
    });

    describe("modal controls", () => {
        it("should call onClose when close button clicked", () => {
            const onClose = vi.fn();
            render(<MCPModal {...defaultProps} onClose={onClose} />);

            // Find and click close button by aria-label
            const closeButton = screen.getByRole("button", { name: /close modal/i });
            fireEvent.click(closeButton);

            expect(onClose).toHaveBeenCalled();
        });
    });
});
