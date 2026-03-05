import { useContext, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { IdeMessengerContext } from "../../context/IdeMessenger";
import { setLocalStorage, getLocalStorage } from "../../util/localStorage";
import LoginScreen from "./LoginScreen";
import "./login.css";

export default function LoginPage() {
  const navigate = useNavigate();
  const ideMessenger = useContext(IdeMessengerContext);

  // 检查登录状态
  const checkAuthAndRedirect = async () => {
    const result = await ideMessenger.request("getControlPlaneSessionInfo", {
      silent: true,
      useOnboarding: false,
    });

    if (result.status === "success" && result.content) {
      // 已登录，跳转到首页
      navigate("/", { replace: true });
      return true;
    }
    return false;
  };

  // 组件挂载时检查登录状态
  useEffect(() => {
    checkAuthAndRedirect();
  }, []);

  const handleLogin = async () => {
    // 保存隐私政策状态到 localStorage
    setLocalStorage("privacyPolicyAccepted", true);

    // 同时更新config
    ideMessenger.post("config/updateSharedConfig", { privacyPolicyAccepted: true });

    // 调用登录接口
    const result = await ideMessenger.request("getControlPlaneSessionInfo", {
      silent: false,
      useOnboarding: false,
    });

    if (result.status === "success" && result.content) {
      // 登录成功，跳转到首页
      navigate("/", { replace: true });
    }
    // 如果登录失败或取消，不做处理，用户可以再次点击登录
  };

  return <LoginScreen onLogin={handleLogin} />;
}
