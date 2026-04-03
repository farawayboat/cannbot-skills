import {
  ProfileDescription,
  SerializedOrgWithProfiles,
} from "core/config/ProfileLifecycleManager";
import { ControlPlaneSessionInfo, isOnPremSession } from "core/control-plane/AuthTypes";
import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import { useWebviewListener } from "../hooks/useWebviewListener";
import { useAppDispatch, useAppSelector } from "../redux/hooks";
import { setConfigLoading } from "../redux/slices/configSlice";
import {
  selectCurrentOrg,
  selectSelectedProfile,
  setOrganizations,
  setSelectedOrgId,
} from "../redux/slices/profilesSlice";
import { getLocalStorage, setLocalStorage } from "../util/localStorage";
import { IdeMessengerContext } from "./IdeMessenger";

interface AuthContextType {
  session: ControlPlaneSessionInfo | undefined;
  logout: () => void;
  login: (useOnboarding: boolean) => Promise<boolean>;
  selectedProfile: ProfileDescription | null;
  profiles: ProfileDescription[] | null;
  refreshProfiles: (reason?: string) => Promise<void>;
  organizations: SerializedOrgWithProfiles[];
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const dispatch = useAppDispatch();
  const ideMessenger = useContext(IdeMessengerContext);
  // Session
  const [session, setSession] = useState<ControlPlaneSessionInfo | undefined>(
    undefined,
  );

  // Orgs
  const orgs = useAppSelector((store) => store.profiles.organizations);

  // Profiles
  const currentOrg = useAppSelector(selectCurrentOrg);
  const selectedProfile = useAppSelector(selectSelectedProfile);

  const continueLogin = (useOnboarding: boolean, resolve: (result: boolean) => void) => {
    console.log("[Auth] CANN login with onboarding:", useOnboarding);
    ideMessenger.request("getControlPlaneSessionInfo", {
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

      if (session && !isOnPremSession(session) && session.account) {
        const userInfo = {
          userId: session.account.id,
          username: session.account.label,
          email: session.account.id,
          isLoggedIn: true,
          lastLoginTime: Date.now(),
        };
        setLocalStorage("userInfo", userInfo);
        console.log("[Auth] User info cached:", userInfo);
      }

      resolve(true);
    })
    .catch((error) => {
      console.error("[Auth] Login error:", error);
      resolve(false);
    });
  };

  const login: AuthContextType["login"] = (useOnboarding: boolean) => {
    return new Promise((resolve) => {
      const isPrivacyAccepted = getLocalStorage("privacyPolicyAccepted") ?? false;
      console.log("[Auth] Login attempt - privacy accepted:", isPrivacyAccepted);
      
      if (!isPrivacyAccepted) {
        console.log("[Auth] Privacy policy not accepted, login failed");
        resolve(false);
        return;
      }
      
      console.log("[Auth] Continuing with login");
      continueLogin(useOnboarding, resolve);
    });
  };
  
  useEffect(() => {
    const isPrivacyAccepted = getLocalStorage("privacyPolicyAccepted") ?? false;
    const cachedUserInfo = getLocalStorage("userInfo");
    
    console.log("[Auth] Auto session check - privacy accepted:", isPrivacyAccepted);
    console.log("[Auth] Cached user info:", cachedUserInfo);
    
    if (isPrivacyAccepted) {
      if (cachedUserInfo?.isLoggedIn) {
        console.log("[Auth] Using cached user info");
        setSession({
          AUTH_TYPE: "CANNBot" as any,
          accessToken: "",
          account: {
            id: cachedUserInfo.userId,
            label: cachedUserInfo.username,
          },
        });
      }
      
      ideMessenger
      .request("getControlPlaneSessionInfo", {
        silent: true,
        useOnboarding: false,
      })
      .then((result) => {
        if (result.status === "success") {
          console.log("[Auth] Session validated successfully");
          setSession(result.content);
          
          if (result.content && !isOnPremSession(result.content) && result.content.account) {
            const userInfo = {
              userId: result.content.account.id,
              username: result.content.account.label,
              email: result.content.account.id,
              isLoggedIn: true,
              lastLoginTime: Date.now(),
            };
            setLocalStorage("userInfo", userInfo);
            console.log("[Auth] User info cache updated:", userInfo);
          }
        } else {
          console.log("[Auth] Session validation failed, clearing cache");
          setLocalStorage("userInfo", undefined);
          setSession(undefined);
        }
      })
      .catch((error) => {
        console.error("[Auth] Failed to get session info:", error);
        if (cachedUserInfo?.isLoggedIn) {
          console.log("[Auth] Keeping cached session due to network error");
        }
      });
    }
  }, []);

  const logout = () => {
    ideMessenger.post("logoutOfControlPlane", undefined);
    dispatch(setOrganizations(orgs.filter((org) => org.id === "personal")));
    dispatch(setSelectedOrgId("personal"));
    setSession(undefined);
    setLocalStorage("userInfo", undefined);
    console.log("[Auth] User logged out, cache cleared");
  };

  useEffect(() => {
    async function init() {
      const result = await ideMessenger.request("getControlPlaneSessionInfo", {
        silent: true,
        useOnboarding: false,
      });
      if (result.status === "success") {
        setSession(result.content);
      }
    }
    void init();
  }, []);

  useWebviewListener(
    "sessionUpdate",
    async (data) => {
      console.log("[Auth] Session update received:", data.sessionInfo);
      setSession(data.sessionInfo);
      
      if (data.sessionInfo && !isOnPremSession(data.sessionInfo) && data.sessionInfo.account) {
        const userInfo = {
          userId: data.sessionInfo.account.id,
          username: data.sessionInfo.account.label,
          email: data.sessionInfo.account.id,
          isLoggedIn: true,
          lastLoginTime: Date.now(),
        };
        setLocalStorage("userInfo", userInfo);
        console.log("[Auth] User info cache updated from session update:", userInfo);
      } else {
        setLocalStorage("userInfo", undefined);
        console.log("[Auth] User info cache cleared from session update");
      }
    },
    [],
  );

  const refreshProfiles = useCallback(
    async (reason?: string) => {
      try {
        dispatch(setConfigLoading(true));
        await ideMessenger.request("config/refreshProfiles", {
          reason,
        });
        ideMessenger.post("showToast", ["info", "Config refreshed"]);
      } catch (e) {
        console.error("Failed to refresh profiles", e);
        ideMessenger.post("showToast", ["error", "Failed to refresh config"]);
      } finally {
        dispatch(setConfigLoading(false));
      }
    },
    [ideMessenger],
  );

  return (
    <AuthContext.Provider
      value={{
        session,
        logout,
        login,
        selectedProfile,
        profiles: currentOrg?.profiles ?? [],
        refreshProfiles,
        organizations: orgs,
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