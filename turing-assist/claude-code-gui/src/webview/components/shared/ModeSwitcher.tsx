/**
 * Mode Switcher Component
 *
 * Floating pill style switcher for switching between:
 * - Default (CANN-ASSIST)
 * - Claude CLI (Claude Code GUI)
 * - OpenCode CLI (OpenCode View)
 *
 * @module components/shared/ModeSwitcher
 */

import React from "react";
import { cn } from "../../../shared/utils/cn";
import { getVSCode } from "../../hooks/useVSCode";
import { useSessionManagerStore } from "../../stores/sessionManagerStore";
import { SessionMode } from "../../../shared/types/session";

export type ModeType = "default" | "claude" | "opencode";

export interface ModeSwitcherProps {
    currentMode: ModeType;
    disabled?: boolean;
    className?: string;
}

const MODES: Array<{
    id: ModeType;
    label: string;
}> = [
    { id: "default", label: "默认" },
    { id: "opencode", label: "OpenCode" },
    { id: "claude", label: "ClaudeCode" },
];

export const ModeSwitcher: React.FC<ModeSwitcherProps> = ({
    currentMode,
    disabled = false,
    className,
}) => {
    const vscodeApi = getVSCode();

    const handleModeSwitch = (mode: ModeType) => {
        if (disabled || mode === currentMode) return;

        if (mode === "default") {
            vscodeApi?.postMessage({ type: "switchToCannAssist" });
        } else if (mode === "claude") {
            // createNewSession 内部会处理模式切换
            useSessionManagerStore.getState().createNewSession(SessionMode.CLAUDE_CODE);
        } else if (mode === "opencode") {
            useSessionManagerStore.getState().createNewSession(SessionMode.OPENCODE);
        }
    };

    return (
        <div
            className={cn(
                "flex items-center gap-1 text-xs",
                disabled && "opacity-50 pointer-events-none",
                className,
            )}
        >
            {MODES.map((mode) => {
                const isActive = currentMode === mode.id;
                return (
                    <button
                        key={mode.id}
                        type="button"
                        onClick={() => handleModeSwitch(mode.id)}
                        disabled={disabled}
                        className={cn(
                            "px-3 py-1 rounded-full transition-all duration-200 cursor-pointer",
                            "focus:outline-none focus-visible:ring-1 focus-visible:ring-orange-400",
                            isActive
                                ? "bg-orange-500/15 text-orange-400"
                                : "text-white/50 hover:text-white/80 hover:bg-white/5",
                        )}
                        title={disabled ? "切换中..." : `切换到 ${mode.label}`}
                    >
                        {mode.label}
                    </button>
                );
            })}
        </div>
    );
};

export default ModeSwitcher;
