/**
 * EmptyState Component
 *
 * Displays the empty state when no messages are present.
 * Uses login page style layout.
 *
 * @module components/Chat/JourneyTimeline/EmptyState
 */

import React from "react";
import logoBlack from "../../../assets/cann-assist-icon-black.png";
import logoWhite from "../../../assets/cann-assist-icon-white.png";
import { useTheme } from "../../../hooks/useTheme";
import "./EmptyState.css";

interface EmptyStateProps {
    onAction?: (prompt: string) => void;
}

/**
 * Empty state component shown when no messages exist
 */
export const EmptyState: React.FC<EmptyStateProps> = ({ onAction }) => {
    const { theme } = useTheme();

    const logoSrc = theme === "dark" ? logoWhite : logoBlack;

    return (
        <div className="empty-state-container">
            <div className="empty-state-content">
                <img
                    src={logoSrc}
                    alt="CANN-ASSIST"
                    className="empty-state-icon"
                />
                <p className="empty-state-title">您好，我是您的智能编码助手</p>
            </div>
        </div>
    );
};

export default EmptyState;