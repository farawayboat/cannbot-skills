/**
 * TimelineNode Component
 *
 * Displays a timeline node with time label and connector line.
 *
 * @module components/Chat/JourneyTimeline/TimelineNode
 */

import React from "react";

interface TimelineNodeProps {
    timestamp?: number;
    isFirst?: boolean;
    isLast?: boolean;
    isActive?: boolean;
    isCompleted?: boolean;
    nodeType?: "default" | "assistant" | "tool" | "message";
}

export const TimelineNode: React.FC<TimelineNodeProps> = ({
    isActive = false,
    isCompleted = false,
    nodeType = "default",
}) => {

    // Node color based on state and type
    const getNodeStyles = () => {
        if (isActive) {
            return "bg-orange-500 border-orange-400 shadow-[0_0_12px_rgba(249,115,22,0.5)]";
        }
        if (isCompleted) {
            return "bg-green-500 border-green-400";
        }
        switch (nodeType) {
            case "assistant":
                return "bg-blue-500 border-blue-400";
            case "tool":
                return "bg-purple-500 border-purple-400";
            case "message":
                return "bg-cyan-500 border-cyan-400";
            default:
                return "bg-white/30 border-white/20";
        }
    };

    // Node shape based on type
    const getNodeShape = () => {
        switch (nodeType) {
            case "assistant":
                return "rounded-lg rotate-45";
            case "tool":
                return "rounded-full";
            case "message":
                return "rounded-none rotate-45";
            default:
                return "rounded-full";
        }
    };

    return (
        <div className="flex flex-col items-center relative">
            {/* Node - time label removed */}
            <div
                className={`
                    w-3 h-3 border-2 transition-all duration-300
                    ${getNodeStyles()}
                    ${getNodeShape()}
                `}
            />
        </div>
    );
};

export default TimelineNode;
