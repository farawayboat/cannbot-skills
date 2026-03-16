/**
 * TypewriterText Component
 *
 * Renders text with a typewriter effect, displaying characters one by one.
 *
 * @module components/Chat/JourneyTimeline/TypewriterText
 */

import React, { useState, useEffect, useRef } from "react";
import { MarkdownRenderer } from "./MarkdownRenderer";

interface TypewriterTextProps {
    content: string;
    className?: string;
    speed?: number; // milliseconds per character
    onComplete?: () => void;
    onUpdate?: () => void; // Called when content is updated (for auto-scroll)
    isActive?: boolean; // Whether this is the currently streaming message
}

/**
 * Renders text with a typewriter effect
 */
export const TypewriterText: React.FC<TypewriterTextProps> = ({
    content,
    className = "",
    speed = 20, // Slower speed for better readability
    onComplete,
    onUpdate,
    isActive = false,
}) => {
    const [displayedLength, setDisplayedLength] = useState(0);
    const contentRef = useRef(content);
    const isActiveRef = useRef(isActive);

    // Keep refs in sync
    useEffect(() => {
        contentRef.current = content;
        isActiveRef.current = isActive;
    }, [content, isActive]);

    // Reset displayed length when content changes significantly
    useEffect(() => {
        if (!isActive) {
            // Not active, show everything
            setDisplayedLength(content.length);
            return;
        }

        // If content grew, continue from current position
        if (content.length > displayedLength) {
            // Don't reset, continue typing
        } else if (content.length < displayedLength) {
            // Content shrank, reset
            setDisplayedLength(0);
        }
    }, [content, isActive, displayedLength]);

    // Typing animation
    useEffect(() => {
        if (!isActive) {
            setDisplayedLength(content.length);
            return;
        }

        const intervalId = setInterval(() => {
            setDisplayedLength((prev) => {
                const targetLength = contentRef.current.length;

                if (prev >= targetLength) {
                    // Done typing
                    onComplete?.();
                    return prev;
                }

                // Add multiple characters per tick for smoother effect
                const charsToAdd = Math.max(1, Math.floor(speed / 4));
                const nextLength = Math.min(prev + charsToAdd, targetLength);

                // Notify parent that content has been updated (for auto-scroll)
                if (nextLength > prev) {
                    onUpdate?.();
                }

                return nextLength;
            });
        }, speed);

        return () => clearInterval(intervalId);
    }, [isActive, speed, onComplete, onUpdate, content.length]);

    const displayedContent = content.slice(0, displayedLength);
    const isTyping = isActive && displayedLength < content.length;

    return (
        <div className={`relative ${className}`}>
            <MarkdownRenderer
                content={displayedContent}
                className="prose prose-invert max-w-none"
            />
            {isTyping && (
                <span className="inline-block w-2 h-5 bg-orange-500 ml-0.5 animate-pulse align-middle" />
            )}
        </div>
    );
};

export default TypewriterText;
