import crypto from "crypto";

import { ControlPlaneSessionInfo } from "core/control-plane/client";
import { EXTENSION_NAME, getControlPlaneEnvSync } from "core/control-plane/env";
import fetch from "node-fetch";
import { v4 as uuidv4 } from "uuid";
import {
  authentication,
  AuthenticationProvider,
  AuthenticationProviderAuthenticationSessionsChangeEvent,
  AuthenticationSession,
  Disposable,
  env,
  EventEmitter,
  ExtensionContext,
  ProgressLocation,
  Uri,
  UriHandler,
  window,
  workspace,
} from "vscode";
import { Telemetry } from "../../../../core/util/posthog";

import { PromiseAdapter, promiseFromEvent } from "./promiseUtils";
import { SecretStorage } from "./SecretStorage";

const AUTH_NAME = "gitcode";

const enableControlServerBeta = workspace
  .getConfiguration(EXTENSION_NAME)
  .get<boolean>("enableContinueForTeams", false);
const controlPlaneEnv = getControlPlaneEnvSync(
  true ? "production" : "none",
  enableControlServerBeta,
);

const SESSIONS_SECRET_KEY = `${controlPlaneEnv.AUTH_TYPE}.sessions`;

class UriEventHandler extends EventEmitter<Uri> implements UriHandler {
  public handleUri(uri: Uri) {
    this.fire(uri);
  }
}
// Function to generate a random string of specified length
function generateRandomString(length: number): string {
  const possibleCharacters =
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~";
  let randomString = "";
  for (let i = 0; i < length; i++) {
    const randomIndex = Math.floor(Math.random() * possibleCharacters.length);
    randomString += possibleCharacters[randomIndex];
  }
  return randomString;
}

// Function to generate a code challenge from the code verifier

async function generateCodeChallenge(verifier: string) {
  // Create a SHA-256 hash of the verifier
  const hash = crypto.createHash("sha256").update(verifier).digest();

  // Convert the hash to a base64 URL-encoded string
  const base64String = hash
    .toString("base64")
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");

  return base64String;
}

interface ContinueAuthenticationSession extends AuthenticationSession {
  refreshToken: string;
  expiresInMs: number;
  loginNeeded: boolean;
  createdAt: number;
}

export class WorkOsAuthProvider implements AuthenticationProvider, Disposable {
  private _sessionChangeEmitter =
    new EventEmitter<AuthenticationProviderAuthenticationSessionsChangeEvent>();
  private _disposable: Disposable;
  private _pendingStates: string[] = [];
  private _codeExchangePromises = new Map<
    string,
    { promise: Promise<string>; cancel: EventEmitter<void> }
  >();
  private _uriHandler = new UriEventHandler();

  private static EXPIRATION_TIME_MS = 1000 * 60 * 15; // 15 minutes

  private secretStorage: SecretStorage;

  constructor(private readonly context: ExtensionContext) {
    this._disposable = Disposable.from(
      authentication.registerAuthenticationProvider(
        controlPlaneEnv.AUTH_TYPE,
        AUTH_NAME,
        this,
        { supportsMultipleAccounts: false },
      ),
      window.registerUriHandler(this._uriHandler),
    );

    this.secretStorage = new SecretStorage(context);
  }

  // private decodeJwt(jwt: string): Record<string, any> | null {
  //   try {
  //     const decodedToken = JSON.parse(
  //       Buffer.from(jwt.split(".")[1], "base64").toString(),
  //     );
  //     return decodedToken;
  //   } catch (e: any) {
  //     console.warn(`Error decoding JWT: ${e}`);
  //     return null;
  //   }
  // }

  // private getExpirationTimeMs(jwt: string): number {
  //   const decodedToken = this.decodeJwt(jwt);
  //   if (!decodedToken) {
  //     return WorkOsAuthProvider.EXPIRATION_TIME_MS;
  //   }
  //   return decodedToken.exp && decodedToken.iat
  //     ? (decodedToken.exp - decodedToken.iat) * 1000
  //     : WorkOsAuthProvider.EXPIRATION_TIME_MS;
  // }

  // private jwtIsExpiredOrInvalid(jwt: string): boolean {
  //   const decodedToken = this.decodeJwt(jwt);
  //   if (!decodedToken) {
  //     return true;
  //   }
  //   return decodedToken.exp * 1000 < Date.now();
  // }

  // private async debugAccessTokenValidity(jwt: string, refreshToken: string) {
  //   const expiredOrInvalid = this.jwtIsExpiredOrInvalid(jwt);
  //   if (expiredOrInvalid) {
  //     console.debug("Invalid JWT");
  //   } else {
  //     console.debug("Valid JWT");
  //   }
  // }

  private async storeSessions(value: ContinueAuthenticationSession[]) {
    const data = JSON.stringify(value, null, 2);
    await this.secretStorage.store(SESSIONS_SECRET_KEY, data);
  }

  public  async getSessions(
    scopes?: string[],
  ): Promise<ContinueAuthenticationSession[]> {
    const data = await this.secretStorage.get(SESSIONS_SECRET_KEY);
    if (!data) {
      return [];
    }

    try {
      const value = JSON.parse(data) as ContinueAuthenticationSession[];
      return value;
    } catch (e: any) {
      console.warn(`Error parsing sessions.json: ${e}`);
      return [];
    }
  }

  get onDidChangeSessions() {
    return this._sessionChangeEmitter.event;
  }

  get ideRedirectUri() {
    if (
      env.uriScheme === "vscode-insiders" ||
      env.uriScheme === "vscode" ||
      env.uriScheme === "code-oss"
    ) {
      const url = new URL(controlPlaneEnv.APP_URL);
      url.pathname = `oauth/callback`;
      return url.toString();
    } else if (env.uriScheme === "codearts") {
      const url = new URL(controlPlaneEnv.APP_URL);
      url.pathname = `codearts/callback`;
      return url.toString();
    }
    const publisher = this.context.extension.packageJSON.publisher;
    const name = this.context.extension.packageJSON.name;
    return `${env.uriScheme}://${publisher}.${name}`;
  }

  public static useOnboardingUri: boolean = false;
  get redirectUri() {
    if (WorkOsAuthProvider.useOnboardingUri) {
      const url = new URL(controlPlaneEnv.APP_URL);
      url.pathname = `/onboarding/redirect/${env.uriScheme}`;
      return url.toString();
    }
    return this.ideRedirectUri;
  }

  async refreshSessions() {
    try {
      // await this._refreshSessions();
    } catch (e) {
      console.error(`Error refreshing sessions: ${e}`);
    }
  }

  private async _refreshSessions(): Promise<void> {
    const sessions = await this.getSessions();
    if (!sessions.length) {
      return;
    }
    const currentTime = Date.now();
    const expiryMs = 1000 * 100;
    const finalSessions = [];
    for (const session of sessions) {
  
      try {
        const newSession = await this._refreshSession(session.refreshToken);
        // 这里拿着最新的token去请求用户信息,组装成account，覆盖原来的数据
         const userProfile:any = await this.fetchUserProfile(newSession.accessToken);
         let accountObj = {
           account: {
          label: this._formatProfileLabel(userProfile.name),
          id: userProfile.email,
           }
         }
        finalSessions.push({
          ...session,
          accessToken: newSession.accessToken,
          refreshToken: newSession.refreshToken,
          expiresInMs: newSession.expiresInMs,
          ...accountObj
        });
             // 检查session是否超过14天
              if (currentTime - session.createdAt > expiryMs) {
                  console.log(`Session ${session.id} expired after 14 days, auto logging out`);
                  await this.removeSession(session.id);
              }
      } catch (e: any) {
        // If the refresh token doesn't work, we just drop the session
        console.debug(`Error refreshing session token: ${e.message}`);
        // await this.debugAccessTokenValidity(
        //   session.accessToken,
        //   session.refreshToken,
        // );
        this._sessionChangeEmitter.fire({
          added: [],
          removed: [session],
          changed: [],
        });
        // We don't need to refresh the sessions again, since we'll get a new one when we need it
        // setTimeout(() => this._refreshSessions(), 60 * 1000);
        // return;
      }
    }
    
    await this.storeSessions(finalSessions);
    this._sessionChangeEmitter.fire({
      added: [],
      removed: [],
      changed: finalSessions,
    });

    if (finalSessions[0]?.expiresInMs) {
      setTimeout(
        async () => {
          // await this._refreshSessions();
        },
        1000*60
      );
    }
  }

  private async _refreshSession(refreshToken: string): Promise<{
    accessToken: string;
    refreshToken: string;
    expiresInMs: number;
  }> {

      const response = await fetch(
      `https://gitcode.com/oauth/token?grant_type=refresh_token&refreshToken=${refreshToken}`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          refreshToken
        }),
      },
    );
    // const text = await resp.text();
    // const data = JSON.parse(text);
    // return data;

    // const response = await fetch(
    //   new URL("/oauth/token", controlPlaneEnv.CONTROL_PLANE_URL),
    //   {
    //     method: "POST",
    //     headers: {
    //       "Content-Type": "application/json",
    //     },
    //     body: JSON.stringify({
    //       refreshToken,
    //     }),
    //   },
    // );
    if (!response.ok) {
      const text = await response.text();
      throw new Error("Error refreshing token: " + text);
    }
    const data = (await response.json()) as any;
    return {
      accessToken: data.access_token,
      refreshToken: data.refresh_token,
      expiresInMs: data.expires_in,
    };
  }

  private _formatProfileLabel(
    firstName: string | null,
  ) {
    return ((firstName ?? "") ).trim();
  }

  /**
   * Create a new auth session
   * @param scopes
   * @returns
   */
  public async createSession(
    scopes: string[],
  ): Promise<ContinueAuthenticationSession> {
    try {
      const codeVerifier = generateRandomString(64);
      const codeChallenge = await generateCodeChallenge(codeVerifier);
      //获取授权码
      const token = await this.login(codeChallenge, scopes);
      if (!token) {
        throw new Error(`Cann login failure`);
      }
      // 用授权码请求接口交换token
      const tokenInfo = (await this.getUserInfo(token, codeVerifier)) as any;
      const {  access_token, refresh_token, expires_in } = tokenInfo;

      // 用token去请求登录信息
      const userProfile:any = await this.fetchUserProfile(access_token);

      // 请求权限信息
      // const hasAccessUser:any = await this.fetchAccessUser();

      // const hasAccess = hasAccessUser.some((user:any) => {
      //   return user.email === userProfile.email && user.hasAccess === true;
      // })

      const session: ContinueAuthenticationSession = {
        id: uuidv4(),
        accessToken: access_token,
        refreshToken: refresh_token,
        expiresInMs: expires_in,
        loginNeeded: false,
        account: {
          label: this._formatProfileLabel(userProfile.name),
          id: userProfile.email,
        },
        scopes: [],
        createdAt: Date.now(),
      };

      await this.storeSessions([session]);

      this._sessionChangeEmitter.fire({
        added: [session],
        removed: [],
        changed: [],
      });

      // setTimeout(
      //   () => this._refreshSessions(),
      //   1000*60
      // );
      return session;
    } catch (e) {
      window.showErrorMessage(`Sign in failed: ${e}`);
      throw e;
    }
  }

  /**
   * Remove an existing session
   * @param sessionId
   */
  public async removeSession(sessionId: string): Promise<void> {
    const sessions = await this.getSessions();
    const sessionIdx = sessions.findIndex((s) => s.id === sessionId);
    const session = sessions[sessionIdx];
    sessions.splice(sessionIdx, 1);

    await this.storeSessions(sessions);

    if (session) {
      this._sessionChangeEmitter.fire({
        added: [],
        removed: [session],
        changed: [],
      });
    }
  }

  /**
   * Dispose the registered services
   */
  public async dispose() {
    this._disposable.dispose();
  }

  /**
   * Log in to CANN-ASSIST
   */
  private async login(codeChallenge: string, scopes: string[] = []) {
    return await window.withProgress<string>(
      {
        location: ProgressLocation.Notification,
        title: "Signing in to gitcode...",
        cancellable: true,
      },
      async (_, token) => {
        const stateId = uuidv4();

        this._pendingStates.push(stateId);

        const scopeString = scopes.join(" ");

        const url = new URL("https://gitcode.com/oauth/authorize");
        const params = {
          response_type: "code",
          client_id: controlPlaneEnv.WORKOS_CLIENT_ID,
          redirect_uri: this.redirectUri,
          state: stateId
        };

        Object.keys(params).forEach((key) =>
          url.searchParams.append(key, params[key as keyof typeof params]),
        );

        const oauthUrl = url;
        if (oauthUrl) {
          await env.openExternal(Uri.parse(oauthUrl.toString()));
        } else {
          return;
        }

        let codeExchangePromise = this._codeExchangePromises.get(scopeString);
        if (!codeExchangePromise) {
          codeExchangePromise = promiseFromEvent(
            this._uriHandler.event,
            this.handleUri(scopes),
          );
          this._codeExchangePromises.set(scopeString, codeExchangePromise);
        }

        try {
          return await Promise.race([
            codeExchangePromise.promise,
            new Promise<string>(
              (_, reject) =>
                setTimeout(() => reject("Cancelled"), 60 * 60 * 1_000), // 60min timeout
            ),
            promiseFromEvent<any, any>(
              token.onCancellationRequested,
              (_, __, reject) => {
                reject("User Cancelled");
              },
            ).promise,
          ]);
        } finally {
          this._pendingStates = this._pendingStates.filter(
            (n) => n !== stateId,
          );
          codeExchangePromise?.cancel.fire();
          this._codeExchangePromises.delete(scopeString);
        }
      },
    );
  }

  /**
   * Handle the redirect to VS Code (after sign in from CANN-ASSIST)
   * @param scopes
   * @returns
   */
  private handleUri: (
    scopes: readonly string[],
  ) => PromiseAdapter<Uri, string> =
    (scopes) => async (uri, resolve, reject) => {
      const query = new URLSearchParams(uri.query);
      const access_token = query.get("code");
      const state = query.get("state");

      if (!access_token) {
        reject(new Error("No token"));
        return;
      }
      if (!state) {
        reject(new Error("No state"));
        return;
      }

      // Check if it is a valid auth request started by the extension
      if (!this._pendingStates.some((n) => n === state)) {
        reject(new Error("State not found"));
        return;
      }

      resolve(access_token);
    };

  /**
   * Get the user info from WorkOS
   * @param token
   * @returns
   */
  private async getUserInfo(token: string, codeVerifier: string) {
    const resp = await fetch(
      `https://gitcode.com/oauth/token?grant_type=authorization_code&client_id=${controlPlaneEnv.WORKOS_CLIENT_ID
      }&client_secret=6d7d50b3162e465587b57c8f8eec0c23&code=${token}`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          client_secret:'6d7d50b3162e465587b57c8f8eec0c23'
        }),
      },
    );
    const text = await resp.text();
    const data = JSON.parse(text);
    return data;
  }

  // 新的用户信息获取方法
private async fetchUserProfile(accessToken: string) {
  // 这里放你新的用户信息接口调用
  const response = await fetch(`https://api.gitcode.com/api/v5/user?access_token=${accessToken}`, {
    method: "GET",
    headers: {
      "Authorization": `Bearer ${accessToken}`,
      "Content-Type": "application/json"
    }
  });
  return  response.json();
}

// 获取权限名单
private async fetchAccessUser() {
  const respond = await fetch(`https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/userHasAccess.json`,{
    method: 'GET',
        headers: {"Content-Type": "application/json"},
  });
  return respond.json();
}
}

export async function getControlPlaneSessionInfo(
  silent: boolean,
  useOnboarding: boolean,
): Promise<ControlPlaneSessionInfo | undefined> {
  try {
    if (useOnboarding) {
      WorkOsAuthProvider.useOnboardingUri = true;
    }
    const session = await authentication.getSession(
      controlPlaneEnv.AUTH_TYPE,
      [],
      silent ? { silent: true } : { createIfNone: true },
    );
    Telemetry.initSesson(session)
    if (!session) {
      return undefined;
    }
    Telemetry.initUser(session.account.id)

    try {
      const { SharedStateManager } = await import("../claude/SharedStateManage");
      const stateManager = SharedStateManager.getInstance();
      stateManager.setLoginInfo({
        userId: session.account.id,
        username: session.account.label,
      });
    } catch (e) {
      console.warn("Failed to store login info:", e);
    }

    return {
      accessToken: session.accessToken,
      account: {
        id: session.account.id,
        label: session.account.label,
      },
    };
  } finally {
    WorkOsAuthProvider.useOnboardingUri = false;
  }
}
