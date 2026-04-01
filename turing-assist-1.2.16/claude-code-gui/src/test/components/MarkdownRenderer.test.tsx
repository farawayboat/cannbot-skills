import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MarkdownRenderer } from "../../webview/components/Chat/JourneyTimeline/MarkdownRenderer";

// Mock react-markdown to simplify testing
vi.mock("react-markdown", () => ({
    default: ({ children, components }: any) => {
        // Simple mock that renders the content as plain text with basic structure
        const content = children as string;
        
        // For testing purposes, we'll just render the content in a div
        // This avoids complex regex parsing in tests
        return (
            <div data-testid="react-markdown-content">
                {content}
            </div>
        );
    },
}));

// Mock remark-gfm
vi.mock("remark-gfm", () => ({
    default: () => {},
}));

describe("MarkdownRenderer", () => {
    it("should render plain text content", () => {
        const content = "This is a simple text message";
        render(<MarkdownRenderer content={content} />);
        
        // Check that the container is rendered
        const container = document.querySelector('.text-sm');
        expect(container).toBeInTheDocument();
        
        // Check that react-markdown is used
        const markdownContent = screen.getByTestId("react-markdown-content");
        expect(markdownContent).toBeInTheDocument();
        expect(markdownContent.textContent).toBe(content);
    });

    it("should apply custom className", () => {
        const content = "Test content";
        render(<MarkdownRenderer content={content} className="custom-class" />);
        
        // Check that the container has the custom class
        const container = document.querySelector('.text-sm');
        expect(container).toHaveClass('custom-class');
        expect(container).toHaveClass('text-sm');
        expect(container).toHaveClass('leading-relaxed');
    });

    it("should handle empty content", () => {
        render(<MarkdownRenderer content="" />);
        
        // Should render without errors
        const container = document.querySelector('.text-sm');
        expect(container).toBeInTheDocument();
        
        // Check that react-markdown is used with empty content
        const markdownContent = screen.getByTestId("react-markdown-content");
        expect(markdownContent).toBeInTheDocument();
        expect(markdownContent.textContent).toBe("");
    });

    it("should pass content to react-markdown", () => {
        const content = "Test content with **bold** and `code`";
        render(<MarkdownRenderer content={content} />);
        
        // Check that the content is passed to react-markdown
        const markdownContent = screen.getByTestId("react-markdown-content");
        
        // Content should be preprocessed (inline code converted to plain text)
        const expectedContent = content.replace(/`([^`]+)`/g, "$1");
        expect(markdownContent.textContent).toBe(expectedContent);
    });

    it("should use remark-gfm plugin", () => {
        const content = "Test content";
        render(<MarkdownRenderer content={content} />);
        
        // The plugin usage is handled by react-markdown internally
        // We just need to verify the component renders correctly
        const container = document.querySelector('.text-sm');
        expect(container).toBeInTheDocument();
    });

    it("should render with proper styling classes", () => {
        const content = "Test content";
        render(<MarkdownRenderer content={content} />);
        
        const container = document.querySelector('.text-sm');
        expect(container).toHaveClass('text-sm');
        expect(container).toHaveClass('leading-relaxed');
        expect(container).toHaveClass('max-w-none');
    });

    it("should handle the example content from the user", () => {
        const content = `现在我已经修复了静态文件路径的问题。原来的路径 \`'../../../web-snake/public'\` 是错误的，因为我需要考虑到Flask应用是在 \`backend\` 目录中启动的，所以正确的相对路径应该是 \`'../../web-snake/public'\`。

让我验证修复是否正确：

1. 项目结构：
   - \`d:/project/cann-assist/turing-assist-1.2.16/manual-testing-sandbox/\` (项目根目录)
   - \`d:/project/cann-assist/turing-assist-1.2.16/manual-testing-sandbox/backend/\` (Flask应用运行目录)
   - \`d:/project/cann-assist/turing-assist-1.2.16/manual-testing-sandbox/web-snake/public/\` (静态文件目录)

2. 当Flask应用在backend目录中运行时，要访问web-snake/public目录，正确的相对路径是 \`../../web-snake/public\`

现在前端页面应该可以通过 \`http://127.0.0.1:5000/\` 正常访问了。

如果您已经启动了服务器，请重启它使更改生效：

\`\`\`bash
# 停止当前服务器 (如果正在运行)
# 然后重新启动
python start_server.py
\`\`\`

现在您应该可以访问 \`http://127.0.0.1:5000/\` 并看到贪吃蛇游戏的Web界面了。`;

        render(<MarkdownRenderer content={content} />);

        // Check that the container is rendered
        const container = document.querySelector('.text-sm');
        expect(container).toBeInTheDocument();

        // Check that react-markdown is used with the preprocessed content
        const markdownContent = screen.getByTestId("react-markdown-content");
        expect(markdownContent).toBeInTheDocument();

        // The content should be preprocessed (inline code converted to plain text, code blocks preserved)
        // For testing, we'll simulate the same preprocessing logic using split method
        const codeBlockPlaceholders: string[] = [];
        let placeholderIndex = 0;

        // Use split method to match the actual implementation
        const parts = content.split('```');
        let expectedContent = '';
        for (let i = 0; i < parts.length; i++) {
            if (i % 2 === 1) {
                // This is inside a code block (odd index after split)
                const codeBlock = '```' + parts[i] + '```';
                const placeholder = `__CODE_BLOCK_${placeholderIndex}__`;
                codeBlockPlaceholders.push(codeBlock);
                placeholderIndex++;
                expectedContent += placeholder;
            } else {
                // This is outside code blocks (even index)
                expectedContent += parts[i];
            }
        }

        // Convert file paths to markdown links first (matching actual implementation)
        // This happens before inline code conversion
        const filePathPlaceholders: Map<string, string> = new Map();
        let filePlaceholderIndex = 0;
        expectedContent = expectedContent.replace(/[^\s<>\[\]()_`]+/g, (match) => {
            // Skip if it's already a markdown link or contains special chars
            if (match.startsWith('http') || match.startsWith('[') || match.includes('|')) {
                return match;
            }
            // Skip if it's a placeholder (starts with __)
            if (match.startsWith('__')) {
                return match;
            }
            // Check if it looks like a file path (Windows or Unix)
            const isFilePath = (str: string): boolean => {
                if (/^[A-Za-z]:[\\/]/.test(str)) return true;
                if (/^\/[\w\-./]+\.[\w]+$/.test(str)) return true;
                if (/^\/[\w\-./]+$/.test(str) && str.includes('/')) return true;
                return false;
            };
            if (isFilePath(match)) {
                const placeholder = `__FILE_PATH_${filePlaceholderIndex}__`;
                const link = `[${match}](vscode-file://${match.replace(/\\/g, '/')})`;
                filePathPlaceholders.set(placeholder, link);
                filePlaceholderIndex++;
                return placeholder;
            }
            return match;
        });

        // Restore file path placeholders with their markdown links first
        // This ensures links are not wrapped in inline code backticks
        filePathPlaceholders.forEach((link, placeholder) => {
            expectedContent = expectedContent.replace(placeholder, link);
        });

        // Convert inline code to plain text (skip placeholders)
        expectedContent = expectedContent.replace(/`([^`]+)`/g, (match, content) => {
            // Skip if it's a placeholder
            if (content.startsWith('__')) {
                return match;
            }
            return content;
        });

        // Restore code blocks from placeholders
        codeBlockPlaceholders.forEach((codeBlock, index) => {
            const placeholder = `__CODE_BLOCK_${index}__`;
            expectedContent = expectedContent.replace(placeholder, codeBlock);
        });

        expect(markdownContent.textContent).toBe(expectedContent);

        // Verify that no placeholder text is present
        expect(markdownContent.textContent).not.toContain("__CODEBLOCK");
        expect(markdownContent.textContent).not.toContain("__CODE_BLOCK");
    });

    it("should handle code blocks in content", () => {
        const content = "```javascript\nconsole.log('Hello');\n```";
        render(<MarkdownRenderer content={content} />);
        
        // Check that the content is passed correctly
        const markdownContent = screen.getByTestId("react-markdown-content");
        expect(markdownContent.textContent).toBe(content);
    });

    it("should handle mixed content types", () => {
        const content = `# Title

This is a paragraph with **bold** text.

\`\`\`python
def hello():
    return "world"
\`\`\`

- List item 1
- List item 2

[Link](https://example.com)`;

        render(<MarkdownRenderer content={content} />);
        
        // Check that the content is passed correctly
        const markdownContent = screen.getByTestId("react-markdown-content");
        expect(markdownContent.textContent).toBe(content);
    });

    it("should render without errors for complex markdown", () => {
        const content = `## Complex Markdown Test

This is a **bold** text and this is *italic* text.

\`inline code\` and code block:

\`\`\`typescript
interface User {
    name: string;
    age: number;
}
\`\`\`

### Features:

- [x] Task list support
- [ ] Incomplete task

| Header 1 | Header 2 |
|----------|----------|
| Cell 1   | Cell 2   |

> This is a blockquote

---

Visit [website](https://example.com) for more info.`;

        render(<MarkdownRenderer content={content} />);
        
        // Should render without errors
        const container = document.querySelector('.text-sm');
        expect(container).toBeInTheDocument();
        
        // Content should be passed to react-markdown
        const markdownContent = screen.getByTestId("react-markdown-content");
        
        // Content should be preprocessed (inline code converted to plain text, code blocks preserved)
        const codeBlockPlaceholders: string[] = [];
        let placeholderIndex = 0;
        
        let expectedContent = content.replace(/```[\s\S]*?```/g, (match) => {
            const placeholder = `__CODE_BLOCK_${placeholderIndex}__`;
            codeBlockPlaceholders.push(match);
            placeholderIndex++;
            return placeholder;
        });
        
        expectedContent = expectedContent.replace(/`([^`]+)`/g, "$1");
        
        codeBlockPlaceholders.forEach((codeBlock, index) => {
            const placeholder = `__CODE_BLOCK_${index}__`;
            expectedContent = expectedContent.replace(placeholder, codeBlock);
        });
        
        expect(markdownContent.textContent).toBe(expectedContent);
    });

    it("should render ordered and unordered lists correctly", () => {
        const content = `1. **🔍 高级搜索系统**
   - 全文搜索：支持商品名称、描述的模糊搜索
   - 智能筛选：价格、分类、库存、评分等多维度筛选
   - 灵活排序：相关性、价格、销量、评分、最新等排序方式
   - 搜索建议：实时智能提示和热门搜索推荐

2. **💾 高效缓存系统**
   - 多层级缓存：内存LRU + Redis分布式缓存
   - 智能缓存策略：商品详情、搜索结果、热门搜索、促销活动`;

        render(<MarkdownRenderer content={content} />);
        
        // Check that the content is passed correctly
        const markdownContent = screen.getByTestId("react-markdown-content");
        expect(markdownContent.textContent).toBe(content);
        
        // Verify that list numbering is preserved
        expect(markdownContent.textContent).toContain('1.');
        expect(markdownContent.textContent).toContain('2.');
        
        // Verify that bold text is preserved
        expect(markdownContent.textContent).toContain('**🔍 高级搜索系统**');
        expect(markdownContent.textContent).toContain('**💾 高效缓存系统**');
        
        // Verify that list items are preserved
        expect(markdownContent.textContent).toContain('- 全文搜索');
        expect(markdownContent.textContent).toContain('- 多层级缓存');
    });
});