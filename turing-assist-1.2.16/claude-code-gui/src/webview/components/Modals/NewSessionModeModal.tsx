/**
 * New Session Mode Modal
 *
 * 新建会话模式选择对话框
 * 用于用户选择 Claude Code 或 OpenCode 模式
 *
 * @module components/Modals/NewSessionModeModal
 */

import React from "react";
import { X, Bot, Cpu } from "lucide-react";
import { SessionMode } from "../../../shared/types/session";
import { cn } from "../../../shared/utils/cn";

// ============================================================================
// Types
// ============================================================================

export interface NewSessionModeModalProps {
    /** 是否显示 */
    isOpen: boolean;
    /** 关闭回调 */
    onClose: () => void;
    /** 选择模式回调 */
    onSelectMode: (mode: SessionMode) => void;
    /** 默认模式 */
    defaultMode?: SessionMode;
}

// ============================================================================
// Mode Option Component
// ============================================================================

interface ModeOptionProps {
    mode: SessionMode;
    title: string;
    description: string;
    icon: React.ReactNode;
    selected?: boolean;
    onClick: () => void;
}

const ModeOption: React.FC<ModeOptionProps> = ({
    mode,
    title,
    description,
    icon,
    selected = false,
    onClick,
}) => {
    return (
        <button
            onClick={onClick}
            className={cn(
                "w-full text-left p-4 rounded-xl border-2 transition-all duration-200",
                "hover:border-primary/50 hover:bg-muted/50",
                selected
                    ? "border-primary bg-primary/5"
                    : "border-border/50",
            )}
        >
            <div className="flex items-start gap-3">
                <div
                    className={cn(
                        "p-2.5 rounded-lg",
                        selected ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground",
                    )}
                >
                    {icon}
                </div>
                <div className="flex-1 min-w-0">
                    <div className="font-semibold text-sm mb-1">{title}</div>
                    <div className="text-xs text-muted-foreground">{description}</div>
                </div>
                {selected && (
                    <div className="w-5 h-5 rounded-full bg-primary flex items-center justify-center">
                        <svg
                            className="w-3 h-3 text-primary-foreground"
                            fill="none"
                            stroke="currentColor"
                            viewBox="0 0 24 24"
                        >
                            <path
                                strokeLinecap="round"
                                strokeLinejoin="round"
                                strokeWidth={3}
                                d="M5 13l4 4L19 7"
                            />
                        </svg>
                    </div>
                )}
            </div>
        </button>
    );
};

// ============================================================================
// Main Component
// ============================================================================

export const NewSessionModeModal: React.FC<NewSessionModeModalProps> = ({
    isOpen,
    onClose,
    onSelectMode,
    defaultMode = SessionMode.CLAUDE_CODE,
}) => {
    const [selectedMode, setSelectedMode] = React.useState<SessionMode>(defaultMode);

    // 重置选择状态当对话框打开时
    React.useEffect(() => {
        if (isOpen) {
            setSelectedMode(defaultMode);
        }
    }, [isOpen, defaultMode]);

    const handleSelect = (mode: SessionMode) => {
        setSelectedMode(mode);
    };

    const handleConfirm = () => {
        onSelectMode(selectedMode);
        onClose();
    };

    const handleBackdropClick = (e: React.MouseEvent<HTMLDivElement>) => {
        if (e.target === e.currentTarget) {
            onClose();
        }
    };

    // 处理键盘事件
    React.useEffect(() => {
        const handleEscape = (e: KeyboardEvent) => {
            if (e.key === "Escape" && isOpen) {
                onClose();
            }
        };

        const handleEnter = (e: KeyboardEvent) => {
            if (e.key === "Enter" && isOpen && !e.shiftKey) {
                e.preventDefault();
                handleConfirm();
            }
        };

        window.addEventListener("keydown", handleEscape);
        window.addEventListener("keydown", handleEnter);

        return () => {
            window.removeEventListener("keydown", handleEscape);
            window.removeEventListener("keydown", handleEnter);
        };
    }, [isOpen, onClose]);

    if (!isOpen) return null;

    return (
        <div
            onClick={handleBackdropClick}
            className={cn(
                "fixed inset-0 z-50 flex items-center justify-center p-4",
                "bg-black/50 backdrop-blur-sm",
            )}
        >
            <div
                className={cn(
                    "w-full max-w-lg bg-background rounded-2xl shadow-xl",
                    "border border-border",
                    "animate-in fade-in-0 zoom-in-95 duration-200",
                )}
            >
                {/* 头部 */}
                <div className="flex items-center justify-between p-6 border-b border-border">
                    <div>
                        <h2 className="text-lg font-semibold">选择会话模式</h2>
                        <p className="text-sm text-muted-foreground mt-1">
                            选择您想要使用的 AI 编程助手模式
                        </p>
                    </div>
                    <button
                        onClick={onClose}
                        className={cn(
                            "p-2 rounded-lg",
                            "hover:bg-muted",
                            "transition-colors",
                        )}
                    >
                        <X className="w-5 h-5 text-muted-foreground" />
                    </button>
                </div>

                {/* 内容 */}
                <div className="p-6 space-y-3">
                    <ModeOption
                        mode={SessionMode.CLAUDE_CODE}
                        title="Claude Code"
                        description="Anthropic Claude 的官方 CLI，强大的代码理解和生成能力"
                        icon={<Cpu className="w-5 h-5" />}
                        selected={selectedMode === SessionMode.CLAUDE_CODE}
                        onClick={() => handleSelect(SessionMode.CLAUDE_CODE)}
                    />
                    <ModeOption
                        mode={SessionMode.OPENCODE}
                        title="OpenCode"
                        description="开源的 AI 编程代理，支持多种 AI 模型和自定义工作流"
                        icon={<Bot className="w-5 h-5" />}
                        selected={selectedMode === SessionMode.OPENCODE}
                        onClick={() => handleSelect(SessionMode.OPENCODE)}
                    />
                </div>

                {/* 底部按钮 */}
                <div className="flex items-center justify-between p-6 border-t border-border">
                    <div className="text-xs text-muted-foreground">
                        提示: 您可以随时切换模式
                    </div>
                    <div className="flex items-center gap-2">
                        <button
                            onClick={onClose}
                            className={cn(
                                "px-4 py-2 rounded-lg text-sm font-medium",
                                "bg-muted text-muted-foreground",
                                "hover:bg-muted/80",
                                "transition-colors",
                            )}
                        >
                            取消
                        </button>
                        <button
                            onClick={handleConfirm}
                            className={cn(
                                "px-4 py-2 rounded-lg text-sm font-medium",
                                "bg-primary text-primary-foreground",
                                "hover:bg-primary/90",
                                "transition-colors",
                            )}
                        >
                            确认
                        </button>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default NewSessionModeModal;
