import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import { switchProjectRoot } from "../runtime/project.js";
import { toolError } from "../runtime/errors.js";

export function registerSwitchCwdTool(server: McpServer): void {
  server.registerTool(
    "switch_cwd",
    {
      title: "Switch Harmony Project Root",
      description:
        "Switch the HarmonyOS project root used by build_project, start_app, verify_ui, hdc_log, and arkts_check. Use before build/run when the MCP process cwd is not the target project root.",
      inputSchema: {
        project_path: z.string().min(1).describe("Target HarmonyOS project directory. Relative paths resolve from the MCP process cwd."),
      },
      annotations: {
        readOnlyHint: false,
        destructiveHint: false,
        idempotentHint: true,
        openWorldHint: false,
      },
    },
    async ({ project_path }) => {
      try {
        const result = await switchProjectRoot(project_path);
        const lines = [`Session project root updated to ${result.root}.`];
        if (!result.isHarmony) {
          lines.push(
            "Warning: this does not look like a HarmonyOS application root; expected AppScope/app.json5 or build-profile.json5 plus oh-package.json5.",
          );
        }
        return {
          content: [{ type: "text" as const, text: lines.join("\n") }],
          structuredContent: result,
        };
      } catch (error) {
        return toolError(error, "Pass the HarmonyOS application root, not an entry module directory.");
      }
    },
  );
}
