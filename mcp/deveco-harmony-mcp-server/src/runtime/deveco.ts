import fs from "node:fs/promises";
import path from "node:path";
import semver from "semver";

const MIN_DEVECO_STUDIO_VERSION = "6.0.0";

function binary(name: string): string {
  return process.platform === "win32" ? `${name}.exe` : name;
}

function devEcoHomeCandidates(home: string): string[] {
  const normalized = home.trim();
  if (!normalized) return [];
  const candidates = [normalized];
  if (process.platform !== "win32" && path.basename(normalized) !== "Contents") {
    candidates.push(path.join(normalized, "Contents"));
  }
  return candidates;
}

function defaults(): string[] {
  if (process.platform === "darwin") return ["/Applications/DevEco-Studio.app"];
  if (process.platform === "linux") {
    const home = String(process.env.HOME || "").trim();
    return [home ? path.join(home, "devecostudio") : "", home ? path.join(home, "DevEco-Studio") : ""].filter(Boolean);
  }
  const home = String(process.env.USERPROFILE || "").trim();
  return [
    "D:\\DevEco Studio",
    "C:\\Program Files\\Huawei\\DevEco Studio",
    "C:\\Program Files\\DevEco Studio",
    "C:\\Program Files (x86)\\DevEco Studio",
    home ? path.join(home, "DevEco Studio") : "",
  ].filter(Boolean);
}

async function isDir(file: string): Promise<boolean> {
  return fs.stat(file).then((info) => info.isDirectory()).catch(() => false);
}

async function fileExists(file: string): Promise<boolean> {
  return fs.stat(file).then((info) => info.isFile()).catch(() => false);
}

export function nodePath(home: string): string {
  return process.platform === "win32"
    ? path.join(home, "tools", "node", "node.exe")
    : path.join(home, "tools", "node", "bin", "node");
}

export function hdcPath(home: string): string {
  return path.join(home, "sdk", "default", "openharmony", "toolchains", binary("hdc"));
}

function productInfoPath(home: string): string {
  if (process.platform === "darwin") return path.join(home, "Resources", "product-info.json");
  return path.join(home, "product-info.json");
}

async function readDevEcoStudioVersion(home: string): Promise<string | undefined> {
  try {
    const raw = await fs.readFile(productInfoPath(home), "utf8");
    const parsed = JSON.parse(raw) as { version?: unknown };
    if (typeof parsed.version !== "string") return undefined;
    return semver.coerce(parsed.version)?.version;
  } catch {
    return undefined;
  }
}

export async function resolveDevEcoHome(input: string): Promise<string | undefined> {
  for (const candidate of devEcoHomeCandidates(input)) {
    if (!(await isDir(candidate))) continue;
    if (!(await fileExists(nodePath(candidate)))) continue;
    const version = await readDevEcoStudioVersion(candidate);
    if (version && !semver.gte(version, MIN_DEVECO_STUDIO_VERSION)) {
      throw new Error(`DevEco Studio ${version} is too old. Require >= ${MIN_DEVECO_STUDIO_VERSION}.`);
    }
    return candidate;
  }
  return undefined;
}

export async function findDevEcoHome(): Promise<string> {
  const env = String(process.env.DEVECO_HOME || "").trim();
  if (env) {
    const home = await resolveDevEcoHome(env);
    if (home) return home;
    throw new Error(`DEVECO_HOME is set but invalid: ${env}`);
  }

  for (const item of defaults()) {
    const home = await resolveDevEcoHome(item);
    if (home) return home;
  }

  throw new Error("DevEco Studio path not found. Set DEVECO_HOME and retry.");
}
