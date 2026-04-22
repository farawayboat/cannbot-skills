/**
 * ContinueLastCard
 *
 * Surfaces the most recent unfinished Team session. Source of truth is the
 * extension's workspaceState, mirrored into `sessionStore` via
 * `lastSessionLoaded` / `teamStarted` messages. If the store has no record
 * the component renders nothing — callers don't need to guard.
 */

import React, { useEffect } from "react";
import { ArrowRight, FolderOpen, History as HistoryIcon, X } from "lucide-react";
import {
    ensureSessionListener,
    useSessionStore,
} from "../../stores/sessionStore";
import type { LastSessionRecord } from "../../../shared/types/marketplace";
import { relativeTime } from "../../utils/relativeTime";
import "./home.css";

export type LastSession = LastSessionRecord;

export interface ContinueLastCardProps {
    onContinue?: (session: LastSession) => void;
    /** Called after the user dismisses the card; defaults to sessionStore.clear("team"). */
    onDismiss?: (session: LastSession) => void;
}

function basename(path?: string): string {
    if (!path) return "";
    const normalized = path.replace(/[/\\]+$/, "");
    const parts = normalized.split(/[/\\]/);
    return parts[parts.length - 1] || normalized;
}

export const ContinueLastCard: React.FC<ContinueLastCardProps> = ({ onContinue, onDismiss }) => {
    const session = useSessionStore((s) => s.lastSession);
    const hydrating = useSessionStore((s) => s.hydrating);
    const requestLoad = useSessionStore((s) => s.requestLoad);
    const clear = useSessionStore((s) => s.clear);

    useEffect(() => {
        ensureSessionListener();
        // The extension pushes lastSessionLoaded on boot, but in case the webview
        // mounts after that push we ask again.
        if (hydrating) {
            requestLoad();
        }
    }, [hydrating, requestLoad]);

    if (!session) {
        return null;
    }

    const icon =
        session.teamIcon && session.teamIcon.length <= 4 ? session.teamIcon : "⏳";
    const displayName = session.teamDisplayName || session.teamName;
    const dirName = basename(session.directory);
    const stepText =
        session.step !== undefined && session.totalSteps !== undefined
            ? `步骤 ${session.step}/${session.totalSteps}`
            : session.step !== undefined
              ? `步骤 ${session.step}`
              : session.stepLabel;

    const handleDismiss = (e: React.MouseEvent) => {
        e.stopPropagation();
        if (onDismiss) {
            onDismiss(session);
        } else {
            clear("team");
        }
    };

    return (
        <div className="continue-card" role="status" aria-label="继续上次任务">
            <div className="continue-card__icon" aria-hidden="true">
                {icon}
            </div>
            <div className="continue-card__body">
                <div className="continue-card__title" title={displayName}>
                    继续 · {displayName}
                </div>
                <div className="continue-card__meta">
                    <span className="continue-card__meta-item">
                        <HistoryIcon size={12} aria-hidden="true" />
                        {relativeTime(session.startedAt)}
                    </span>
                    {dirName && (
                        <>
                            <span className="continue-card__meta-separator">·</span>
                            <span
                                className="continue-card__meta-item"
                                title={session.directory}
                            >
                                <FolderOpen size={12} aria-hidden="true" />
                                {dirName}
                            </span>
                        </>
                    )}
                    {stepText && (
                        <>
                            <span className="continue-card__meta-separator">·</span>
                            <span className="continue-card__meta-item">{stepText}</span>
                        </>
                    )}
                </div>
            </div>
            <button
                type="button"
                className="continue-card__cta"
                onClick={() => onContinue?.(session)}
            >
                继续
                <ArrowRight size={14} aria-hidden="true" />
            </button>
            <button
                type="button"
                className="continue-card__dismiss"
                aria-label="清除上次任务记录"
                title="清除"
                onClick={handleDismiss}
            >
                <X size={12} aria-hidden="true" />
            </button>
        </div>
    );
};

export default ContinueLastCard;
