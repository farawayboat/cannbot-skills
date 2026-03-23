/**
 * OpenCode File Part
 *
 * 文件附件部件组件
 * 用于渲染文件附件（PDF、代码文件等）
 *
 * @module components/OpenCode/parts/FilePart
 */

import React, { useState } from "react";
import { FileIcon, FileCode, FileText, X, ExternalLink } from "lucide-react";
import { cn } from "../../../../shared/utils/cn";
import { Dialog, DialogContent, DialogTitle } from "../../../ui/dialog";

// ============================================================================
// Types
// ============================================================================

/**
 * FilePartSource - 文件来源信息
 */
export interface FilePartSource {
    type: "file" | "symbol" | "resource";
    path?: string;
    text?: {
        value: string;
        start: number;
        end: number;
    };
}

export interface FilePartData {
    id: string;
    type: "file";
    messageID?: string;
    sessionID?: string;
    mime: string;
    filename?: string;
    url: string;
    source?: FilePartSource;
}

export interface FilePartProps {
    /** 部件数据 */
    part: FilePartData;
    /** 是否显示删除按钮 */
    showDelete?: boolean;
    /** 删除回调 */
    onDelete?: () => void;
}

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * 根据 MIME 类型获取图标
 */
function getFileIcon(mime: string): React.ReactNode {
    if (mime.startsWith("image/")) {
        return null; // 图片类型用缩略图显示
    }
    if (mime === "application/pdf") {
        return <FileText className="w-5 h-5 text-red-400" />;
    }
    if (mime.includes("json") || mime.includes("javascript") || mime.includes("typescript")) {
        return <FileCode className="w-5 h-5 text-blue-400" />;
    }
    return <FileIcon className="w-5 h-5 text-muted-foreground" />;
}

/**
 * 判断是否是图片
 */
function isImage(mime: string): boolean {
    return mime.startsWith("image/");
}

/**
 * 获取文件名显示
 */
function getDisplayName(filename?: string, url?: string): string {
    if (filename) return filename;
    if (url) {
        const parts = url.split("/");
        return parts[parts.length - 1] || "文件";
    }
    return "文件";
}

// ============================================================================
// Main Component
// ============================================================================

export const FilePart: React.FC<FilePartProps> = ({
    part,
    showDelete = false,
    onDelete
}) => {
    const [isDeleting, setIsDeleting] = useState(false);
    const [showPreview, setShowPreview] = useState(false);

    const { mime, filename, url } = part;
    const displayName = getDisplayName(filename, url);
    const imageType = isImage(mime);
    const icon = getFileIcon(mime);

    const handleDelete = async (e: React.MouseEvent) => {
        e.stopPropagation();
        if (!onDelete || isDeleting) return;
        setIsDeleting(true);
        try {
            await onDelete();
        } finally {
            setIsDeleting(false);
        }
    };

    // 图片类型：显示缩略图
    if (imageType) {
        return (
            <>
                <div className="group/thumb relative size-16 shrink-0">
                    {showDelete && (
                        <button
                            type="button"
                            onClick={handleDelete}
                            disabled={isDeleting}
                            className="absolute -right-1 -top-1 z-10 flex size-4 items-center justify-center rounded-full bg-destructive text-destructive-foreground opacity-0 shadow-sm transition-opacity hover:bg-destructive/90 group-hover/thumb:opacity-100 disabled:opacity-50"
                            title="移除附件"
                        >
                            <X className="size-2.5" />
                        </button>
                    )}
                    <button
                        type="button"
                        onClick={() => setShowPreview(true)}
                        className="size-full overflow-hidden rounded-lg border border-border bg-muted transition-colors hover:border-muted-foreground/30"
                    >
                        <img
                            src={url}
                            alt={displayName}
                            className="size-full object-cover"
                        />
                        {filename && (
                            <div className="absolute inset-x-0 bottom-0 bg-black/60 px-1 py-0.5 text-[9px] leading-tight text-white opacity-0 transition-opacity group-hover/thumb:opacity-100">
                                <span className="line-clamp-1">{displayName}</span>
                            </div>
                        )}
                    </button>
                </div>

                {/* 图片预览对话框 */}
                <Dialog open={showPreview} onOpenChange={setShowPreview}>
                    <DialogContent className="max-h-[90vh] max-w-4xl overflow-auto p-0">
                        <DialogTitle className="sr-only">{displayName}</DialogTitle>
                        <img
                            src={url}
                            alt={displayName}
                            className="max-h-[85vh] w-full object-contain"
                        />
                    </DialogContent>
                </Dialog>
            </>
        );
    }

    // 非图片类型：显示文件图标和名称
    return (
        <div className="group/file relative flex items-center gap-2 rounded-lg border border-border bg-muted/30 px-3 py-2 text-sm hover:bg-muted/50 transition-colors">
            {icon}
            <span className="flex-1 truncate font-mono text-xs">{displayName}</span>
            {url && (
                <a
                    href={url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-muted-foreground hover:text-foreground transition-colors"
                    title="在新窗口打开"
                >
                    <ExternalLink className="w-3.5 h-3.5" />
                </a>
            )}
            {showDelete && onDelete && (
                <button
                    type="button"
                    onClick={handleDelete}
                    disabled={isDeleting}
                    className="text-muted-foreground hover:text-destructive transition-colors disabled:opacity-50"
                    title="移除附件"
                >
                    <X className="w-3.5 h-3.5" />
                </button>
            )}
        </div>
    );
};

export default FilePart;
