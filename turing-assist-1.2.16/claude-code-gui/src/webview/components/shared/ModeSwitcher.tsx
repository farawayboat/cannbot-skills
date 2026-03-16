/**
 * Mode Switcher Component
 *
 * Three mode buttons for switching between:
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
    icon: string;
}> = [
    { id: "default", label: "默认", icon: "🚀" },
    { id: "claude", label: "Claude CLI", icon: "🤖" },
    { id: "opencode", label: "OpenCode CLI", icon: "⚡" },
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
            // 直接切换到 Claude Code 模式
            useSessionManagerStore.getState().switchMode(SessionMode.CLAUDE_CODE);
            useSessionManagerStore.getState().createNewSession(SessionMode.CLAUDE_CODE);
        } else if (mode === "opencode") {
            // 切换到 OpenCode 模式（Claude Code GUI 的一个子模式）
            // 这会自动触发 OpenCode 会话创建
            useSessionManagerStore.getState().switchMode(SessionMode.OPENCODE);
            useSessionManagerStore.getState().createNewSession(SessionMode.OPENCODE);
        }
    };

    return (
        <div className={cn("flex items-center gap-1 px-2 py-1", className)}>
            {MODES.map((mode) => (
                <button
                    key={mode.id}
                    type="button"
                    onClick={() => handleModeSwitch(mode.id)}
                    disabled={disabled}
                    className={cn(
                        "flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-all duration-200 border",
                        disabled && "opacity-50 cursor-not-allowed pointer-events-none",
                        currentMode === mode.id
                            ? "bg-orange-500/20 text-orange-400 border-orange-500/30"
                            : "text-white/70 hover:bg-white/10 hover:text-white border-white/10 hover:border-white/20",
                    )}
                    title={disabled ? "切换中..." : `切换到 ${mode.label}`}
                >
                    <span>{mode.icon}</span>
                    <span>{mode.label}</span>
                </button>
            ))}
        </div>
    );
};

export default ModeSwitcher;
