/**
 * ConversationItem Component
 *
 * Individual conversation card displaying title, preview,
 * timestamp, message count, and optional cost badge.
 * Styled to match Claude Code dark theme.
 *
 * @module components/History/ConversationItem
 */

import React, { useState, useCallback, useRef, useEffect } from "react";
import { Trash2, Pencil, Check, X, Info } from "lucide-react";
import type { ConversationListItem } from "../../types/history";

export interface ConversationItemProps {
    /** Conversation summary data */
    conversation: ConversationListItem;
    /** Whether this conversation is currently active */
    isActive?: boolean;
    /** Callback when conversation is clicked */
    onClick: (id: string) => void;
    /** Callback when delete is confirmed */
    onDelete: (id: string) => void;
    /** Callback when rename is confirmed */
    onRename?: (id: string, newTitle: string) => void;
    /** Callback when view details is clicked */
    onViewDetails?: (id: string, title: string) => void;
    /** Optional cost information */
    cost?: number;
    /** Whether to show message count badge (default: true) */
    showMessageCount?: boolean;
    /** Whether to show cost bar (default: true) */
    showCostBar?: boolean;
    /** Whether to show view details button (default: true) */
    showViewDetails?: boolean;
    /** Time format (default: 'relative') */
    timeFormat?: "relative" | "absolute";
}

/**
 * Format timestamp as relative time
 */
const formatRelativeTime = (timestamp: number): string => {
    const now = Date.now();
    const diff = now - timestamp;

    const seconds = Math.floor(diff / 1000);
    const minutes = Math.floor(seconds / 60);
    const hours = Math.floor(minutes / 60);
    const days = Math.floor(hours / 24);

    if (days > 0) return days === 1 ? "Yesterday" : `${days} days ago`;
    if (hours > 0) return hours === 1 ? "1 hour ago" : `${hours} hours ago`;
    if (minutes > 0) return minutes === 1 ? "1 min ago" : `${minutes} mins ago`;
    return "Just now";
};

/**
 * Format timestamp as absolute time (yyyy-mm-dd HH:mm)
 */
const formatAbsoluteTime = (timestamp: number): string => {
    const date = new Date(timestamp);
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    const hours = String(date.getHours()).padStart(2, "0");
    const minutes = String(date.getMinutes()).padStart(2, "0");
    return `${year}-${month}-${day} ${hours}:${minutes}`;
};

export const ConversationItem: React.FC<ConversationItemProps> = ({
    conversation,
    isActive = false,
    onClick,
    onDelete,
    onRename,
    onViewDetails,
    cost,
    showMessageCount = true,
    showCostBar = true,
    showViewDetails = true,
    timeFormat = "relative",
}) => {
    const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
    const [isEditing, setIsEditing] = useState(false);
    const [editTitle, setEditTitle] = useState(conversation.title);
    const inputRef = useRef<HTMLInputElement>(null);

    // Format time based on timeFormat prop
    const formattedTime =
        timeFormat === "absolute"
            ? formatAbsoluteTime(conversation.updatedAt)
            : formatRelativeTime(conversation.updatedAt);

    // 当进入编辑模式时，聚焦输入框并选中文本
    useEffect(() => {
        if (isEditing && inputRef.current) {
            inputRef.current.focus();
            inputRef.current.select();
        }
    }, [isEditing]);

    const handleClick = useCallback(() => {
        if (!isEditing) {
            onClick(conversation.id);
        }
    }, [onClick, conversation.id, isEditing]);

    const handleDeleteClick = useCallback((event: React.MouseEvent) => {
        event.stopPropagation();
        setShowDeleteConfirm(true);
    }, []);

    const handleConfirmDelete = useCallback(
        (event: React.MouseEvent) => {
            event.stopPropagation();
            onDelete(conversation.id);
            setShowDeleteConfirm(false);
        },
        [onDelete, conversation.id],
    );

    const handleCancelDelete = useCallback((event: React.MouseEvent) => {
        event.stopPropagation();
        setShowDeleteConfirm(false);
    }, []);

    const handleViewDetailsClick = useCallback(
        (event: React.MouseEvent) => {
            event.stopPropagation();
            onViewDetails?.(conversation.id, conversation.title);
        },
        [onViewDetails, conversation.id, conversation.title],
    );

    const handleEditClick = useCallback(
        (event: React.MouseEvent) => {
            event.stopPropagation();
            setEditTitle(conversation.title);
            setIsEditing(true);
            setShowDeleteConfirm(false);
        },
        [conversation.title],
    );

    const handleSaveEdit = useCallback(
        (event: React.MouseEvent) => {
            event.stopPropagation();
            const trimmedTitle = editTitle.trim();
            if (trimmedTitle && trimmedTitle !== conversation.title && onRename) {
                onRename(conversation.id, trimmedTitle);
            }
            setIsEditing(false);
        },
        [editTitle, conversation.id, conversation.title, onRename],
    );

    const handleCancelEdit = useCallback(
        (event: React.MouseEvent) => {
            event.stopPropagation();
            setEditTitle(conversation.title);
            setIsEditing(false);
        },
        [conversation.title],
    );

    const handleInputKeyDown = useCallback(
        (event: React.KeyboardEvent) => {
            event.stopPropagation();
            if (event.key === "Enter") {
                const trimmedTitle = editTitle.trim();
                if (trimmedTitle && trimmedTitle !== conversation.title && onRename) {
                    onRename(conversation.id, trimmedTitle);
                }
                setIsEditing(false);
            } else if (event.key === "Escape") {
                setEditTitle(conversation.title);
                setIsEditing(false);
            }
        },
        [editTitle, conversation.id, conversation.title, onRename],
    );

    const handleInputChange = useCallback((event: React.ChangeEvent<HTMLInputElement>) => {
        setEditTitle(event.target.value);
    }, []);

    return (
        <div
            onClick={handleClick}
            className={`
                group relative px-4 py-3
                border-b border-white/5
                cursor-pointer
                transition-colors duration-200
                ${isActive ? "bg-white/10" : "hover:bg-white/5"}
            `}
        >
            {/* Title & Preview */}
            <div className="flex flex-col gap-1 pr-16">
                {isEditing ? (
                    <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                        <input
                            ref={inputRef}
                            type="text"
                            value={editTitle}
                            onChange={handleInputChange}
                            onKeyDown={handleInputKeyDown}
                            className="flex-1 bg-zinc-800 text-white text-sm font-medium px-2 py-1 rounded border border-zinc-600 focus:border-blue-500 focus:outline-none"
                            placeholder="输入新标题"
                        />
                        <button
                            type="button"
                            onClick={handleSaveEdit}
                            className="p-1 text-green-400 hover:text-green-300"
                            title="保存"
                        >
                            <Check size={14} />
                        </button>
                        <button
                            type="button"
                            onClick={handleCancelEdit}
                            className="p-1 text-zinc-400 hover:text-zinc-300"
                            title="取消"
                        >
                            <X size={14} />
                        </button>
                    </div>
                ) : (
                    <>
                        <h3
                            className={`text-sm font-medium truncate ${isActive ? "text-white" : "text-white/90"}`}
                        >
                            {conversation.title}
                        </h3>
                        <p className="text-xs text-white/50 truncate">
                            {conversation.preview || "No preview available"}
                        </p>
                    </>
                )}
            </div>

            {/* Metadata Row */}
            <div className="flex items-center gap-3 mt-2 text-[11px]">
                {/* Time */}
                <span className="text-white/40">{formattedTime}</span>

                {/* Message Count Badge */}
                {showMessageCount && (
                    <span className="px-1.5 py-0.5 rounded bg-blue-500/20 text-blue-400 font-medium">
                        {conversation.messageCount} msgs
                    </span>
                )}

                {/* Usage/Cost Bar (Green Block) */}
                {showCostBar && cost !== undefined && cost > 0 && (
                    <div className="h-1.5 w-8 bg-green-900/30 rounded-full overflow-hidden">
                        <div
                            className="h-full bg-green-500 rounded-full"
                            style={{ width: `${Math.min(100, cost * 10)}%` }}
                        />
                    </div>
                )}
            </div>

            {/* Action Buttons (Right side) */}
            <div className="absolute right-4 top-1/2 -translate-y-1/2">
                {showDeleteConfirm ? (
                    <div
                        className="flex items-center gap-1 bg-zinc-800 rounded p-1 shadow-lg"
                        onClick={(e) => e.stopPropagation()}
                    >
                        <button
                            type="button"
                            onClick={handleConfirmDelete}
                            className="p-1 text-red-400 hover:text-red-300"
                            title="确认删除"
                        >
                            <Trash2 size={14} />
                        </button>
                        <button
                            type="button"
                            onClick={handleCancelDelete}
                            className="p-1 text-zinc-400 hover:text-zinc-300"
                            title="取消"
                        >
                            <X size={14} />
                        </button>
                    </div>
                ) : isEditing ? null : (
                    <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                        {/* View Details button */}
                        {onViewDetails && showViewDetails && (
                            <button
                                type="button"
                                onClick={handleViewDetailsClick}
                                className="p-1 text-zinc-400 hover:text-blue-400 transition-colors"
                                title="查看详情"
                            >
                                <Info size={14} />
                            </button>
                        )}
                        {/* Rename button */}
                        {onRename && (
                            <button
                                type="button"
                                onClick={handleEditClick}
                                className="p-1 text-zinc-400 hover:text-blue-400 transition-colors"
                                title="重命名"
                            >
                                <Pencil size={14} />
                            </button>
                        )}
                        {/* Delete button */}
                        <button
                            type="button"
                            onClick={handleDeleteClick}
                            className="p-1 text-zinc-400 hover:text-red-400 transition-colors"
                            title="删除"
                        >
                            <Trash2 size={14} />
                        </button>
                    </div>
                )}
            </div>
        </div>
    );
};

export default ConversationItem;
