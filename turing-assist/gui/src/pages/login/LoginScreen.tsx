import { useState } from "react";
import { useContext } from "react";
import { useTheme } from "../../hooks/useTheme";
import { IdeMessengerContext } from "../../context/IdeMessenger";

interface LoginScreenProps {
  onLogin: () => void;
}

export default function LoginScreen({ onLogin }: LoginScreenProps) {
  const theme = useTheme();
  const ideMessenger = useContext(IdeMessengerContext);
  const [privacyAccepted, setPrivacyAccepted] = useState(false);

  const iconName = theme === "dark" ? "cann-assist-icon-white.png" : "cann-assist-icon-black.png";
  const iconSrc = window.vscMediaUrl
    ? `${window.vscMediaUrl}/cann-assist-logos/${iconName}`
    : `/cann-assist-logos/${iconName}`;

  const handlePrivacyLinkClick = () => {
    ideMessenger.post("cann-assist/openPrivacyPolicy", undefined);
  };

  const handleLoginClick = () => {
    if (privacyAccepted) {
      onLogin();
    }
  };

  return (
    <div className="login-container">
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
                CANN-ASSIST隐私声明
              </a>
            </span>
          </label>
        </div>

        <button
          onClick={handleLoginClick}
          className="login-button"
          disabled={!privacyAccepted}
        >
          用户登录
        </button>
      </div>
    </div>
  );
}
