/**
 * EmptyState Component
 *
 * Displays the empty state when no messages are present.
 * Uses login page style layout.
 *
 * @module components/Chat/JourneyTimeline/EmptyState
 */

import React, { useState } from "react";
import { AlertTriangle, Check, Copy, Loader2 } from "lucide-react";
import logoBlack from "../../../assets/cann-assist-icon-black.png";
import logoWhite from "../../../assets/cann-assist-icon-white.png";
import { useTheme } from "../../../hooks/useTheme";
import "./EmptyState.css";

interface EmptyStateProps {
    onAction?: (prompt: string) => void;
    claudeCliStatus?: {
        installed: boolean | null;
        checking: boolean;
    };
    onRecheckCli?: () => void;
}

/**
 * Empty state component shown when no messages exist
 */
export const EmptyState: React.FC<EmptyStateProps> = ({ claudeCliStatus, onRecheckCli }) => {
    const { theme } = useTheme();
    const logoSrc = theme === "dark" ? logoWhite : logoBlack;
    const [copied, setCopied] = useState(false);

    const handleCopy = async () => {
        await navigator.clipboard.writeText("npm install -g @anthropic-ai/claude-code");
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
    };

    const { installed, checking } = claudeCliStatus || { installed: null, checking: false };

    return (
        <div className="empty-state-container">
            <div className="empty-state-content">
                <img src={logoSrc} alt="CANN-ASSIST" className="empty-state-icon" />
                <p className="empty-state-title">您好，我是您的智能编码助手</p>

                {/* 检测中 */}
                {checking && (
                    <div className="cli-status cli-status-checking">
                        <Loader2 className="cli-status-icon spinning" size={14} />
                        <span>正在检测 Claude CLI...</span>
                    </div>
                )}

                {/* 未安装 - 显示安装提示 */}
                {!checking && installed === false && (
                    <div className="cli-status cli-status-not-installed">
                        <AlertTriangle className="cli-status-icon" size={14} />
                        <span>Claude CLI 未安装</span>
                        <code className="cli-install-cmd">
                            npm install -g @anthropic-ai/claude-code
                        </code>
                        <button
                            type="button"
                            onClick={handleCopy}
                            className="cli-action-btn"
                            title="复制命令"
                        >
                            {copied ? <Check size={12} /> : <Copy size={12} />}
                        </button>
                        {onRecheckCli && (
                            <button
                                type="button"
                                onClick={onRecheckCli}
                                className="cli-action-btn cli-recheck"
                            >
                                重新检测
                            </button>
                        )}
                    </div>
                )}
            </div>
        </div>
    );
};

export default EmptyState;
