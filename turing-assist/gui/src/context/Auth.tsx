import {
  OrganizationDescription,
  ProfileDescription,
} from "core/config/ProfileLifecycleManager";
import { ControlPlaneSessionInfo } from "core/control-plane/client";
import React, {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { useNavigate } from "react-router-dom";
import ConfirmationDialog from "../components/dialogs/ConfirmationDialog";
import PrivacyPolicyDialog from "../components/dialogs/PrivacyPolicyDialog";
import { useWebviewListener } from "../hooks/useWebviewListener";
import { useAppDispatch, useAppSelector } from "../redux/hooks";
import { setLastControlServerBetaEnabledStatus } from "../redux/slices/miscSlice";
import { setDialogMessage, setShowDialog } from "../redux/slices/uiSlice";
import {
  updateOrgsThunk,
  updateProfilesThunk,
} from "../redux/thunks/profileAndOrg";
import { getLocalStorage, setLocalStorage } from "../util/localStorage";
import { IdeMessengerContext } from "./IdeMessenger";
import { ROUTES } from "../util/navigation";

interface AuthContextType {
  session: ControlPlaneSessionInfo | undefined;
  logout: () => void;
  login: (useOnboarding: boolean) => Promise<boolean>;
  selectedProfile: ProfileDescription | null;
  profiles: ProfileDescription[] | null;
  refreshProfiles: () => void;
  controlServerBetaEnabled: boolean;
  organizations: OrganizationDescription[];
  selectedOrganization: OrganizationDescription | null;
  showPrivacyDialog: boolean;
  setShowPrivacyDialog: (show: boolean) => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const dispatch = useAppDispatch();
  const ideMessenger = useContext(IdeMessengerContext);
  const navigate = useNavigate();

  // Session
  const [session, setSession] = useState<ControlPlaneSessionInfo | undefined>(
    undefined,
  );
  
  // 隐私授权对话框状态
  const [showPrivacyDialog, setShowPrivacyDialog] = useState(false);
  const [pendingLoginResolve, setPendingLoginResolve] = useState<((result: boolean) => void) | null>(null);

  // 监听对话框状态变化
  useEffect(() => {
    console.log("[Auth] Privacy dialog state changed:", showPrivacyDialog);
    console.log("[Auth] Pending login resolve:", pendingLoginResolve);
  }, [showPrivacyDialog, pendingLoginResolve]);

  // Orgs
  const orgs = useAppSelector((store) => store.session.organizations);
  const selectedOrgId = useAppSelector(
    (store) => store.session.selectedOrganizationId,
  );
  const selectedOrganization = useMemo(() => {
    if (!selectedOrgId) {
      return null;
    }
    return orgs.find((p) => p.id === selectedOrgId) ?? null;
  }, [orgs, selectedOrgId]);

  // Profiles
  const profiles = useAppSelector((store) => store.session.availableProfiles);
  const selectedProfile = useAppSelector(
    (store) => store.session.selectedProfile,
  );

  const login: AuthContextType["login"] = (useOnboarding: boolean) => {
    return new Promise((resolve) => {
      // 检查隐私政策是否已接受
      const isPrivacyAccepted = getLocalStorage("privacyPolicyAccepted") ?? false;
      console.log("[Auth] Login attempt - privacy accepted:", isPrivacyAccepted);
      console.log("[Auth] Current showPrivacyDialog state:", showPrivacyDialog);
      
      if (!isPrivacyAccepted) {
        // 显示隐私政策对话框等待用户确认
        console.log("[Auth] Setting showPrivacyDialog to true");
        setShowPrivacyDialog(true);
        console.log("[Auth] After setting, showPrivacyDialog should be true");
        setPendingLoginResolve(() => resolve);
        return;
      }
      
      // 隐私申明已接受，继续登录流程
      console.log("[Auth] Continuing with login");
      continueLogin(useOnboarding, resolve);
    });
  };
  
  const continueLogin = (useOnboarding: boolean, resolve: (result: boolean) => void) => {
    console.log("[Auth] Continuing login with onboarding:", useOnboarding);
    ideMessenger
      .request("getControlPlaneSessionInfo", {
        silent: false,
        useOnboarding,
      })
      .then((result) => {
        console.log("[Auth] Login result:", result);
        if (result.status === "error") {
          console.log("[Auth] Login failed:", result.error);
          resolve(false);
          return;
        }

        const session = result.content;
        console.log("[Auth] Login successful, session:", session);
        setSession(session);

        resolve(true);
      })
      .catch((error) => {
        console.error("[Auth] Login error:", error);
        resolve(false);
      });
  };
  
  const handlePrivacyAccept = () => {
    console.log("[Auth] Privacy policy accepted");
    // 用户点击同意后，打开隐私政策页面
    ideMessenger.post("runCommand", { command: "cann-assist.openPrivacyPolicy" });
    
    setLocalStorage("privacyPolicyAccepted", true);
    
    // 同时更新config
    ideMessenger.post("config/updateSharedConfig", { privacyPolicyAccepted: true });
    
    setShowPrivacyDialog(false);
    
    // 继续之前暂停的登录流程
    if (pendingLoginResolve) {
      console.log("[Auth] Resuming login after privacy acceptance");
      const resolve = pendingLoginResolve;
      setPendingLoginResolve(null);
      continueLogin(false, resolve);
    }
  };

  const logout = () => {
    dispatch(setShowDialog(true));
    dispatch(
      setDialogMessage(
        <ConfirmationDialog
          confirmText="Yes, log out"
          text="Are you sure you want to log out of gitcode?"
          onConfirm={() => {
            ideMessenger.post("logoutOfControlPlane", undefined);
          }}
          onCancel={() => {
            dispatch(setDialogMessage(undefined));
            dispatch(setShowDialog(false));
          }}
        />,
      ),
    );
  };

  useWebviewListener("didChangeControlPlaneSessionInfo", async (data) => {
    setSession(data.sessionInfo);
    // On logout, clear the list of orgs and redirect to login
    if (!data.sessionInfo) {
      dispatch(updateOrgsThunk([]));
      navigate(ROUTES.LOGIN, { replace: true });
    }
  });

  useEffect(() => {
    // 检查隐私政策是否已接受，只有已接受的用户才自动获取会话信息
    const isPrivacyAccepted = getLocalStorage("privacyPolicyAccepted") ?? false;
    console.log("[Auth] Auto session check - privacy accepted:", isPrivacyAccepted);
    
    if (isPrivacyAccepted) {
      ideMessenger
        .request("getControlPlaneSessionInfo", {
          silent: true,
          useOnboarding: false,
        })
        .then(
          (result) => result.status === "success" && setSession(result.content),
        );
    }
  }, []);

  const [controlServerBetaEnabled, setControlServerBetaEnabled] =
    useState(false);

  useEffect(() => {
    ideMessenger.ide
      .getIdeSettings()
      .then(({ enableControlServerBeta, continueTestEnvironment }) => {
        setControlServerBetaEnabled(enableControlServerBeta);
        dispatch(
          setLastControlServerBetaEnabledStatus(enableControlServerBeta),
        );
      });
  }, []);

  useEffect(() => {
    if (session) {
      ideMessenger
        .request("controlPlane/listOrganizations", undefined)
        .then((result) => {
          if (result.status === "success") {
            dispatch(updateOrgsThunk(result.content));
          } else {
            dispatch(updateOrgsThunk([]));
          }
        });
    }
  }, [session]);

  useWebviewListener(
    "didChangeIdeSettings",
    async (msg) => {
      const { settings } = msg;
      setControlServerBetaEnabled(settings.enableControlServerBeta);
      dispatch(
        setLastControlServerBetaEnabledStatus(settings.enableControlServerBeta),
      );
    },
    [],
  );

  useEffect(() => {
    ideMessenger.request("config/listProfiles", undefined).then((result) => {
      if (result.status === "success") {
        dispatch(
          updateProfilesThunk({
            profiles: result.content,
            selectedProfileId: null,
          }),
        );
      }
    });
  }, []);

  const refreshProfiles = async () => {
    try {
      await ideMessenger.request("config/refreshProfiles", undefined);
      ideMessenger.post("showToast", ["info", "Config refreshed"]);
    } catch (e) {
      console.error("Failed to refresh profiles", e);
      ideMessenger.post("showToast", ["error", "Failed to refresh config"]);
    }
  };

  useWebviewListener(
    "didChangeAvailableProfiles",
    async (data) => {
      dispatch(
        updateProfilesThunk({
          profiles: data.profiles,
          selectedProfileId: data.selectedProfileId,
        }),
      );
    },
    [],
  );

  return (
    <>
      <AuthContext.Provider
        value={{
          session,
          logout,
          login,
          selectedProfile,
          profiles,
          refreshProfiles,
          controlServerBetaEnabled,
          organizations: orgs,
          selectedOrganization,
          showPrivacyDialog,
          setShowPrivacyDialog,
        }}
      >
        {children}
      </AuthContext.Provider>
      {/* 隐私政策对话框 */}
      <PrivacyPolicyDialog
        open={showPrivacyDialog}
        onClose={() => {
          console.log("[Auth] Privacy dialog closed");
          setShowPrivacyDialog(false);
          setPendingLoginResolve(null);
        }}
        onAccept={handlePrivacyAccept}
      />
    </>
  );
};

export const useAuth = (): AuthContextType => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
};