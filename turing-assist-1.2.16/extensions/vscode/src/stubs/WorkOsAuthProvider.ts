import crypto from "crypto";
import { EventEmitter as NodeEventEmitter } from "node:events";

import {
  AuthType,
  ControlPlaneSessionInfo,
  HubEnv,
  isHubEnv,
} from "core/control-plane/AuthTypes";
import { getControlPlaneEnvSync } from "core/control-plane/env";
import { Logger } from "core/util/Logger";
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
  ViewColumn,
  window,
} from "vscode";

import { Telemetry } from "../../../../core/util/posthog";
import { getOAuthSecret } from "../obsConfigDecryption";
import { PromiseAdapter, promiseFromEvent } from "./promiseUtils";
import { SecretStorage } from "./SecretStorage";
import { UriEventHandler } from "./uriHandler";

const AUTH_NAME = "GitCode";

const controlPlaneEnv = getControlPlaneEnvSync(true ? "production" : "none");

const SESSIONS_SECRET_KEY = `${controlPlaneEnv.AUTH_TYPE}.sessions`;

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

// Function to generate a random nonce for CSP
function getNonce(): string {
  let text = "";
  const possible =
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
  for (let i = 0; i < 32; i++) {
    text += possible.charAt(Math.floor(Math.random() * possible.length));
  }
  return text;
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
  private _refreshInterval: NodeJS.Timeout | null = null;
  private _isRefreshing = false;

  private static EXPIRATION_TIME_MS = 1000 * 60 * 60  * 24; // 1 days
  // private static REFRESH_INTERVAL_MS = 1000 * 60 * 10; // 10 minutes - 注释掉10分钟自动刷新登录状态

  private secretStorage: SecretStorage;

  constructor(
    private readonly context: ExtensionContext,
    private readonly _uriHandler: UriEventHandler,
  ) {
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

    // Immediately refresh any existing sessions
    this.attemptEmitter = new NodeEventEmitter();
    WorkOsAuthProvider.hasAttemptedRefresh = new Promise((resolve) => {
      this.attemptEmitter.on("attempted", resolve);
    });
    void this.refreshSessions();

    // Set up a regular interval to refresh tokens
    // 注释掉10分钟自动刷新登录状态的定时器，除非主动退出登录，否则一直是登录状态
    // this._refreshInterval = setInterval(() => {
    //   void this.refreshSessions();
    // }, WorkOsAuthProvider.REFRESH_INTERVAL_MS);
  }

  private decodeJwt(jwt: string): Record<string, any> | null {
    try {
      const decodedToken = JSON.parse(
        Buffer.from(jwt.split(".")[1], "base64").toString(),
      );
      return decodedToken;
    } catch (e: any) {
      // Capture JWT decoding failures to Sentry (could indicate token corruption)
      Logger.error(e, {
        context: "workOS_auth_jwt_decode",
        jwtLength: jwt.length,
        jwtPrefix: jwt.substring(0, 20) + "...", // Safe prefix for debugging
      });

      console.warn(`Error decoding JWT: ${e}`);
      return null;
    }
  }

  private jwtIsExpiredOrInvalid(jwt: string): boolean {
    const decodedToken = this.decodeJwt(jwt);
    if (!decodedToken) {
      return true;
    }
    return decodedToken.exp * 1000 < Date.now();
  }

  private getExpirationTimeMs(jwt: string): number {
    const decodedToken = this.decodeJwt(jwt);
    if (!decodedToken) {
      return WorkOsAuthProvider.EXPIRATION_TIME_MS;
    }
    return decodedToken.exp && decodedToken.iat
      ? (decodedToken.exp - decodedToken.iat) * 1000
      : WorkOsAuthProvider.EXPIRATION_TIME_MS;
  }

  private async storeSessions(value: ContinueAuthenticationSession[]) {
    const data = JSON.stringify(value, null, 2);
    await this.secretStorage.store(SESSIONS_SECRET_KEY, data);
  }

  public async getSessions(
    scopes?: string[],
  ): Promise<ContinueAuthenticationSession[]> {
    // await this.hasAttemptedRefresh;
    try {
      const data = await this.secretStorage.get(SESSIONS_SECRET_KEY);
      if (!data) {
        return [];
      }
      const value = JSON.parse(data) as ContinueAuthenticationSession[];
      return value;
    } catch (e: any) {
      // Capture session decrypt and parsing errors to Sentry
      Logger.error(e, {
        context: "workOS_sessions_retrieval",
        errorMessage: e.message,
      });

      console.warn(`Error retrieving or parsing sessions: ${e.message}`);

      // Delete the corrupted cache file to allow fresh start on next attempt
      // This handles cases where decryption succeeded but JSON parsing failed
      try {
        await this.secretStorage.delete(SESSIONS_SECRET_KEY);
      } catch (deleteError: any) {
        console.error(
          `Failed to delete corrupted sessions cache:`,
          deleteError.message,
        );
      }

      return [];
    }
  }

  get onDidChangeSessions() {
    return this._sessionChangeEmitter.event;
  }

  get ideRedirectUri() {
    const baseUrl = new URL(controlPlaneEnv.APP_URL);
    if (
      env.uriScheme === "vscode-insiders" ||
      env.uriScheme === "vscode" ||
      env.uriScheme === "code-oss"
    ) {
      baseUrl.pathname = "/oauth/callback-vscode";
      return baseUrl.toString();
    }
    if (env.uriScheme === "codearts") {
      baseUrl.pathname = "/oauth/callback-codearts";
      return baseUrl.toString();
    }
    const publisher = this.context.extension.packageJSON.publisher;
    const name = this.context.extension.packageJSON.name;
    return `${env.uriScheme}://${publisher}.${name}`;
  }

  public static useOnboardingUri: boolean = false;
  get redirectUri() {
    return this.ideRedirectUri;
  }

  get ideType() {
    return env.uriScheme;
  }

  public static hasAttemptedRefresh: Promise<void>;
  private attemptEmitter: NodeEventEmitter;
  async refreshSessions() {
    // Prevent concurrent refresh operations
    if (this._isRefreshing) {
      return;
    }

    try {
      this._isRefreshing = true;
      await this._refreshSessions();
    } catch (e) {
      // Capture session refresh failures to Sentry
      Logger.error(e, {
        context: "workOS_auth_session_refresh",
        authType: controlPlaneEnv.AUTH_TYPE,
      });

      console.error(`Error refreshing sessions: ${e}`);
    } finally {
      this._isRefreshing = false;
    }
  }

  // It is important that every path in this function emits the attempted event
  // As config loading in core will be locked until refresh is attempted
  private async _refreshSessions(): Promise<void> {
    const sessions = await this.getSessions();
    if (!sessions.length) {
      this.attemptEmitter.emit("attempted");
      return;
    }

    const finalSessions = [];
    for (const session of sessions) {
      try {
        // Skip sessions without refreshToken
        if (!session.refreshToken) {
          console.warn(`Session ${session.id} has no refreshToken, skipping`);
          continue;
        }
        
        const newSession = await this._refreshSessionWithRetry(
          session.refreshToken,
        );
        finalSessions.push({
          ...session,
          accessToken: newSession.accessToken,
          refreshToken: newSession.refreshToken,
          expiresInMs: newSession.expiresInMs,
        });
      } catch (e: any) {
        // Capture individual session refresh failures to Sentry
        Logger.error(e, {
          context: "workOS_individual_session_refresh",
          sessionId: session.id,
        });

        // If refresh fails (after retries for valid tokens), drop the session
        console.debug(`Error refreshing session token: ${e.message}`);
        this._sessionChangeEmitter.fire({
          added: [],
          removed: [session],
          changed: [],
        });
      }
    }

    await this.storeSessions(finalSessions);
    this._sessionChangeEmitter.fire({
      added: [],
      removed: [],
      changed: finalSessions,
    });
  }

  private async _refreshSessionWithRetry(
    refreshToken: string,
    attempt = 1,
    baseDelay = 1000,
  ): Promise<{
    accessToken: string;
    refreshToken: string;
    expiresInMs: number;
  }> {
    try {
      return await this._refreshSession(refreshToken);
    } catch (error: any) {
      // Capture token refresh retry errors to Sentry
      Logger.error(error, {
        attempt,
        errorMessage: error.message,
        isAuthError:
          error.message?.includes("401") ||
          error.message?.includes("Invalid refresh token") ||
          error.message?.includes("Unauthorized"),
      });

      this.attemptEmitter.emit("attempted");
      // Don't retry for auth errors
      if (
        error.message?.includes("401") ||
        error.message?.includes("Invalid refresh token") ||
        error.message?.includes("Unauthorized")
      ) {
        throw error;
      }

      // For network errors or transient server issues, retry with backoff
      // Calculate exponential backoff delay with jitter
      const delay = Math.min(
        baseDelay * Math.pow(2, attempt - 1) * (0.5 + Math.random() * 0.5),
        2 * 60 * 1000, // 2 minutes
      );

      return new Promise((resolve, reject) => {
        setTimeout(() => {
          this._refreshSessionWithRetry(refreshToken, attempt + 1, baseDelay)
            .then(resolve)
            .catch(reject);
        }, delay);
      });
    } finally {
      this.attemptEmitter.emit("attempted");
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
    if (!response.ok) {
      const text = await response.text();
      throw new Error("Error refreshing token: " + text);
    }
    const data = (await response.json()) as any;
    return {
      accessToken: data.accessToken,
      refreshToken: data.refreshToken,
      expiresInMs: data.expires_in,
    };
  }

  private _formatProfileLabel(
    firstName: string | null,
  ) {
    return ((firstName ?? "") ).trim();
  }

  private async fetchUserProfile(accessToken: string) {
    const response = await fetch(`https://api.gitcode.com/api/v5/user?access_token=${accessToken}`, {
      method: "GET",
      headers: {
        "Authorization": `Bearer ${accessToken}`,
        "Content-Type": "application/json"
      }
    });
    return  response.json();
  }

  private async recordLoginInfo(userInfo: any) {
    try {
      const baseUrl = new URL(controlPlaneEnv.APP_URL);
      baseUrl.pathname = "/api/v1/login-record";
      const loginRecordUrl = baseUrl.toString();
      
      const response = await fetch(loginRecordUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify(userInfo)
      });
      
      if (!response.ok) {
        console.error("Failed to record login info:", await response.text());
      } else {
        console.log("Login info recorded successfully");
      }
    } catch (error) {
      console.error("Error recording login info:", error);
    }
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

      if (!isHubEnv(controlPlaneEnv)) {
        throw new Error("Login is disabled");
      }

      const token = await this.login(codeChallenge, controlPlaneEnv, scopes);
      if (!token) {
        throw new Error(`CANN GitCode login failure`);
      }

      const isWebEnvironment = this.context.extension.extensionKind === 2;
      const isWebview = isWebEnvironment && this.ideType === "codearts";
      const userInfo = (await this.getUserInfo(
        token,
        codeVerifier,
        controlPlaneEnv,
        isWebview,
      )) as any;
      const { expires_in, access_token, refresh_token } = userInfo;

      const userProfile:any = await this.fetchUserProfile(access_token);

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

      await this.recordLoginInfo(userProfile);

      return session;
    } catch (e) {
      // Capture authentication failures to Sentry
      Logger.error(e, {
        context: "workOS_auth_session_creation",
        scopes: scopes.join(","),
        authType: controlPlaneEnv.AUTH_TYPE,
      });

      void window.showErrorMessage(`Sign in failed: ${e}`);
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
    if (this._refreshInterval) {
      clearInterval(this._refreshInterval);
      this._refreshInterval = null;
    }
    this._disposable.dispose();
  }

  /**
   * Log in to Continue
   */
  private async login(
    codeChallenge: string,
    hubEnv: HubEnv,
    scopes: string[] = [],
  ) {
    const isWebEnvironment = this.context.extension.extensionKind === 2;

    if (isWebEnvironment && this.ideType === "codearts") {
      return await this.loginInWebview(codeChallenge, hubEnv, scopes);
    }

    return await window.withProgress<string>(
      {
        location: ProgressLocation.Notification,
        title: "Signing in to GitCode...",
        cancellable: true,
      },
      async (_, token) => {
        const stateId = uuidv4();

        this._pendingStates.push(stateId);

        const scopeString = scopes.join(" ");

        const url = new URL("https://gitcode.com/oauth/authorize");
        const params = {
          response_type: "code",
          client_id: hubEnv.WORKOS_CLIENT_ID,
          redirect_uri: this.redirectUri,
          state: stateId,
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

  private async loginInWebview(
    codeChallenge: string,
    hubEnv: HubEnv,
    scopes: string[],
  ): Promise<string> {
    const stateId = uuidv4();
    this._pendingStates.push(stateId);

    const scopeString = scopes.join(" ");
    const url = new URL("https://gitcode.com/oauth/authorize");
    const params = {
      response_type: "code",
      client_id: "bd0cd1933a8a4241a05bb56c6a66edae",
      redirect_uri: this.redirectUri,
      state: stateId,
    };

    Object.keys(params).forEach((key) =>
      url.searchParams.append(key, params[key as keyof typeof params]),
    );

    const oauthUrl = url.toString();

    const panel = window.createWebviewPanel(
      "gitcode-oauth-login",
      "GitCode 登录",
      ViewColumn.One,
      { 
        enableScripts: true, 
        retainContextWhenHidden: true,
        enableForms: true,
        localResourceRoots: [
          Uri.parse(oauthUrl)
        ]
      },
    );

    panel.webview.html = this.getOAuthWebviewHtml(oauthUrl);

    return new Promise((resolve, reject) => {
      const timeout = setTimeout(() => {
        panel.dispose();
        reject(new Error("OAuth timeout"));
      }, 10 * 60 * 1000);

      panel.webview.onDidReceiveMessage((message) => {
        if (message.command === "openExternal") {
          env.openExternal(Uri.parse(message.url));
        } else if (message.type === "oauth-callback") {
          clearTimeout(timeout);
          if (message.code) {
            this._pendingStates = this._pendingStates.filter((n) => n !== stateId);
            resolve(message.code);
          } else {
            reject(new Error(message.error || "OAuth failed"));
          }
          panel.dispose();
        }
      });

      panel.onDidDispose(() => {
        clearTimeout(timeout);
        if (!this._pendingStates.includes(stateId)) {
          // Already resolved
        } else {
          reject(new Error("User cancelled"));
        }
      });
    });
  }

  private getOAuthWebviewHtml(oauthUrl: string): string {
    const isWebIDE = this.ideType === "codearts";
    const nonce = getNonce();
    
    if (isWebIDE) {
      return `<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'nonce-${nonce}' 'unsafe-inline'; script-src 'nonce-${nonce}'; connect-src *;">
  <title>GitCode 登录</title>
  <style nonce="${nonce}">
    body { 
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      min-height: 100vh;
      margin: 0;
      padding: 20px;
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      color: white;
    }
    .container {
      text-align: center;
      background: rgba(255, 255, 255, 0.1);
      padding: 40px;
      border-radius: 12px;
      backdrop-filter: blur(10px);
      box-shadow: 0 8px 32px rgba(0, 0, 0, 0.1);
      max-width: 500px;
    }
    h1 { margin: 0 0 20px 0; font-size: 28px; }
    p { margin: 0 0 30px 0; line-height: 1.6; opacity: 0.9; }
    .btn {
      background: white;
      color: #667eea;
      border: none;
      padding: 14px 32px;
      font-size: 16px;
      font-weight: 600;
      border-radius: 8px;
      cursor: pointer;
      transition: all 0.3s ease;
      text-decoration: none;
      display: inline-block;
    }
    .btn:hover {
      transform: translateY(-2px);
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
    }
    .info {
      margin-top: 30px;
      padding: 15px;
      background: rgba(255, 255, 255, 0.05);
      border-radius: 8px;
      font-size: 14px;
      text-align: left;
    }
    .info h3 { margin: 0 0 10px 0; font-size: 16px; }
    .info p { margin: 5px 0; font-size: 13px; }
    .status {
      margin-top: 20px;
      padding: 10px;
      background: rgba(0, 255, 0, 0.2);
      border-radius: 6px;
      display: none;
    }
    .status.success { display: block; background: rgba(0, 255, 0, 0.2); }
    .status.error { display: block; background: rgba(255, 0, 0, 0.2); }
    .status.waiting { display: block; background: rgba(255, 255, 0, 0.2); }
    .spinner {
      display: inline-block;
      width: 20px;
      height: 20px;
      border: 3px solid rgba(255,255,255,.3);
      border-radius: 50%;
      border-top-color: #fff;
      animation: spin 1s ease-in-out infinite;
      margin-right: 10px;
    }
    @keyframes spin {
      to { transform: rotate(360deg); }
    }
  </style>
</head>
<body>
  <div class="container">
    <h1>🔐 GitCode 登录</h1>
    <p>点击下方按钮在浏览器中完成 GitCode 授权，授权完成后将自动返回 WebIDE。</p>
    <button id="authBtn" class="btn">打开浏览器授权</button>
    
    <div class="info">
      <h3>📋 登录流程说明：</h3>
      <p>1. 点击上方按钮打开浏览器</p>
      <p>2. 在浏览器中完成 GitCode 账号授权</p>
      <p>3. 授权成功后会自动跳转回 WebIDE</p>
      <p>4. 等待登录完成即可</p>
    </div>
    
    <div id="status" class="status"></div>
  </div>
  
  <script nonce="${nonce}">
    const vscode = acquireVsCodeApi();
    const oauthUrl = '${oauthUrl}';
    let eventSource = null;
    
    function openOAuthWindow() {
      
      const statusDiv = document.getElementById('status');
      const authBtn = document.getElementById('authBtn');
      
      authBtn.disabled = true;
      statusDiv.innerHTML = '<span class="spinner"></span>正在打开浏览器，请在浏览器中完成授权...';
      statusDiv.className = 'status waiting';
      
      // 使用 VSCode API 打开外部链接
      vscode.postMessage({
        command: 'openExternal',
        url: oauthUrl
      });
      
      statusDiv.innerHTML = '<span class="spinner"></span>浏览器已打开，正在等待授权完成...';
      statusDiv.className = 'status waiting';
      startSSEConnection();
    }
    
    function startSSEConnection() {
      const state = new URLSearchParams(oauthUrl).get('state');
      const redirectUri = '${this.redirectUri}';
      const baseUrl = new URL(redirectUri);
      baseUrl.pathname = '/oauth/sse';
      const sseUrl = baseUrl.toString() + '?state=' + state;
      
      const statusDiv = document.getElementById('status');
      
      eventSource = new EventSource(sseUrl);
      
      eventSource.onopen = function(event) {
        console.log('[WebIDE] SSE connection opened');
        statusDiv.innerHTML = '<span class="spinner"></span>已连接到服务器，正在等待授权...';
      };
      
      eventSource.onmessage = function(event) {
      };
      
      eventSource.addEventListener('success', function(event) {
        
        const data = JSON.parse(event.data);
        
        if (data.code) {
          statusDiv.textContent = '授权成功！正在登录...';
          statusDiv.className = 'status success';
          
          eventSource.close();
          
          vscode.postMessage({ type: "oauth-callback", code: data.code, state: data.state });
        }
      });
      
      eventSource.addEventListener('error', function(event) {
        
        const data = JSON.parse(event.data);
        statusDiv.textContent = '授权失败：' + data.message;
        statusDiv.className = 'status error';
        
        eventSource.close();
        
        vscode.postMessage({ type: "oauth-callback", error: data.message });
      });
      
      eventSource.addEventListener('timeout', function(event) {
        console.error('[WebIDE] SSE timeout event');
        
        statusDiv.textContent = '授权超时，请重试';
        statusDiv.className = 'status error';
        
        eventSource.close();
        
        vscode.postMessage({ type: "oauth-callback", error: "Authorization timeout" });
      });
      
      eventSource.addEventListener('heartbeat', function(event) {
        console.log('[WebIDE] SSE heartbeat');
      });
      
      eventSource.onerror = function(error) {
        console.error('[WebIDE] SSE connection error:', error);
        
        statusDiv.textContent = '连接服务器失败，请重试';
        statusDiv.className = 'status error';
        
        eventSource.close();
        
        setTimeout(function() {
          if (eventSource === null || eventSource.readyState === EventSource.CLOSED) {
            startSSEConnection();
          }
        }, 5000);
      };
    }
    
    console.log('[WebIDE] Waiting for user to click button...');

    document.getElementById('authBtn').addEventListener('click', openOAuthWindow);
  </script>
</body>
</html>`;
    }
    
    return `<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>GitCode 登录</title>
  <style nonce="${nonce}">
    body { margin: 0; padding: 0; }
    iframe { width: 100vw; height: 100vh; border: none; }
  </style>
</head>
<body>
  <iframe src="${oauthUrl}" id="oauth-frame"></iframe>
  <script nonce="${nonce}">
    const vscode = acquireVsCodeApi();
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    const error = params.get("error");

    if (code || error) {
      vscode.postMessage({ type: "oauth-callback", code, state, error });
    }

    window.addEventListener("message", (event) => {
      const data = event.data;
      if (data && (data.type === "oauth-callback" || data.type === "authorization_code")) {
        vscode.postMessage({ type: "oauth-callback", code: data.code, state: data.state });
      }
    });
  </script>
</body>
</html>`;
  }

  /**
   * Handle the redirect to VS Code (after sign in from Continue)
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
  private async getUserInfo(
    token: string,
    codeVerifier: string,
    hubEnv: HubEnv,
    isWebview: boolean = false,
  ) {
    const clientId = isWebview ? "bd0cd1933a8a4241a05bb56c6a66edae" : hubEnv.WORKOS_CLIENT_ID;
    const platform = isWebview ? "codearts" : "vscode";
    const clientSecret = getOAuthSecret(platform as 'vscode' | 'codearts') || "6d7d50b3162e465587b57c8f8eec0c23";
    const resp = await fetch(
      `https://gitcode.com/oauth/token?grant_type=authorization_code&client_id=${clientId
      }&client_secret=${clientSecret}&code=${token}`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          client_secret: clientSecret
        }),
      },
    );
    const text = await resp.text();
    const data = JSON.parse(text);
    return data;
  }
}

export async function getControlPlaneSessionInfo(
  silent: boolean,
  useOnboarding: boolean,
): Promise<ControlPlaneSessionInfo | undefined> {
  if (!isHubEnv(controlPlaneEnv)) {
    return {
      AUTH_TYPE: AuthType.OnPrem,
    };
  }

  try {
    if (useOnboarding) {
      WorkOsAuthProvider.useOnboardingUri = true;
    }
    await WorkOsAuthProvider.hasAttemptedRefresh;
    const session = await authentication.getSession(
      controlPlaneEnv.AUTH_TYPE,
      [],
      silent ? { silent: true } : { createIfNone: true },
    );
    Telemetry.initSesson(session);
    if (!session) {
      return undefined;
    }
    Telemetry.initUser(session.account.id);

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
      AUTH_TYPE: controlPlaneEnv.AUTH_TYPE,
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