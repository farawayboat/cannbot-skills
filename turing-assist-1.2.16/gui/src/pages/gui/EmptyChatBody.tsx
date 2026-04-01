import { useContext } from "react";
import { IdeMessengerContext } from "../../context/IdeMessenger";
import { useVscTheme } from "../../context/VscTheme";
import "../../pages/login/login.css";

export interface EmptyChatBodyProps {
  showOnboardingCard?: boolean;
}

export function EmptyChatBody({ showOnboardingCard }: EmptyChatBodyProps) {
  const { themeMode } = useVscTheme();
  const ideMessenger = useContext(IdeMessengerContext);

  const iconName = themeMode === "dark" ? "cannbot-icon-white.png" : "cannbot-icon-black.png";
  const iconSrc = window.vscMediaUrl
    ? `${window.vscMediaUrl}/cannbot-logos/${iconName}`
    : `/cannbot-logos/${iconName}`;

  return (
    <div className="login-container">
      <div className="login-content">
        <img
          src={iconSrc}
          alt="CANN"
          className="login-icon"
        />
        <p className="login-title">您好，我是您的智能编码助手</p>
      </div>
    </div>
  );
}