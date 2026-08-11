import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import { findDevEcoHome, hdcPath } from "../runtime/deveco.js";
import { runCommand } from "../runtime/command.js";
import { toolError } from "../runtime/errors.js";

function pick(input: string, prefix: string, lines: number): string[] {
  const list = input
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean);
  const filtered = prefix ? list.filter((item) => item.includes(prefix)) : list;
  return filtered.slice(Math.max(0, filtered.length - lines));
}

function target(device: string | null | undefined): string[] {
  return device ? ["-t", device] : [];
}

export function registerHdcLogTool(server: McpServer): void {
  server.registerTool(
    "hdc_log",
    {
      title: "Harmony HDC Log",
      description:
        "Collect, clear, or list HarmonyOS device logs through DevEco Studio hdc. Prefer this over raw hdc shell commands for device log work.",
      inputSchema: {
        action: z.enum(["collect", "clear", "list_devices"]).describe("Action to perform."),
        device_id: z.string().optional().nullable().describe("Optional hdc target id."),
        log_prefix: z.string().default("[VCODER_DEBUG]").describe("Log prefix filter. Pass an empty string to disable prefix filtering."),
        lines: z.number().int().min(1).max(5000).default(2000).describe("Number of matching log lines to return."),
      },
      annotations: {
        readOnlyHint: false,
        destructiveHint: false,
        idempotentHint: false,
        openWorldHint: true,
      },
    },
    async ({ action, device_id, log_prefix, lines }) => {
      try {
        const home = await findDevEcoHome();
        const hdc = hdcPath(home);

        if (action === "list_devices") {
          const out = await runCommand([hdc, "list", "targets"], { timeoutMs: 30_000 });
          if (out.exitCode !== 0) throw new Error(`hdc list targets failed (code=${out.exitCode}): ${out.stderr || out.stdout}`);
          const devices = out.stdout
            .split(/\r?\n/)
            .map((item) => item.trim())
            .filter((item) => item && !item.includes("[Empty]"));
          const text = devices.length ? ["Connected devices:", ...devices.map((item, i) => `${i + 1}. ${item}`)].join("\n") : "No connected devices detected.";
          return { content: [{ type: "text" as const, text }], structuredContent: { deviceCount: devices.length, devices } };
        }

        if (action === "clear") {
          const out = await runCommand([hdc, ...target(device_id), "shell", "hilog", "-r"], { timeoutMs: 30_000 });
          if (out.exitCode !== 0) throw new Error(`hdc hilog -r failed (code=${out.exitCode}): ${out.stderr || out.stdout}`);
          return {
            content: [{ type: "text" as const, text: [`Device log buffer cleared.`, `device: ${device_id || "default"}`].join("\n") }],
            structuredContent: { device: device_id || "default" },
          };
        }

        const out = await runCommand([hdc, ...target(device_id), "shell", "hilog", "-x"], { timeoutMs: 60_000 });
        if (out.exitCode !== 0) throw new Error(`hdc hilog -x failed (code=${out.exitCode}): ${out.stderr || out.stdout}`);
        const logs = pick(out.stdout, log_prefix ?? "", lines ?? 2000);
        if (!logs.length) {
          return {
            content: [{ type: "text" as const, text: [`No matching logs found.`, `device: ${device_id || "default"}`, `prefix: ${log_prefix}`].join("\n") }],
            structuredContent: { lineCount: 0, logs: [] },
          };
        }
        return {
          content: [
            {
              type: "text" as const,
              text: [
                "Log collection successful.",
                `device: ${device_id || "default"}`,
                `prefix: ${log_prefix}`,
                `count: ${logs.length}`,
                "",
                "--- Log Content ---",
                ...logs,
              ].join("\n"),
            },
          ],
          structuredContent: { lineCount: logs.length, logs },
        };
      } catch (error) {
        return toolError(error, "Check DEVECO_HOME and make sure a HarmonyOS device/emulator is connected.");
      }
    },
  );
}
