import { useTheme } from "../../hooks/useTheme";

interface LoginScreenProps {
  onLogin: () => void;
}

export default function LoginScreen({ onLogin }: LoginScreenProps) {
  const theme = useTheme();

  const iconName = theme === "dark" ? "cann-assist-icon-white.png" : "cann-assist-icon-black.png";
  const iconSrc = window.vscMediaUrl
    ? `${window.vscMediaUrl}/cann-assist-logos/${iconName}`
    : `/cann-assist-logos/${iconName}`;

  return (
    <div className="login-container">
      <div className="login-content">
        <img
          src={iconSrc}
          alt="CANN"
          className="login-icon"
        />
        <p className="login-title">您好，我是您的智能编码助手</p>
        <button onClick={onLogin} className="login-button">
          用户登录 
        </button>
      </div>
    </div>
  );
}
