import { useContext, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { IdeMessengerContext } from "../../context/IdeMessenger";
import { setLocalStorage } from "../../util/localStorage";
import LoginScreen from "./LoginScreen";
import "./login.css";

export default function LoginPage() {
  const navigate = useNavigate();
  const ideMessenger = useContext(IdeMessengerContext);

  const checkAuthAndRedirect = async () => {
    const result = await ideMessenger.request("getControlPlaneSessionInfo", {
      silent: true,
      useOnboarding: false,
    });

    if (result.status === "success" && result.content) {
      navigate("/", { replace: true });
      return true;
    }
    return false;
  };

  useEffect(() => {
    checkAuthAndRedirect();
  }, []);

  const handleLogin = async () => {
    setLocalStorage("privacyPolicyAccepted", true);

    const result = await ideMessenger.request("getControlPlaneSessionInfo", {
      silent: false,
      useOnboarding: false,
    });

    if (result.status === "success" && result.content) {
      navigate("/", { replace: true });
    }
  };

  return <LoginScreen onLogin={handleLogin} />;
}