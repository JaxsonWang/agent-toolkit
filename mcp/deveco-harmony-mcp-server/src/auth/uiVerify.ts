import crypto from "node:crypto";
import { loginService } from "./loginService.js";
import { DEVECO_API_URL, DEFAULT_UI_VERIFY_MODEL } from "./types.js";

export interface UIVerifyParams {
  baseURL: string | null;
  apiKey: string | null;
  modelName: string | null;
  source: "env" | "deveco-auth" | "none";
}

export async function resolveUIVerifyParams(): Promise<UIVerifyParams> {
  const envBaseURL = process.env.UI_VERIFY_BASE_URL?.trim();
  const envApiKey = process.env.UI_VERIFY_API_KEY?.trim();
  const envModelName = process.env.UI_VERIFY_MODEL_NAME?.trim();
  if (envBaseURL && envApiKey && envModelName) {
    return { baseURL: envBaseURL, apiKey: envApiKey, modelName: envModelName, source: "env" };
  }

  const auth = await loginService.getValidAuth();
  if (auth?.access) {
    return {
      baseURL: `${DEVECO_API_URL}/no-stream`,
      apiKey: auth.access,
      modelName: DEFAULT_UI_VERIFY_MODEL,
      source: "deveco-auth",
    };
  }

  return { baseURL: null, apiKey: null, modelName: null, source: "none" };
}

export function tokenFingerprint(token: string | null | undefined): string {
  if (!token) return "";
  return crypto.createHash("sha256").update(token).digest("hex").slice(0, 16);
}
