import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { createRequire } from "node:module";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { z } from "zod";
import { findDevEcoHome } from "../runtime/deveco.js";
import { resolveUIVerifyParams, tokenFingerprint } from "../auth/uiVerify.js";
import { resolveProjectRoot, requirePathInsideProject } from "../runtime/project.js";
import { toolError } from "../runtime/errors.js";
import { callUIVerification, isUIVerificationTool, stopUIVerification } from "../runtime/uiVerification.js";

type Bridge = {
  init(logDir: string, worktree: string, devecoHome: string, baseURL: string | null, apiKey: string | null, modelName: string | null): Promise<void> | void;
  callTool(toolName: string, argsJson: string): Promise<string> | string;
  listTools?: () => string;
  stop?: () => Promise<void> | void;
};

const require = createRequire(import.meta.url);
let bridge: Bridge | undefined;

let gate: Promise<void> = Promise.resolve();
let boundKey = "";

function loadBridge(): Bridge {
  if (bridge) return bridge;
  try {
    bridge = require("@deveco-codegenie/mcp-bridge") as Bridge;
    return bridge;
  } catch (error) {
    throw new Error("mcp-bridge native module is not available on this platform or installation. Reinstall with pnpm install, then pnpm build.", {
      cause: error,
    });
  }
}

async function ensureInitialized(worktree: string): Promise<void> {
  const nativeBridge = loadBridge();
  const devecoHome = await findDevEcoHome();
  const { baseURL, apiKey, modelName, source } = await resolveUIVerifyParams();
  const key = JSON.stringify({ worktree, devecoHome, baseURL, modelName, source, token: tokenFingerprint(apiKey) });
  gate = gate.then(async () => {
    if (boundKey === key) return;
    const logDir = path.join(process.env.XDG_DATA_HOME || path.join(os.homedir(), ".local", "share", "deveco-harmony-mcp-server"), "log");
    fs.mkdirSync(logDir, { recursive: true });
    await nativeBridge.init(logDir, worktree, devecoHome, baseURL, apiKey, modelName);
    boundKey = key;
  });
  await gate;
}

function textFromCallResult(result: unknown): string {
  if (!result || typeof result !== "object") return JSON.stringify(result, null, 2);
  const maybe = result as { content?: unknown };
  if (!Array.isArray(maybe.content)) return JSON.stringify(result, null, 2);
  const text = maybe.content
    .map((item) => (item && typeof item === "object" && typeof (item as { text?: unknown }).text === "string" ? (item as { text: string }).text : ""))
    .filter(Boolean)
    .join("\n");
  return text || JSON.stringify(result, null, 2);
}

async function callHarmonyTool(toolName: string, args: Record<string, unknown>): Promise<{ text: string; raw: unknown; isError?: boolean }> {
  const worktree = await resolveProjectRoot();
  if (isUIVerificationTool(toolName)) {
    const raw = await callUIVerification(worktree, toolName, args);
    return { text: textFromCallResult(raw), raw, isError: raw.isError };
  }
  await ensureInitialized(worktree);
  const resultJson = await loadBridge().callTool(toolName, JSON.stringify(args));
  const raw = JSON.parse(String(resultJson)) as { isError?: boolean };
  return { text: textFromCallResult(raw), raw, isError: raw.isError };
}

function omitNil(record: Record<string, unknown>): Record<string, unknown> {
  return Object.fromEntries(Object.entries(record).filter(([, value]) => value !== undefined && value !== null));
}

async function sanitizePathParams(record: Record<string, unknown>): Promise<Record<string, unknown>> {
  const projectRoot = await resolveProjectRoot();
  const copy = { ...record };
  for (const key of ["log_path", "dirname", "filePath", "filepath", "path"]) {
    if (typeof copy[key] === "string" && copy[key]) {
      copy[key] = await requirePathInsideProject(projectRoot, copy[key], key);
    }
  }
  return copy;
}

export function registerHarmonyBridgeTools(server: McpServer): void {
  server.registerTool(
    "build_project",
    {
      title: "Build Harmony Project",
      description:
        "Build the current HarmonyOS project through DevEco Studio native bridge. Default is incremental debug build; set clean=true only when explicitly requested or after ruling out code issues.",
      inputSchema: {
        build_mode: z.string().optional().nullable().describe("Build mode name from build-profile.json5 buildModeSet, e.g. debug or release. Defaults to debug."),
        clean: z.boolean().optional().nullable().describe("Whether to clean before build. Defaults to false; avoid for normal incremental builds."),
        enable_inspector_source_jump: z.boolean().optional().nullable().describe("Enable source jump metadata for UI inspector."),
        log_path: z.string().optional().nullable().describe("Optional build log path. Must resolve inside the project root."),
        module: z.string().optional().nullable().describe("Optional module/target such as entry@default. Omit to build the whole app."),
        product: z.string().optional().nullable().describe("Optional product name for whole-app builds."),
      },
      annotations: {
        readOnlyHint: false,
        destructiveHint: false,
        idempotentHint: false,
        openWorldHint: true,
      },
    },
    async (args) => {
      try {
        const payload = await sanitizePathParams(omitNil(args));
        const result = await callHarmonyTool("build_project", payload);
        return { isError: result.isError, content: [{ type: "text" as const, text: result.text }], structuredContent: { raw: result.raw } };
      } catch (error) {
        return toolError(error, "Check DEVECO_HOME, project root, signing/build-profile config, then rerun build_project.");
      }
    },
  );

  server.registerTool(
    "start_app",
    {
      title: "Start Harmony App",
      description:
        "Deploy/start the current HarmonyOS app on a connected device or emulator through DevEco Studio native bridge. Run build_project successfully before this tool.",
      inputSchema: {
        ability: z.string().optional().nullable().describe("Ability name to start. Defaults to EntryAbility."),
        hvd: z.string().optional().nullable().describe("Target device name or serial, e.g. 127.0.0.1:5555. Omit to let DevEco choose/list."),
        module: z.string().optional().nullable().describe("Module name. Defaults to entry."),
        target: z.string().optional().nullable().describe("Build target. Defaults to default."),
      },
      annotations: {
        readOnlyHint: false,
        destructiveHint: false,
        idempotentHint: false,
        openWorldHint: true,
      },
    },
    async (args) => {
      try {
        const result = await callHarmonyTool("start_app", omitNil(args));
        return { isError: result.isError, content: [{ type: "text" as const, text: result.text }], structuredContent: { raw: result.raw } };
      } catch (error) {
        return toolError(error, "Run build_project first and check that a HarmonyOS device/emulator is available.");
      }
    },
  );

  server.registerTool(
    "verify_ui",
    {
      title: "Verify Harmony UI",
      description:
        "Run natural-language UI verification with the upstream ui-verification-mcp engine. This is opt-in and expensive; call only when explicitly requested. Report failType accurately: verification_failed, unsupported, invalid_plan, execution_error, or inconclusive. A service/tool failure is not an app failure.",
      inputSchema: {
        testPlan: z.string().min(1).describe("Natural-language test plan with steps and expected UI results."),
        bundleName: z.string().optional().nullable().describe("App bundle name. Omit to auto-detect from project."),
        device: z.string().optional().nullable().describe("Device name substring or serial. Required in multi-device environments."),
        freshStart: z.boolean().default(false).describe("Restart app before test."),
      },
      annotations: {
        readOnlyHint: false,
        destructiveHint: false,
        idempotentHint: false,
        openWorldHint: true,
      },
    },
    async (args) => {
      try {
        const params = await resolveUIVerifyParams();
        if (!params.baseURL || !params.apiKey || !params.modelName) {
          return toolError(
            "verify_ui is not configured: no UI_VERIFY_* env config and no DevEco auth token.",
            "Run deveco_auth_login first, or set UI_VERIFY_BASE_URL/UI_VERIFY_API_KEY/UI_VERIFY_MODEL_NAME in the MCP client environment.",
          );
        }
        const result = await callHarmonyTool("verify_ui", omitNil(args));
        return { isError: result.isError, content: [{ type: "text" as const, text: result.text }], structuredContent: { raw: result.raw } };
      } catch (error) {
        return toolError(error, "Use one focused user-story test plan per verify_ui call and ensure the app is installed/running.");
      }
    },
  );

  server.registerTool(
    "get_ui_verification_log",
    {
      title: "Get Harmony UI Verification Log",
      description:
        "Get device runtime logs collected by a previous verify_ui task. Use the id returned by verify_ui; pass searchKeywords as an empty string when the full log is needed.",
      inputSchema: {
        id: z.string().min(1).describe("Verification task id returned by verify_ui."),
        maxLogSize: z.number().int().optional().nullable().describe("Optional total log character limit. Defaults to 5000; pass -1 for no limit."),
        searchKeywords: z.string().optional().nullable().describe("Optional log search keyword. Pass an empty string to request the complete log content."),
      },
      annotations: {
        readOnlyHint: true,
        destructiveHint: false,
        idempotentHint: true,
        openWorldHint: true,
      },
    },
    async (args) => {
      try {
        const result = await callHarmonyTool("get_ui_verification_log", omitNil(args));
        return { isError: result.isError, content: [{ type: "text" as const, text: result.text }], structuredContent: { raw: result.raw } };
      } catch (error) {
        return toolError(error, "Use the id returned by verify_ui, and narrow searchKeywords when the log is too large.");
      }
    },
  );

  server.registerTool(
    "save_ui_screenshot",
    {
      title: "Save Harmony UI Verification Screenshots",
      description:
        "Save screenshots captured by a previous verify_ui task. dirname is resolved from the project root and must stay inside the current HarmonyOS project.",
      inputSchema: {
        id: z.string().min(1).describe("Verification task id returned by verify_ui."),
        dirname: z.string().min(1).describe("Screenshot output directory. Relative paths resolve from the project root; absolute paths must stay inside it."),
      },
      annotations: {
        readOnlyHint: false,
        destructiveHint: false,
        idempotentHint: false,
        openWorldHint: false,
      },
    },
    async (args) => {
      try {
        const payload = await sanitizePathParams(omitNil(args));
        const result = await callHarmonyTool("save_ui_screenshot", payload);
        return { isError: result.isError, content: [{ type: "text" as const, text: result.text }], structuredContent: { raw: result.raw } };
      } catch (error) {
        return toolError(error, "Use the id returned by verify_ui, and choose a screenshot directory inside the current project root.");
      }
    },
  );
}

export async function stopHarmonyBridge(): Promise<void> {
  await stopUIVerification();
  await bridge?.stop?.();
}
