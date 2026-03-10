/**
 * MarkdownRenderer Component
 *
 * Professional Markdown renderer using react-markdown library.
 * Provides full Markdown support with GitHub Flavored Markdown extensions.
 *
 * @module components/Chat/JourneyTimeline/MarkdownRenderer
 */

import React, { useMemo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useVSCode } from "../../../hooks/useVSCode";
import { SimpleDiagram } from "./SimpleDiagram";

// ============================================================================
// Cache for processed markdown content
// ============================================================================

const CACHE_MAX_SIZE = 100;
const markdownCache = new Map<string, string>();

/**
 * Simple LRU cache implementation
 */
function getCachedContent(content: string): string | null {
    if (markdownCache.has(content)) {
        return markdownCache.get(content)!;
    }
    return null;
}

/**
 * Add content to cache with LRU eviction
 */
function setCachedContent(content: string, processed: string): void {
    if (markdownCache.size >= CACHE_MAX_SIZE) {
        const firstKey = markdownCache.keys().next().value;
        if (firstKey) {
            markdownCache.delete(firstKey);
        }
    }
    markdownCache.set(content, processed);
}

interface MarkdownRendererProps {
    content: string;
    className?: string;
}

/**
 * File path link component that opens files in VSCode
 */
interface FilePathLinkProps {
    filePath: string;
    children: React.ReactNode;
}

const FilePathLink: React.FC<FilePathLinkProps> = ({ filePath, children }) => {
    const { postMessage } = useVSCode();

    const handleClick = (e: React.MouseEvent) => {
        e.preventDefault();
        postMessage({
            type: "openFile",
            filePath: filePath,
        });
    };

    return (
        <a
            className="markdown-link text-blue-400 hover:text-blue-300 underline cursor-pointer"
            onClick={handleClick}
            title={`Click to open: ${filePath}`}
        >
            {children}
        </a>
    );
};

/**
 * Custom components for react-markdown to match our styling
 */
const customComponents = {
    // Code blocks
    code: ({ node, inline, className, children, ...props }: any) => {
        const match = /language-(\w+)/.exec(className || "");
        const language = match ? match[1] : "";

        if (inline) {
            return (
                <code
                    className="px-1 py-0.5 mx-0.5 rounded bg-white/5 text-white/90 font-mono text-sm border border-white/10"
                    {...props}
                >
                    {children}
                </code>
            );
        }

        // Handle diagram blocks
        if (language === "mermaid") {
            const chart = String(children).replace(/\n$/, "");
            return <SimpleDiagram chart={chart} />;
        }

        return (
            <pre
                className="code-block my-4 p-4 rounded-lg bg-black/20 border border-white/10 overflow-x-auto"
                data-language={language}
            >
                <code
                    className={`language-${language} font-mono text-sm border-none p-0 bg-transparent`}
                    {...props}
                >
                    {children}
                </code>
            </pre>
        );
    },

    // Inline code (handled by the code component above)

    // Headers
    h1: ({ node, children, ...props }: any) => (
        <h1
            className="markdown-header text-xl font-bold mt-6 mb-4 text-white whitespace-normal"
            {...props}
        >
            {children}
        </h1>
    ),
    h2: ({ node, children, ...props }: any) => (
        <h2
            className="markdown-header text-lg font-semibold mt-5 mb-3 text-white whitespace-normal"
            {...props}
        >
            {children}
        </h2>
    ),
    h3: ({ node, children, ...props }: any) => (
        <h3
            className="markdown-header text-base font-medium mt-4 mb-2 text-white whitespace-normal"
            {...props}
        >
            {children}
        </h3>
    ),

    // Links - with special handling for vscode-file:// protocol
    a: ({ node, children, href, ...props }: any) => {
        // Check if this is a vscode-file link
        if (href && href.startsWith("vscode-file://")) {
            const filePath = href.replace("vscode-file://", "");
            return <FilePathLink filePath={filePath}>{children}</FilePathLink>;
        }
        return (
            <a
                className="markdown-link text-blue-400 hover:text-blue-300 underline"
                target="_blank"
                rel="noopener noreferrer"
                href={href}
                {...props}
            >
                {children}
            </a>
        );
    },

    // Lists - custom components to ensure proper rendering
    ul: ({ node, children, ...props }: any) => (
        <ul className="list-disc list-outside my-3 space-y-1 ml-4" {...props}>
            {children}
        </ul>
    ),
    ol: ({ node, children, ...props }: any) => (
        <ol className="list-decimal list-outside my-3 space-y-1 ml-4" {...props}>
            {children}
        </ol>
    ),
    li: ({ node, children, ...props }: any) => (
        <li className="ml-2" {...props}>
            {children}
        </li>
    ),

    // Strong/bold text
    strong: ({ node, children, ...props }: any) => (
        <strong className="font-bold text-white" {...props}>
            {children}
        </strong>
    ),

    // Emphasis/italic text
    em: ({ node, children, ...props }: any) => (
        <em className="italic" {...props}>
            {children}
        </em>
    ),

    // Paragraphs
    p: ({ node, children, ...props }: any) => (
        <p className="my-3 leading-relaxed" {...props}>
            {children}
        </p>
    ),

    // Blockquotes
    blockquote: ({ node, children, ...props }: any) => (
        <blockquote
            className="border-l-4 border-white/20 pl-4 my-4 italic text-white/70"
            {...props}
        >
            {children}
        </blockquote>
    ),

    // Horizontal rules
    hr: ({ node, ...props }: any) => <hr className="my-6 border-white/10" {...props} />,

    // Tables (from remark-gfm)
    table: ({ node, children, ...props }: any) => (
        <table className="w-full my-4 border-collapse border border-white/10" {...props}>
            {children}
        </table>
    ),
    th: ({ node, children, ...props }: any) => (
        <th
            className="border border-white/10 px-3 py-2 text-left bg-white/5 font-semibold"
            {...props}
        >
            {children}
        </th>
    ),
    td: ({ node, children, ...props }: any) => (
        <td className="border border-white/10 px-3 py-2" {...props}>
            {children}
        </td>
    ),
};

/**
 * File path regex patterns for Windows and Unix-like paths
 */
const FILE_PATH_PATTERNS = [
    // Windows paths: C:\Users\... or C:/Users/...
    /[A-Za-z]:[\\/][^\s<>"|?*]+/g,
    // Unix paths: /home/user/... or /Users/user/...
    /\/[^\s<>"|?*]+/g,
];

/**
 * Check if a string looks like a file path
 */
const isFilePath = (str: string): boolean => {
    // Windows path check
    if (/^[A-Za-z]:[\\/]/.test(str)) return true;
    // Unix path check (must have at least one directory separator and look like a file)
    if (/^\/[\w\-./]+\.[\w]+$/.test(str)) return true;
    if (/^\/[\w\-./]+$/.test(str) && str.includes("/")) return true;
    return false;
};

/**
 * Preprocess content to:
 * 1. Convert inline code (single backticks) to plain text
 * 2. Convert file paths to clickable markdown links
 * while preserving code blocks (triple backticks)
 */
const preprocessContent = (content: string): string => {
    // First, protect code blocks by replacing them with placeholders
    const codeBlockPlaceholders: string[] = [];
    let placeholderIndex = 0;

    // Replace code blocks with placeholders using split method
    // Split by ``` and process pairs
    const parts = content.split("```");
    let processedContent = "";
    for (let i = 0; i < parts.length; i++) {
        if (i % 2 === 1) {
            // This is inside a code block (odd index after split)
            const codeBlock = "```" + parts[i] + "```";
            const placeholder = `__CODE_BLOCK_${placeholderIndex}__`;
            codeBlockPlaceholders.push(codeBlock);
            placeholderIndex++;
            processedContent += placeholder;
        } else {
            // This is outside code blocks (even index)
            processedContent += parts[i];
        }
    }

    // Convert file paths to markdown links (before converting inline code)
    // Use a placeholder approach to avoid re-processing already converted links
    const filePathPlaceholders: Map<string, string> = new Map();
    let filePlaceholderIndex = 0;

    // Match sequences that look like file paths but not our placeholders
    // Use a more specific pattern that won't match placeholders
    processedContent = processedContent.replace(/[^\s<>\[\]()_`]+/g, (match) => {
        // Skip if it's already a markdown link or contains special chars
        if (match.startsWith("http") || match.startsWith("[") || match.includes("|")) {
            return match;
        }
        // Skip if it's a placeholder (starts with __)
        if (match.startsWith("__")) {
            return match;
        }
        // Check if it looks like a file path
        if (isFilePath(match)) {
            const placeholder = `__FILE_PATH_${filePlaceholderIndex}__`;
            // Create a markdown link with vscode-file protocol
            const link = `[${match}](vscode-file://${match.replace(/\\/g, "/")})`;
            filePathPlaceholders.set(placeholder, link);
            filePlaceholderIndex++;
            return placeholder;
        }
        return match;
    });

    // Restore file path placeholders with their markdown links first
    // This ensures links are not wrapped in inline code backticks
    filePathPlaceholders.forEach((link, placeholder) => {
        processedContent = processedContent.replace(placeholder, link);
    });

    // Now convert all inline code (single backticks) to plain text
    // Skip placeholders by checking for __ prefix
    processedContent = processedContent.replace(/`([^`]+)`/g, (match, content) => {
        // Skip if it's a placeholder
        if (content.startsWith("__")) {
            return match;
        }
        return content;
    });

    // Restore code blocks from placeholders
    // Special handling for markdown code blocks - extract content instead of preserving as code block
    codeBlockPlaceholders.forEach((codeBlock, index) => {
        const placeholder = `__CODE_BLOCK_${index}__`;
        // Check if this is a markdown code block (use multiline flag and more flexible pattern)
        const markdownMatch = codeBlock.match(/```markdown\s*\n([\s\S]*?)```/);
        if (markdownMatch) {
            // Extract the content and render as markdown
            processedContent = processedContent.replace(placeholder, markdownMatch[1]);
        } else {
            // Regular code block - restore as is
            processedContent = processedContent.replace(placeholder, codeBlock);
        }
    });

    return processedContent;
};

/**
 * Renders Markdown content with full formatting support using react-markdown
 */
export const MarkdownRenderer: React.FC<MarkdownRendererProps> = ({ content, className = "" }) => {
    const processedContent = useMemo(() => {
        const cached = getCachedContent(content);
        if (cached !== null) {
            return cached;
        }

        const result = preprocessContent(content);
        setCachedContent(content, result);
        return result;
    }, [content]);

    return (
        <div className={`text-sm leading-relaxed max-w-none ${className}`}>
            <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={customComponents}
                skipHtml={false}
            >
                {processedContent}
            </ReactMarkdown>
        </div>
    );
};

export default MarkdownRenderer;
