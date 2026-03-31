import React, { useContext } from "react";
import styled from "styled-components";
import { IdeMessengerContext } from "../../context/IdeMessenger";
import { vscBackground, vscForeground } from "../index";

export type ModeType = "default" | "claude" | "opencode";

interface ModeSwitcherProps {
  currentMode: ModeType;
  disabled?: boolean;
  onModeChange?: (mode: ModeType) => void;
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

const SwitcherContainer = styled.div<{ disabled?: boolean }>`
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  opacity: ${(props) => (props.disabled ? 0.5 : 1)};
  pointer-events: ${(props) => (props.disabled ? "none" : "auto")};
`;

const PillButton = styled.button<{ active: boolean }>`
  padding: 2px 8px;
  border: none;
  border-radius: 6px;
  background: ${(props) =>
    props.active ? "rgba(249, 115, 22, 0.15)" : "transparent"};
  color: ${(props) =>
    props.active ? "rgb(249, 115, 22)" : vscForeground};
  cursor: pointer;
  transition: all 0.2s ease;
  outline: none;
  box-shadow: none;
  font-size: 11px;

  &:hover:not(:disabled) {
    color: ${(props) =>
      props.active ? "rgb(249, 115, 22)" : vscForeground};
    background: ${(props) =>
      props.active ? "rgba(249, 115, 22, 0.15)" : "rgba(255, 255, 255, 0.05)"};
  }

  &:focus-visible {
    box-shadow: 0 0 0 1px rgb(249, 115, 22);
  }

  &:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }
`;

export const ModeSwitcher: React.FC<ModeSwitcherProps> = ({
  currentMode,
  disabled = false,
  onModeChange,
  className,
}) => {
  const ideMessenger = useContext(IdeMessengerContext);

  const handleModeSwitch = (mode: ModeType) => {
    if (disabled || mode === currentMode) return;

    if (mode === "default") {
      ideMessenger.post("switchToCannAssist", undefined);
    } else if (mode === "claude") {
      ideMessenger.post("switchToClaudeGui", undefined);
    } else if (mode === "opencode") {
      ideMessenger.post("opencode.connectAndCreateSession", undefined);
    }

    onModeChange?.(mode);
  };

  return (
    <SwitcherContainer disabled={disabled} className={className}>
      {MODES.map((mode) => (
        <PillButton
          key={mode.id}
          active={currentMode === mode.id}
          onClick={() => handleModeSwitch(mode.id)}
          disabled={disabled}
          title={disabled ? "切换中..." : `切换到 ${mode.label}`}
        >
          {mode.label}
        </PillButton>
      ))}
    </SwitcherContainer>
  );
};

export default ModeSwitcher;