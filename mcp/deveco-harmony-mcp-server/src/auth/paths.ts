import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const APP_DIR = "deveco-harmony-mcp-server";

function baseConfigDir(): string {
  return process.env.XDG_CONFIG_HOME?.trim() || path.join(os.homedir(), ".config");
}

function baseDataDir(): string {
  return process.env.XDG_DATA_HOME?.trim() || path.join(os.homedir(), ".local", "share");
}

export function configDir(): string {
  return path.join(baseConfigDir(), APP_DIR);
}

export function dataDir(): string {
  return path.join(baseDataDir(), APP_DIR);
}

export function ensurePrivateDir(dir: string): void {
  if (!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
}

export function authFilePath(): string {
  return path.join(configDir(), "auth.json");
}

export function tokenFilePath(): string {
  return path.join(configDir(), "token.enc");
}

export function keyDirPath(): string {
  return path.join(configDir(), "keys");
}

export function wrappedDekPath(): string {
  return path.join(configDir(), "token.dek");
}
