import fs from "node:fs";
import path from "node:path";
import { authFilePath, configDir, ensurePrivateDir, tokenFilePath } from "./paths.js";
import { decryptAuthData, decryptForLocalStorage, encryptAuthData, encryptForLocalStorage, isEncryptedBlob } from "./crypto.js";
import type { AuthInfo } from "./types.js";

const AUTH_PROVIDER = "deveco";

function readAuthData(): Record<string, unknown> {
  const file = authFilePath();
  if (!fs.existsSync(file)) return {};
  const raw = JSON.parse(fs.readFileSync(file, "utf8")) as Record<string, unknown>;
  return decryptAuthData(raw);
}

function writeAuthData(data: Record<string, unknown>): void {
  ensurePrivateDir(configDir());
  const file = authFilePath();
  const tmp = `${file}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(encryptAuthData(data), null, 2), { mode: 0o600 });
  fs.renameSync(tmp, file);
}

function isAuthInfo(value: unknown): value is AuthInfo {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Partial<AuthInfo>;
  return candidate.type === "oauth" && typeof candidate.access === "string" && typeof candidate.expires === "number";
}

export function saveAuth(info: AuthInfo): void {
  const data = readAuthData();
  data[AUTH_PROVIDER] = info;
  writeAuthData(data);
}

export function loadAuth(): AuthInfo | null {
  try {
    const data = readAuthData();
    const info = data[AUTH_PROVIDER];
    return isAuthInfo(info) ? info : null;
  } catch {
    return null;
  }
}

export function clearAuth(): void {
  try {
    const data = readAuthData();
    delete data[AUTH_PROVIDER];
    writeAuthData(data);
  } catch {
    const file = authFilePath();
    if (fs.existsSync(file)) fs.unlinkSync(file);
  }
}

export function saveJwtToken(token: string): void {
  if (!token) throw new Error("Token is empty");
  ensurePrivateDir(configDir());
  fs.writeFileSync(tokenFilePath(), JSON.stringify(encryptForLocalStorage(token), null, 2), { mode: 0o600 });
}

export function loadJwtToken(): string | null {
  try {
    const file = tokenFilePath();
    if (!fs.existsSync(file)) return null;
    const raw = JSON.parse(fs.readFileSync(file, "utf8")) as unknown;
    if (!isEncryptedBlob(raw)) return null;
    return decryptForLocalStorage(raw);
  } catch {
    clearJwtToken();
    return null;
  }
}

export function clearJwtToken(): void {
  const file = tokenFilePath();
  if (fs.existsSync(file)) fs.unlinkSync(file);
}

export function authStoragePaths(): { authFile: string; tokenFile: string; configDir: string } {
  return {
    authFile: authFilePath(),
    tokenFile: tokenFilePath(),
    configDir: configDir(),
  };
}
