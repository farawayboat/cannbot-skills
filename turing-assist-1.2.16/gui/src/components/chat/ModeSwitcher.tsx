import React, { useContext } from "react";
import styled from "styled-components";
import { vscBackground, vscForeground, lightGray } from "..";
import { IdeMessengerContext } from "../../context/IdeMessenger";

export type ModeType = "default" | "claude" | "opencode";

interface ModeSwitcherProps {
  currentMode: ModeType;
  disabled?: boolean;
  onModeChange?: (mode: ModeType) => void;
  className?: string;
}

const MODES: Array<{ id: ModeType; label: string }> = [
  { id: "default", label: "默认" },
  { id: "opencode", label: "OpenCode CLI" },
  { id: "claude", label: "Claude CLI" },
];

const SwitcherContainer = styled.div<{ disabled: boolean }>`
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  background-color: rgba(255, 255, 255, 0.05);
  border-radius: 20px;
  opacity: ${(props) => (props.disabled ? 0.5 : 1)};
  pointer-events: ${(props) => (props.disabled ? "none" : "auto")};
  transition: opacity 0.2s ease;
`;

const ModeButton = styled.button<{ active: boolean }>`
  padding: 6px 16px;
  border-radius: 16px;
  font-size: 12px;
  font-weight: 500;
  border: none;
  background-color: ${(props) =>
    props.active ? "rgba(249, 115, 22, 0.15)" : "transparent"};
  color: ${(props) => (props.active ? "#fb923c" : lightGray)};
  cursor: pointer;
  transition: all 0.2s ease;

  &:hover:not(:disabled) {
    background-color: ${(props) =>
      props.active ? "rgba(249, 115, 22, 0.2)" : "rgba(255, 255, 255, 0.05)"};
    color: ${(props) => (props.active ? "#fb923c" : vscForeground)};
  }

  &:disabled {
    cursor: not-allowed;
  }
`;

export const ModeSwitcher: React.FC<ModeSwitcherProps> = ({
  currentMode,
  disabled = false,
  onModeChange,
  className = "",
}) => {
  const ideMessenger = useContext(IdeMessengerContext);

  const handleModeSwitch = async (mode: ModeType) => {
    if (disabled || mode === currentMode) return;

    console.log("[ModeSwitcher] 切换模式:", mode);

    if (mode === "default") {
      await ideMessenger.post("gui/switchToCannAssist", undefined);
    } else if (mode === "claude") {
      await ideMessenger.post("gui/switchToClaudeCode", undefined);
    } else if (mode === "opencode") {
      await ideMessenger.post("gui/switchToOpenCode", undefined);
    }

    onModeChange?.(mode);
  };

  return (
    <SwitcherContainer disabled={disabled} className={`mode-switcher ${className}`}>
      {MODES.map((mode) => (
        <ModeButton
          key={mode.id}
          active={currentMode === mode.id}
          onClick={() => handleModeSwitch(mode.id)}
          disabled={disabled}
          title={disabled ? "切换中..." : `切换到 ${mode.label}`}
        >
          {mode.label}
        </ModeButton>
      ))}
    </SwitcherContainer>
  );
};

export default ModeSwitcher;