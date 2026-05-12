/**
 * OpenCode Text Part
 *
 * 文本消息部件组件 - 使用 Streamdown 渲染 Markdown（专为 AI 流式设计）
 * 替代 ReactMarkdown，解决流式输出时内容断裂问题
 *
 * @module components/OpenCode/parts/TextPart
 */

import React, { memo, useMemo, useCallback } from "react";
import { OpenCodeTextPart as TextPartType } from "../../../../shared/types/session";
import { Streamdown } from "streamdown";
import { cjk } from "@streamdown/cjk";
import { useVSCode } from "../../../hooks/useVSCode";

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
// Utility Functions
// ============================================================================

/**
 * Check if a string is an absolute file path
 * Supports Windows (C:\, D:\, etc.) and Unix (/) paths
 */
const isAbsolutePath = (str: string): boolean => {
    if (/^[A-Za-z]:[\\/]/.test(str)) return true;
    if (/^\/[^\s]/.test(str)) return true;
    return false;
};

// ============================================================================
// Streamdown Plugin Configuration
// ============================================================================

const streamdownPlugins = { cjk };

// ============================================================================
// Main Component
// ============================================================================

/**
 * TextPart 组件 - 使用 memo 优化性能
 * 只有当 part.text 变化时才重新渲染
 */
const TextPartComponent: React.FC<TextPartProps> = ({ part, isUser }) => {
    const { postMessage } = useVSCode();

    const handleFileClick = useCallback((filePath: string) => (e: React.MouseEvent) => {
        e.preventDefault();
        postMessage({ type: "openFile", filePath });
    }, [postMessage]);

    const hasMarkdown = useMemo(() => {
        return /(```|`|\*\*|\*|\[|\]|#{1,6}\s|^\|\s|^\s*[-*+]\s|^\s*\d+\.\s)/m.test(part.text);
    }, [part.text]);

    // Streamdown components for customization
    const components = useMemo(() => ({
        // Inline code — detect file paths and make clickable
        inlineCode: ({ children, ...props }: any) => {
            const content = String(children);
            if (isAbsolutePath(content)) {
                return (
                    <code
                        className="font-mono text-sm text-primary hover:underline cursor-pointer"
                        onClick={handleFileClick(content)}
                        title={`Click to open: ${content}`}
                        {...props}
                    >
                        {children}
                    </code>
                );
            }
            return <code className="font-mono text-sm" {...props}>{children}</code>;
        },
    }), [handleFileClick]);

    if (!hasMarkdown) {
        return (
            <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-foreground">
                {part.text}
            </p>
        );
    }

    return (
        <div className="text-sm leading-relaxed text-foreground [&_pre]:rounded-md [&_pre]:border [&_pre]:border-border [&_table]:border-collapse [&_th]:border [&_th]:border-border [&_th]:px-3 [&_th]:py-2 [&_td]:border [&_td]:border-border [&_td]:px-3 [&_td]:py-2 [&_blockquote]:border-l-4 [&_blockquote]:border-muted-foreground/30 [&_blockquote]:pl-4 [&_blockquote]:italic [&_blockquote]:text-muted-foreground">
            <Streamdown
                plugins={streamdownPlugins}
                components={components}
            >
                {part.text}
            </Streamdown>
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
