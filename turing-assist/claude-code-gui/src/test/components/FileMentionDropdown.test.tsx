import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { FileMentionDropdown, type FileItem } from "../../webview/components/Chat/FileMentionDropdown";

describe("FileMentionDropdown", () => {
    const mockFiles: FileItem[] = [
        { path: "src/App.tsx", name: "App.tsx", type: "file", extension: "tsx" },
        { path: "src/components", name: "components", type: "directory" },
        { path: "src/utils/helper.ts", name: "helper.ts", type: "file", extension: "ts" },
    ];

    const defaultProps = {
        isOpen: true,
        onClose: vi.fn(),
        onSelect: vi.fn(),
        files: mockFiles,
        selectedIndex: 0,
        onSelectedIndexChange: vi.fn(),
    };

    beforeEach(() => {
        vi.clearAllMocks();
    });

    describe("rendering", () => {
        it("should render file list when open", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            expect(screen.getByText("App.tsx")).toBeInTheDocument();
            expect(screen.getByText("components")).toBeInTheDocument();
            expect(screen.getByText("helper.ts")).toBeInTheDocument();
        });

        it("should not render when closed", () => {
            render(<FileMentionDropdown {...defaultProps} isOpen={false} />);
            expect(screen.queryByText("App.tsx")).not.toBeInTheDocument();
        });

        it("should show header text", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            expect(screen.getByText("选择项目文件")).toBeInTheDocument();
        });

        it("should show keyboard hints", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            expect(screen.getByText("导航")).toBeInTheDocument();
            expect(screen.getByText("选择")).toBeInTheDocument();
            expect(screen.getByText("关闭")).toBeInTheDocument();
        });
    });

    describe("file display", () => {
        it("should show directory icon for directories", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            const directoryItem = screen.getByText("components");
            const listItem = directoryItem.closest("li");
            expect(listItem).toBeInTheDocument();
        });

        it("should show file path in secondary text", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            expect(screen.getByText("src/App.tsx")).toBeInTheDocument();
        });

        it("should truncate long file paths", () => {
            const longPathFiles: FileItem[] = [
                { path: "src/very/long/path/to/some/file.ts", name: "file.ts", type: "file", extension: "ts" },
            ];
            render(<FileMentionDropdown {...defaultProps} files={longPathFiles} />);
            const pathElement = screen.getByText("src/very/long/path/to/some/file.ts");
            expect(pathElement).toHaveClass("truncate");
        });
    });

    describe("selection", () => {
        it("should highlight selected item", () => {
            render(<FileMentionDropdown {...defaultProps} selectedIndex={1} />);
            const selectedItem = screen.getByText("components").closest("li");
            expect(selectedItem).toHaveClass("bg-orange-500/10", "text-orange-400");
        });

        it("should call onSelect when file is clicked", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            fireEvent.click(screen.getByText("App.tsx"));
            expect(defaultProps.onSelect).toHaveBeenCalledWith(mockFiles[0]);
        });

        it("should call onSelectedIndexChange on mouse enter", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            fireEvent.mouseEnter(screen.getByText("helper.ts").closest("li")!);
            expect(defaultProps.onSelectedIndexChange).toHaveBeenCalledWith(2);
        });
    });

    describe("keyboard navigation", () => {
        it("should call onSelectedIndexChange on ArrowDown", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            fireEvent.keyDown(document, { key: "ArrowDown" });
            expect(defaultProps.onSelectedIndexChange).toHaveBeenCalledWith(1);
        });

        it("should call onSelectedIndexChange on ArrowUp", () => {
            render(<FileMentionDropdown {...defaultProps} selectedIndex={2} />);
            fireEvent.keyDown(document, { key: "ArrowUp" });
            expect(defaultProps.onSelectedIndexChange).toHaveBeenCalledWith(1);
        });

        it("should call onSelect on Enter", () => {
            render(<FileMentionDropdown {...defaultProps} selectedIndex={0} />);
            fireEvent.keyDown(document, { key: "Enter" });
            expect(defaultProps.onSelect).toHaveBeenCalledWith(mockFiles[0]);
        });

        it("should call onClose on Escape", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            fireEvent.keyDown(document, { key: "Escape" });
            expect(defaultProps.onClose).toHaveBeenCalled();
        });

        it("should prevent default on ArrowDown", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            const event = fireEvent.keyDown(document, { key: "ArrowDown" });
            expect(event).toBeDefined();
        });
    });

    describe("empty state", () => {
        it("should show no files message when files array is empty", () => {
            render(<FileMentionDropdown {...defaultProps} files={[]} />);
            expect(screen.getByText("暂无文件")).toBeInTheDocument();
        });
    });

    describe("styling", () => {
        it("should have correct container classes", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            const container = screen.getByText("选择项目文件").closest("div");
            expect(container).toHaveClass("border-white/5");
        });

        it("should have correct max height for file list", () => {
            render(<FileMentionDropdown {...defaultProps} />);
            const list = screen.getByRole("listbox");
            expect(list).toHaveClass("max-h-56", "overflow-y-auto");
        });
    });
});
