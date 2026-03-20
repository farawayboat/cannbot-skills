/**
 * OpenCode Text Part
 *
 * 文本消息部件组件 - 支持 Markdown 渲染和代码高亮
 *
 * @module components/OpenCode/parts/TextPart
 */

import React, { memo, useMemo } from "react";
import { OpenCodeTextPart as TextPartType } from "../../../../shared/types/session";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
	CodeBlock as ShikiCodeBlock,
	CodeBlockContainer,
	CodeBlockHeader,
	CodeBlockTitle,
	CodeBlockFilename,
	CodeBlockActions,
	CodeBlockCopyButton,
	CodeBlockContent,
} from "../../../ui/ai-elements/code-block";
import type { BundledLanguage } from "shiki";

// ============================================================================
// Types
// ============================================================================

export interface TextPartProps {
    /** 部件数据 */
    part: TextPartType;
    /** 是否是用户消息 */
    isUser?: boolean;
}

// ============================================================================
// Sub-Components
// ============================================================================

/**
 * 代码块组件 - 带语法高亮和复制按钮
 * 仅用于三个反引号包围的代码块
 */
interface CodeBlockProps {
    language: string;
    value: string;
}

const CodeBlock: React.FC<CodeBlockProps> = ({ language, value }) => {
    // 将语言字符串转换为 BundledLanguage 类型
    const lang = (language || "text") as BundledLanguage;

    return (
        <ShikiCodeBlock code={value} language={lang} className="my-4">
            <CodeBlockContainer language={lang}>
                <CodeBlockHeader>
                    <CodeBlockTitle>
                        <CodeBlockFilename>{language || "text"}</CodeBlockFilename>
                    </CodeBlockTitle>
                    <CodeBlockActions>
                        <CodeBlockCopyButton />
                    </CodeBlockActions>
                </CodeBlockHeader>
                <CodeBlockContent code={value} language={lang} />
            </CodeBlockContainer>
        </ShikiCodeBlock>
    );
};

// ============================================================================
// Main Component
// ============================================================================

/**
 * TextPart 组件 - 使用 memo 优化性能
 * 只有当 part.text 变化时才重新渲染
 */
const TextPartComponent: React.FC<TextPartProps> = ({ part, isUser }) => {
    // 检查内容是否包含 Markdown 语法
    const hasMarkdown = useMemo(() => {
        return /(```|`|\*\*|\*|\[|\])/g.test(part.text);
    }, [part.text]);

    // 使用 useMemo 缓存 Markdown 组件配置，避免每次渲染重新创建
    const markdownComponents = useMemo(() => ({
        // 代码块
        code({ node, inline, className, children, ...props }: any) {
            const match = /language-(\w+)/.exec(className || '');
            const language = match ? match[1] : '';
            const content = String(children).replace(/\n$/, '');

            // 检查是否是内联代码
            // 1. inline 属性为 true
            // 2. 或者 inline 为 undefined 且没有语言类名（通常是单反引号）
            const isInline = inline === true || (inline === undefined && !language && !content.includes('\n'));

            if (isInline) {
                return (
                    <code
                        className="px-1.5 py-0.5 mx-0.5 rounded-md bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-gray-100 font-mono text-sm"
                        {...props}
                    >
                        {content}
                    </code>
                );
            }

            // 三个反引号包围的代码块 - 使用代码高亮组件
            return <CodeBlock language={language} value={content} />;
        },

        // 段落
        p: ({ node, children, ...props }: any) => (
            <p className="mb-4 last:mb-0 text-sm leading-relaxed text-foreground" {...props}>
                {children}
            </p>
        ),

        // 标题
        h1: ({ node, children, ...props }: any) => (
            <h1 className="text-base font-bold mt-6 mb-4 text-foreground" {...props}>
                {children}
            </h1>
        ),
        h2: ({ node, children, ...props }: any) => (
            <h2 className="text-sm font-semibold mt-5 mb-3 text-foreground" {...props}>
                {children}
            </h2>
        ),
        h3: ({ node, children, ...props }: any) => (
            <h3 className="text-sm font-medium mt-4 mb-2 text-foreground" {...props}>
                {children}
            </h3>
        ),

        // 列表
        ul: ({ node, children, ...props }: any) => (
            <ul className="list-disc list-outside my-3 space-y-1 ml-4 text-foreground" {...props}>
                {children}
            </ul>
        ),
        ol: ({ node, children, ...props }: any) => (
            <ol className="list-decimal list-outside my-3 space-y-1 ml-4 text-foreground" {...props}>
                {children}
            </ol>
        ),
        li: ({ node, children, ...props }: any) => (
            <li className="ml-2" {...props}>
                {children}
            </li>
        ),

        // 强调和斜体
        strong: ({ node, children, ...props }: any) => (
            <strong className="font-bold text-foreground" {...props}>
                {children}
            </strong>
        ),
        em: ({ node, children, ...props }: any) => (
            <em className="italic text-foreground" {...props}>
                {children}
            </em>
        ),

        // 链接
        a: ({ node, children, href, ...props }: any) => (
            <a
                className="text-primary hover:underline"
                target="_blank"
                rel="noopener noreferrer"
                href={href}
                {...props}
            >
                {children}
            </a>
        ),

        // 引用块
        blockquote: ({ node, children, ...props }: any) => (
            <blockquote className="border-l-4 border-muted-foreground/30 pl-4 my-4 italic text-muted-foreground" {...props}>
                {children}
            </blockquote>
        ),

        // 分隔线
        hr: (props: any) => (
            <hr className="my-6 border-border" {...props} />
        ),

        // 表格
        table: ({ node, children, ...props }: any) => (
            <div className="my-4 overflow-x-auto">
                <table className="min-w-full border-collapse" {...props}>
                    {children}
                </table>
            </div>
        ),
        th: ({ node, children, ...props }: any) => (
            <th className="border border-border px-3 py-2 text-left text-sm font-medium text-foreground" {...props}>
                {children}
            </th>
        ),
        td: ({ node, children, ...props }: any) => (
            <td className="border border-border px-3 py-2 text-sm text-foreground" {...props}>
                {children}
            </td>
        ),
    }), []);

    // 如果没有 Markdown 语法，直接渲染纯文本
    if (!hasMarkdown) {
        return (
            <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-foreground">
                {part.text}
            </p>
        );
    }

    // 有 Markdown 语法，使用 Markdown 渲染
    return (
        <div className="prose prose-invert dark:prose-invert max-w-none">
            <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={markdownComponents}
            >
                {part.text}
            </ReactMarkdown>
        </div>
    );
};

/**
 * 自定义比较函数 - 只有当 part.text 变化时才重新渲染
 */
const areEqual = (prevProps: TextPartProps, nextProps: TextPartProps): boolean => {
    return prevProps.part.text === nextProps.part.text && prevProps.isUser === nextProps.isUser;
};

/**
 * 使用 memo 包装的 TextPart 组件
 */
export const TextPart = memo(TextPartComponent, areEqual);

export default TextPart;
