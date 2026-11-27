import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { CallToolResultSchema, type CallToolResult } from "@modelcontextprotocol/sdk/types.js";
import { createRequire } from "node:module";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { resolveUIVerifyParams } from "../auth/uiVerify.js";
import { findDevEcoHome, hdcPath } from "./deveco.js";

const require = createRequire(import.meta.url);
const names: Record<string, string> = {
  verify_ui: "verifyUI",
  get_ui_verification_log: "getLog",
  save_ui_screenshot: "saveScreenshot",
};

let client: Client | undefined;
let boundKey = "";
let pending: Promise<unknown> = Promise.resolve();

function verificationEntry(): string {
  // The upstream package has an empty exports map, so resolve its installed bin directory.
  for (const directory of require.resolve.paths("ui-verification-mcp") ?? []) {
    const entry = path.join(directory, "ui-verification-mcp", "dist", "uiVerification.mjs");
    if (fs.existsSync(entry)) return fs.realpathSync(entry);
  }
  throw new Error("ui-verification-mcp is not installed. Run pnpm install and pnpm build.");
}

export async function stopUIVerification(): Promise<void> {
  const current = client;
  client = undefined;
  boundKey = "";
  await current?.close();
}

export function isUIVerificationTool(name: string): boolean {
  return Object.hasOwn(names, name);
}

export function callUIVerification(worktree: string, name: string, args: Record<string, unknown>): Promise<CallToolResult> {
  // The child holds device/task state; keep initialization and calls in one queue.
  const call = pending.then(async () => {
    const params = await resolveUIVerifyParams();
    const home = await findDevEcoHome();
    const key = JSON.stringify({ worktree, home, ...params });
    if (!client || key !== boundKey) {
      await stopUIVerification();
      const logDir = path.join(process.env.XDG_DATA_HOME || path.join(os.homedir(), ".local", "share"), "deveco-harmony-mcp-server", "log", "ui-verification");
      fs.mkdirSync(logDir, { recursive: true });
      const env = Object.fromEntries(Object.entries(process.env).filter((entry): entry is [string, string] => entry[1] !== undefined));
      const transport = new StdioClientTransport({
        command: process.execPath,
        args: [verificationEntry(), logDir],
        cwd: worktree,
        stderr: "inherit",
        env: {
          ...env,
          LOG_PATH: logDir,
          UI_VERIFY_HDC_PATH: hdcPath(home),
          UI_VERIFY_BASE_URL: params.baseURL ?? "",
          UI_VERIFY_API_KEY: params.apiKey ?? "",
          UI_VERIFY_MODEL_NAME: params.modelName ?? "",
        },
      });
      const next = new Client({ name: "deveco-harmony-ui", version: "0.2.0" });
      next.onclose = () => {
        if (client === next) {
          client = undefined;
          boundKey = "";
        }
      };
      try {
        await next.connect(transport);
      } catch (error) {
        await transport.close();
        throw error;
      }
      client = next;
      boundKey = key;
    }
    return CallToolResultSchema.parse(await client.callTool({ name: names[name]!, arguments: args }, CallToolResultSchema, { timeout: 900_000 }));
  });
  pending = call.catch(() => undefined);
  return call;
}
