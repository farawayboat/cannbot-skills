/**
 * OpenCode Image Part
 *
 * 图片部件组件
 * 用于渲染图片附件
 *
 * @module components/OpenCode/parts/ImagePart
 */

import React, { useState } from "react";
import { X, ZoomIn, ExternalLink } from "lucide-react";
import { cn } from "../../../../shared/utils/cn";
import { Dialog, DialogContent, DialogTitle } from "../../../ui/dialog";

// ============================================================================
// Types
// ============================================================================

export interface ImagePartData {
    id: string;
    type: "image";
    messageID?: string;
    sessionID?: string;
    url: string;
    alt?: string;
    width?: number;
    height?: number;
}

export interface ImagePartProps {
    /** 部件数据 */
    part: ImagePartData;
    /** 是否显示删除按钮 */
    showDelete?: boolean;
    /** 删除回调 */
    onDelete?: () => void;
}

// ============================================================================
// Main Component
// ============================================================================

export const ImagePart: React.FC<ImagePartProps> = ({
    part,
    showDelete = false,
    onDelete
}) => {
    const [isDeleting, setIsDeleting] = useState(false);
    const [showPreview, setShowPreview] = useState(false);
    const [imageError, setImageError] = useState(false);

    const { url, alt } = part;
    const displayName = alt || "图片";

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

    const handleImageError = () => {
        setImageError(true);
    };

    // 图片加载失败时显示占位符
    if (imageError) {
        return (
            <div className="flex items-center gap-2 rounded-lg border border-border bg-muted/30 px-3 py-2 text-sm text-muted-foreground">
                <span className="text-xs">图片加载失败: {displayName}</span>
                {url && (
                    <a
                        href={url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-primary hover:underline"
                    >
                        查看原图
                    </a>
                )}
            </div>
        );
    }

    return (
        <>
            {/* 缩略图 */}
            <div className="group/thumb relative inline-block shrink-0">
                {showDelete && (
                    <button
                        type="button"
                        onClick={handleDelete}
                        disabled={isDeleting}
                        className="absolute -right-1 -top-1 z-10 flex size-5 items-center justify-center rounded-full bg-destructive text-destructive-foreground opacity-0 shadow-sm transition-opacity hover:bg-destructive/90 group-hover/thumb:opacity-100 disabled:opacity-50"
                        title="移除图片"
                    >
                        <X className="size-3" />
                    </button>
                )}
                <button
                    type="button"
                    onClick={() => setShowPreview(true)}
                    className="relative size-24 overflow-hidden rounded-lg border border-border bg-muted transition-all hover:border-muted-foreground/30 hover:shadow-md"
                >
                    <img
                        src={url}
                        alt={displayName}
                        onError={handleImageError}
                        className="size-full object-cover"
                    />
                    {/* 悬停时显示放大图标 */}
                    <div className="absolute inset-0 flex items-center justify-center bg-black/30 opacity-0 transition-opacity group-hover/thumb:opacity-100">
                        <ZoomIn className="size-5 text-white" />
                    </div>
                    {/* 文件名提示 */}
                    {alt && (
                        <div className="absolute inset-x-0 bottom-0 bg-black/60 px-2 py-1 text-[10px] leading-tight text-white opacity-0 transition-opacity group-hover/thumb:opacity-100">
                            <span className="line-clamp-1">{displayName}</span>
                        </div>
                    )}
                </button>
            </div>

            {/* 图片预览对话框 */}
            <Dialog open={showPreview} onOpenChange={setShowPreview}>
                <DialogContent className="max-h-[90vh] max-w-4xl overflow-auto p-0">
                    <DialogTitle className="sr-only">{displayName}</DialogTitle>
                    <div className="relative">
                        <img
                            src={url}
                            alt={displayName}
                            className="max-h-[85vh] w-full object-contain"
                        />
                        {/* 底部工具栏 */}
                        <div className="absolute inset-x-0 bottom-0 flex items-center justify-between bg-gradient-to-t from-black/60 to-transparent px-4 py-3">
                            <span className="text-sm text-white/90">{displayName}</span>
                            <a
                                href={url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="flex items-center gap-1 text-sm text-white/70 hover:text-white transition-colors"
                            >
                                <ExternalLink className="size-4" />
                                在新窗口打开
                            </a>
                        </div>
                    </div>
                </DialogContent>
            </Dialog>
        </>
    );
};

export default ImagePart;
