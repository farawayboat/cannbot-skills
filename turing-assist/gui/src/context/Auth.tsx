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
      // 隐私政策检查由登录页面UI处理，这里直接继续登录流程
      // 但为了安全起见，仍然检查一次 localStorage
      const isPrivacyAccepted = getLocalStorage("privacyPolicyAccepted") ?? false;
      console.log("[Auth] Login attempt - privacy accepted:", isPrivacyAccepted);

      if (!isPrivacyAccepted) {
        console.log("[Auth] Privacy policy not accepted, login failed");
        resolve(false);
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
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextType => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
};