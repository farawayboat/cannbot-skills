/**
 * OpenCode Prompt Attachment Preview
 *
 * 附件预览组件 - 在输入框上方显示已添加的附件
 * 支持图片缩略图和文件图标显示
 *
 * @module components/OpenCode/PromptAttachmentPreview
 */

import React, { useMemo } from "react";
import { FileIcon, XIcon, AlertTriangleIcon, FileTextIcon, CodeIcon } from "lucide-react";
import { cn } from "../../../shared/utils/cn";
import type { OpenCodeInputAttachment, FileCategory } from "../../../shared/types/session";

// ============================================================================
// Constants
// ============================================================================

/** 缩略图尺寸 */
const THUMBNAIL_SIZE = 64; // 16 * 4 = 64px

// ============================================================================
// Types
// ============================================================================

export interface PromptAttachmentPreviewProps {
    /** 附件列表 */
    attachments: OpenCodeInputAttachment[];
    /** 删除附件回调 */
    onRemove: (id: string) => void;
    /** 当前模型是否支持图片 */
    supportsImages?: boolean;
    /** 当前模型是否支持 PDF */
    supportsPdf?: boolean;
    /** 当前模型是否支持文档文件 */
    supportsDocuments?: boolean;
    /** 当前模型是否支持代码文件 */
    supportsCode?: boolean;
    /** 容器类名 */
    className?: string;
}

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 判断是否为图片类型
 */
function isImageType(mediaType?: string): boolean {
    return mediaType?.startsWith("image/") ?? false;
}

/**
 * 判断是否为 PDF 类型
 */
function isPdfType(mediaType?: string): boolean {
    return mediaType === "application/pdf";
}

/**
 * 根据扩展名获取文件图标类型
 */
function getFileIconByExtension(filename?: string): React.ReactNode {
    const ext = filename?.split(".").pop()?.toLowerCase();
    const codeExtensions = ["ts", "tsx", "js", "jsx", "py", "rb", "go", "rs", "java", "c", "cpp", "h", "hpp", "cs", "swift", "kt", "scala", "php", "sh", "bash", "zsh", "sql"];

    if (ext && codeExtensions.includes(ext)) {
        return <CodeIcon className="size-5 text-blue-400/70" />;
    }
    return <FileTextIcon className="size-5 text-white/50" />;
}

// ============================================================================
// Main Component
// ============================================================================

export const PromptAttachmentPreview: React.FC<PromptAttachmentPreviewProps> = ({
    attachments,
    onRemove,
    supportsImages,
    supportsPdf,
    supportsDocuments,
    supportsCode,
    className,
}) => {
    // 检查是否有不支持的文件类型
    const warning = useMemo(() => {
        if (attachments.length === 0) return null;

        const unsupported: string[] = [];

        for (const file of attachments) {
            const category = file.category;
            const mediaType = file.mediaType;

            // 根据分类检查支持情况
            if (category === "image" || isImageType(mediaType)) {
                if (supportsImages === false && !unsupported.includes("图片")) {
                    unsupported.push("图片");
                }
            } else if (category === "pdf" || isPdfType(mediaType)) {
                if (supportsPdf === false && !unsupported.includes("PDF")) {
                    unsupported.push("PDF");
                }
            } else if (category === "document") {
                if (supportsDocuments === false && !unsupported.includes("文档")) {
                    unsupported.push("文档");
                }
            } else if (category === "code") {
                if (supportsCode === false && !unsupported.includes("代码")) {
                    unsupported.push("代码");
                }
            } else if (category === "unknown") {
                // 未知类型文件
                const ext = file.filename?.split(".").pop()?.toLowerCase();
                if (!unsupported.includes(`.${ext}`)) {
                    unsupported.push(`.${ext || "未知"}`);
                }
            }
        }

        if (unsupported.length === 0) return null;
        return `当前模型可能不支持 ${unsupported.join("、")} 文件`;
    }, [attachments, supportsImages, supportsPdf, supportsDocuments, supportsCode]);

    if (attachments.length === 0) return null;

    return (
        <div className={cn("space-y-1.5 p-2", className)}>
            {/* 附件网格 */}
            <div className="flex flex-wrap gap-2">
                {attachments.map((file) => {
                    const isImage = isImageType(file.mediaType);
                    const category = file.category;

                    return (
                        <div
                            key={file.id}
                            className="group/preview relative shrink-0 overflow-hidden rounded-lg border border-white/10 bg-black/20"
                            style={{ width: THUMBNAIL_SIZE, height: THUMBNAIL_SIZE }}
                        >
                            {isImage ? (
                                // 图片缩略图
                                <img
                                    src={file.url}
                                    alt={file.filename ?? "附件"}
                                    className="size-full object-cover"
                                />
                            ) : category === "pdf" ? (
                                // PDF 图标
                                <div className="flex size-full flex-col items-center justify-center gap-0.5">
                                    <FileTextIcon className="size-5 text-red-400/70" />
                                    <span className="max-w-[56px] truncate px-0.5 text-[8px] text-white/50">
                                        {file.filename ?? "PDF"}
                                    </span>
                                </div>
                            ) : category === "code" ? (
                                // 代码文件图标
                                <div className="flex size-full flex-col items-center justify-center gap-0.5">
                                    <CodeIcon className="size-5 text-blue-400/70" />
                                    <span className="max-w-[56px] truncate px-0.5 text-[8px] text-white/50">
                                        {file.filename ?? "代码"}
                                    </span>
                                </div>
                            ) : (
                                // 其他文件图标
                                <div className="flex size-full flex-col items-center justify-center gap-0.5">
                                    {getFileIconByExtension(file.filename)}
                                    <span className="max-w-[56px] truncate px-0.5 text-[8px] text-white/50">
                                        {file.filename ?? "文件"}
                                    </span>
                                </div>
                            )}

                            {/* 删除按钮 */}
                            <button
                                type="button"
                                onClick={() => onRemove(file.id)}
                                className="absolute right-0.5 top-0.5 flex size-4 items-center justify-center rounded-full bg-black/60 text-white opacity-0 transition-opacity hover:bg-black/80 group-hover/preview:opacity-100"
                                title="删除附件"
                            >
                                <XIcon className="size-2.5" />
                            </button>
                        </div>
                    );
                })}
            </div>

            {/* 不支持警告 */}
            {warning && (
                <div className="flex items-center gap-1.5 text-[11px] text-yellow-500">
                    <AlertTriangleIcon className="size-3 shrink-0" />
                    <span>{warning}</span>
                </div>
            )}
        </div>
    );
};

export default PromptAttachmentPreview;
