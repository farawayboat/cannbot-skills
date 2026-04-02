import { useContext, useState } from "react";
import { IdeMessengerContext } from "../../context/IdeMessenger";
import { useVscTheme } from "../../context/VscTheme";

interface LoginScreenProps {
  onLogin: () => void;
}

export default function LoginScreen({ onLogin }: LoginScreenProps) {
  const { themeMode } = useVscTheme();
  const ideMessenger = useContext(IdeMessengerContext);
  const [privacyAccepted, setPrivacyAccepted] = useState(false);

  const iconName = themeMode === "dark" ? "cannbot-icon-white.png" : "cannbot-icon-black.png";
  const iconSrc = window.vscMediaUrl
    ? `${window.vscMediaUrl}/cannbot-logos/${iconName}`
    : `/cannbot-logos/${iconName}`;

  const handlePrivacyLinkClick = () => {
    ideMessenger.post("cannbot/openPrivacyPolicy", undefined);
  };

  const handleLoginClick = () => {
    if (privacyAccepted) {
      onLogin();
    }
  };

  return (
    <div className={`login-container login-theme-${themeMode}`}>
      <div className="login-content">
        <img
          src={iconSrc}
          alt="CANN"
          className="login-icon"
        />
        <p className="login-title">您好，我是您的智能编码助手</p>

        <div className="login-privacy-section">
          <label className="login-privacy-label">
            <input
              type="checkbox"
              checked={privacyAccepted}
              onChange={(e) => setPrivacyAccepted(e.target.checked)}
              className="login-privacy-checkbox"
            />
            <span className="login-privacy-text">
              我已阅读并同意
              <a
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  handlePrivacyLinkClick();
                }}
                className="login-privacy-link"
              >
                CANNBot隐私声明
              </a>
            </span>
          </label>
        </div>

        <button
          onClick={handleLoginClick}
          className="login-button"
          disabled={!privacyAccepted}
        >
          登录
        </button>
      </div>
    </div>
  );
}