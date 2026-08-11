import fs from "node:fs/promises";
import path from "node:path";

let currentProjectRoot: string | undefined;

async function isFile(file: string): Promise<boolean> {
  return fs.stat(file).then((info) => info.isFile()).catch(() => false);
}

async function isDirectory(file: string): Promise<boolean> {
  return fs.stat(file).then((info) => info.isDirectory()).catch(() => false);
}

function initialRootCandidate(): string {
  return (
    process.env.DEVECO_PROJECT_ROOT ||
    process.env.PROJECT_ROOT ||
    process.env.CLAUDE_PROJECT_DIR ||
    process.env.INIT_CWD ||
    process.cwd()
  );
}

export async function isHarmonyApplicationRoot(dir: string): Promise<boolean> {
  if (await isFile(path.join(dir, "AppScope", "app.json5"))) return true;
  if (!(await isFile(path.join(dir, "build-profile.json5")))) return false;
  if (await isFile(path.join(dir, "oh-package.json5"))) return true;
  if (await isFile(path.join(dir, "oh-package.json"))) return true;
  return false;
}

export async function resolveProjectRoot(): Promise<string> {
  const root = currentProjectRoot ?? initialRootCandidate();
  const resolved = path.isAbsolute(root) ? path.normalize(root) : path.resolve(process.cwd(), root);
  const real = await fs.realpath(resolved).catch(() => resolved);
  if (!(await isDirectory(real))) throw new Error(`Project root is not a directory: ${real}`);
  return real;
}

export async function switchProjectRoot(input: string): Promise<{ root: string; isHarmony: boolean }> {
  const trimmed = input.trim();
  if (!trimmed) throw new Error("project_path must not be empty");
  const resolved = path.isAbsolute(trimmed) ? path.normalize(trimmed) : path.resolve(process.cwd(), trimmed);
  const real = await fs.realpath(resolved);
  if (!(await isDirectory(real))) throw new Error(`Not a directory or not found: ${real}`);
  currentProjectRoot = real;
  return { root: real, isHarmony: await isHarmonyApplicationRoot(real) };
}

export async function requirePathInsideProject(projectRoot: string, value: string, label: string): Promise<string> {
  const resolved = path.resolve(projectRoot, value);
  const realProject = await fs.realpath(projectRoot).catch(() => projectRoot);
  const realResolved = await fs.realpath(resolved).catch(() => resolved);
  const normalizedProject = path.normalize(realProject);
  const normalizedResolved = path.normalize(realResolved);
  const prefix = normalizedProject.endsWith(path.sep) ? normalizedProject : normalizedProject + path.sep;
  if (normalizedResolved !== normalizedProject && !normalizedResolved.startsWith(prefix)) {
    throw new Error(`${label} must stay inside project root. Got: ${value}`);
  }
  return normalizedResolved;
}
