import React, { useContext } from "react";
import styled from "styled-components";
import { vscForeground, vscInputBackground, defaultBorderRadius } from "..";
import { IdeMessengerContext } from "../../context/IdeMessenger";

type ModeType = "default" | "claude" | "opencode";

interface ModeSwitcherProps {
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

const SwitcherContainer = styled.div<{ disabled?: boolean }>`
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  opacity: ${(props) => (props.disabled ? 0.5 : 1)};
  pointer-events: ${(props) => (props.disabled ? "none" : "auto")};
`;

const ModeButton = styled.button<{ active: boolean }>`
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  font-size: 12px;
  font-weight: 500;
  border-radius: ${defaultBorderRadius};
  border: 1px solid
    ${(props) =>
      props.active ? "rgba(251, 146, 60, 0.3)" : "rgba(255, 255, 255, 0.1)"};
  background: ${(props) =>
    props.active ? "rgba(251, 146, 60, 0.2)" : "transparent"};
  color: ${(props) => (props.active ? "rgb(251, 146, 60)" : vscForeground)};
  cursor: pointer;
  transition: all 0.2s ease;

  &:hover:not(:disabled) {
    background: ${(props) =>
      props.active ? "rgba(251, 146, 60, 0.25)" : "rgba(255, 255, 255, 0.1)"};
    border-color: ${(props) =>
      props.active ? "rgba(251, 146, 60, 0.4)" : "rgba(255, 255, 255, 0.2)"};
  }

  &:disabled {
    opacity: 0.5;
    cursor: not-allowed;
  }
`;

export const ModeSwitcher: React.FC<ModeSwitcherProps> = ({
  currentMode,
  disabled = false,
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
      // 直接发送 opencode.connectAndCreateSession 消息
      // 这会切换到 Claude Code GUI 并自动创建 OpenCode 会话
      ideMessenger.post("opencode.connectAndCreateSession", undefined);
    }
  };

  return (
    <SwitcherContainer disabled={disabled} className={className}>
      {MODES.map((mode) => (
        <ModeButton
          key={mode.id}
          active={currentMode === mode.id}
          onClick={() => handleModeSwitch(mode.id)}
          disabled={disabled}
          title={disabled ? "切换中..." : `切换到 ${mode.label}`}
        >
          <span>{mode.icon}</span>
          <span>{mode.label}</span>
        </ModeButton>
      ))}
    </SwitcherContainer>
  );
};

export default ModeSwitcher;
