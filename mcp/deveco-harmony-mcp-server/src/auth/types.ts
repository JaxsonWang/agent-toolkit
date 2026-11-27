export interface UserInfo {
  userId: string;
  userName: string;
  accessToken: string;
  refreshToken: string;
  jwtToken: string;
  countryCode: string;
  language: string;
  isRealName: boolean;
}

export interface LoginResult {
  success: boolean;
  cancelled?: boolean;
  userInfo?: UserInfo;
  error?: string;
  unsupportedRegion?: boolean;
}

export interface TokenCheckResponse {
  status: boolean;
  userInfo?: {
    accessToken: string;
    refreshToken?: string;
    nationalCode: string;
    realName: string;
  };
}

export interface JwtPayload {
  userId: string;
  userName: string;
  exp?: number;
  iat?: number;
}

export interface LoginConfig {
  baseUrl: string;
  authUrl: string;
  tempTokenCheckUrl: string;
  jwtTokenCheckUrl: string;
  successRedirectUrl: string;
  failedRedirectUrl: string;
  appId: string;
  defaultPort: number;
  timeout: number;
}

export interface CallbackData {
  tempToken: string;
  siteId: string;
  quit?: string;
}

export interface HttpResponse {
  data: string;
  statusCode: number;
  headers: import("node:http").IncomingHttpHeaders;
}

export interface HttpRequestConfig {
  timeout?: number;
  headers?: Record<string, string>;
  params?: Record<string, string>;
}

export interface AuthInfo {
  type: "oauth";
  access: string;
  refresh: string;
  expires: number;
  userId?: string;
  userName?: string;
}

export const ACCESS_TOKEN_EXPIRES_MS = 30 * 60 * 1000;
export const DEVECO_BASE_URL = "https://cn.devecostudio.huawei.com";
export const DEVECO_API_URL = `${DEVECO_BASE_URL}/sse/codeGenie/maas/v2`;
export const DEFAULT_UI_VERIFY_MODEL = "Qwen3_5_397B_A17B_w8a8_single";

export const DEFAULT_CONFIG: LoginConfig = {
  baseUrl: DEVECO_BASE_URL,
  authUrl: "console/DevEcoIDE/apply",
  tempTokenCheckUrl: "authrouter/auth/api/temptoken/check",
  jwtTokenCheckUrl: "authrouter/auth/api/jwToken/check",
  successRedirectUrl: "console/DevEcoCode/loginSuccess",
  failedRedirectUrl: "console/DevEcoCode/loginFailed",
  appId: "1008",
  defaultPort: 10101,
  timeout: 600000,
};
