import crypto from "node:crypto";
import { spawn } from "node:child_process";
import { LoginCancelledError, UnsupportedRegionError } from "./errors.js";
import { httpClient } from "./httpClient.js";
import { LocalAuthServer } from "./localAuthServer.js";
import { clearAuth, clearJwtToken, loadAuth, loadJwtToken, saveAuth, saveJwtToken } from "./storage.js";
import type { AuthInfo, JwtPayload, LoginConfig, LoginResult, TokenCheckResponse, UserInfo } from "./types.js";
import { ACCESS_TOKEN_EXPIRES_MS, DEFAULT_CONFIG } from "./types.js";

const REFRESH_SKEW_MS = 60_000;

export class LoginService {
  private readonly config: LoginConfig;
  private server: LocalAuthServer | null = null;
  private userInfo: UserInfo | null = null;

  constructor(config?: Partial<LoginConfig>) {
    this.config = { ...DEFAULT_CONFIG, ...config };
  }

  async login(): Promise<LoginResult> {
    try {
      const clientSecret = crypto.randomUUID().replace(/-/g, "");
      this.server = new LocalAuthServer(
        this.config.defaultPort,
        clientSecret,
        this.config.baseUrl,
        this.config.successRedirectUrl,
        this.config.failedRedirectUrl,
      );
      await this.server.start();
      const callbackPromise = this.server.waitForCallback(this.config.timeout);
      await this.openLoginPage(this.server.getPort(), clientSecret);
      const callbackData = await callbackPromise;
      const jwtToken = await this.getJwtToken(callbackData.tempToken);
      const userInfo = await this.getUserInfoFromJwt(jwtToken);
      saveJwtToken(jwtToken);
      saveAuth({
        type: "oauth",
        access: userInfo.accessToken,
        refresh: userInfo.refreshToken,
        expires: Date.now() + ACCESS_TOKEN_EXPIRES_MS,
        userId: userInfo.userId,
        userName: userInfo.userName,
      });
      this.userInfo = userInfo;
      return { success: true, userInfo };
    } catch (error) {
      if (error instanceof LoginCancelledError) return { success: false, cancelled: true, error: error.message };
      if (error instanceof UnsupportedRegionError) {
        return { success: false, unsupportedRegion: true, error: "Sorry, only China site accounts are currently supported" };
      }
      return { success: false, error: error instanceof Error ? error.message : String(error) };
    } finally {
      if (this.server) {
        await this.server.stop().catch(() => undefined);
        this.server = null;
      }
    }
  }

  cancel(): void {
    this.server?.cancel();
  }

  logout(): void {
    clearAuth();
    clearJwtToken();
    this.userInfo = null;
  }

  status(): { loggedIn: boolean; userName?: string; userId?: string; expires?: number; expiresInSeconds?: number; authFile: boolean; tokenFile: boolean } {
    const auth = loadAuth();
    const jwt = loadJwtToken();
    return {
      loggedIn: Boolean(auth?.access || jwt),
      userName: auth?.userName,
      userId: auth?.userId,
      expires: auth?.expires,
      expiresInSeconds: auth?.expires ? Math.max(0, Math.floor((auth.expires - Date.now()) / 1000)) : undefined,
      authFile: Boolean(auth),
      tokenFile: Boolean(jwt),
    };
  }

  async getValidAuth(): Promise<AuthInfo | null> {
    const auth = loadAuth();
    if (auth?.access && auth.expires > Date.now() + REFRESH_SKEW_MS) return auth;

    const jwtToken = this.userInfo?.jwtToken ?? loadJwtToken();
    if (!jwtToken) return auth?.access ? auth : null;

    const refreshed = await this.refreshToken(jwtToken);
    if (!refreshed?.accessToken) return auth?.access ? auth : null;

    const payload = this.parseJwt(jwtToken);
    const next: AuthInfo = {
      type: "oauth",
      access: refreshed.accessToken,
      refresh: refreshed.refreshToken,
      expires: Date.now() + ACCESS_TOKEN_EXPIRES_MS,
      userId: auth?.userId || payload.userId,
      userName: auth?.userName || payload.userName,
    };
    saveAuth(next);
    return next;
  }

  private openLoginPage(port: number, clientSecret: string): Promise<void> {
    const loginUrl = `${this.config.baseUrl}/${this.config.authUrl}?port=${port}&appid=${this.config.appId}&code=${clientSecret}`;
    const platform = process.platform;
    const command = platform === "win32" ? process.env.ComSpec || "cmd.exe" : platform === "darwin" ? "open" : "xdg-open";
    const args = platform === "win32" ? ["/c", "start", "", loginUrl] : [loginUrl];

    return new Promise((resolve, reject) => {
      const child = spawn(command, args, { stdio: "ignore", detached: true });
      child.on("error", (error) => reject(new Error("Failed to open login page", { cause: error })));
      child.on("spawn", () => {
        child.unref();
        resolve();
      });
    });
  }

  private async getJwtToken(tempToken: string): Promise<string> {
    const actualTempToken = tempToken.split("&")[0]!;
    const response = await httpClient.get(`${this.config.baseUrl}/${this.config.tempTokenCheckUrl}`, {
      params: {
        tempToken: actualTempToken,
        site: "CN",
        version: "1.0.0",
        appid: this.config.appId,
      },
    });
    if (response.statusCode !== 200) throw new Error(`Failed to get jwtToken: ${response.statusCode}`);
    const jwtToken = response.data.trim();
    if (jwtToken.split(".").length !== 3) throw new Error("Invalid jwtToken format");
    return jwtToken;
  }

  private async getUserInfoFromJwt(jwtToken: string): Promise<UserInfo> {
    const tokenInfo = await this.checkJwtToken(jwtToken, false);
    if (!tokenInfo.status || !tokenInfo.userInfo?.accessToken) throw new Error("Invalid jwtToken: missing userInfo");
    const payload = this.parseJwt(jwtToken);
    return {
      userId: payload.userId,
      userName: payload.userName,
      accessToken: tokenInfo.userInfo.accessToken,
      refreshToken: tokenInfo.userInfo.refreshToken ?? "",
      jwtToken,
      countryCode: "CN",
      language: "zh_CN",
      isRealName: tokenInfo.userInfo.realName === "true",
    };
  }

  private async checkJwtToken(jwtToken: string, refresh: boolean): Promise<TokenCheckResponse> {
    const response = await httpClient.get(`${this.config.baseUrl}/${this.config.jwtTokenCheckUrl}`, {
      headers: {
        refresh: refresh ? "true" : "false",
        jwtToken,
      },
    });
    if (response.statusCode !== 200) throw new Error(`Failed to check jwtToken: ${response.statusCode}`);
    return httpClient.parseJson(response);
  }

  parseJwt(token: string): JwtPayload {
    const parts = token.split(".");
    if (parts.length !== 3) throw new Error("Invalid jwtToken format");
    const payload = parts[1]!;
    const base64Url = payload.replace(/-/g, "+").replace(/_/g, "/");
    const base64 = base64Url.padEnd(base64Url.length + ((4 - (base64Url.length % 4)) % 4), "=");
    const parsed = JSON.parse(Buffer.from(base64, "base64").toString("utf8")) as Record<string, unknown>;
    return {
      userId: typeof parsed.userId === "string" ? parsed.userId : "",
      userName: typeof parsed.userName === "string" ? parsed.userName : "",
      exp: typeof parsed.exp === "number" ? parsed.exp : undefined,
      iat: typeof parsed.iat === "number" ? parsed.iat : undefined,
    };
  }

  async refreshToken(jwtToken: string): Promise<{ accessToken: string; refreshToken: string } | null> {
    try {
      const result = await this.checkJwtToken(jwtToken, true);
      if (!result.status || !result.userInfo?.accessToken) return null;
      return {
        accessToken: result.userInfo.accessToken,
        refreshToken: result.userInfo.refreshToken ?? "",
      };
    } catch {
      return null;
    }
  }
}

export const loginService = new LoginService();
