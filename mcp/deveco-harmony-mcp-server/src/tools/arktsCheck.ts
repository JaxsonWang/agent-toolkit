import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import { findDevEcoHome, nodePath } from "../runtime/deveco.js";
import { assetPath } from "../runtime/package.js";
import { resolveProjectRoot, requirePathInsideProject } from "../runtime/project.js";
import { runCommand } from "../runtime/command.js";
import { toolError } from "../runtime/errors.js";

interface Diagnostic {
  file: string;
  line: number;
  column: number;
  severity: string;
  message: string;
  rule: string;
}

interface ScriptOutput {
  success?: boolean;
  error?: string;
  errors?: Diagnostic[];
  summary?: { errorCount?: number; warnCount?: number };
}

export function registerArktsCheckTool(server: McpServer): void {
  server.registerTool(
    "arkts_check",
    {
      title: "ArkTS Static Check",
      description:
        "Run fast ArkTS static checks on .ets files using DevEco Studio's Node runtime. Run after editing .ets files and before build_project.",
      inputSchema: {
        files: z.array(z.string().min(1)).min(1).max(100).describe("List of .ets file paths, relative to the project root or absolute inside it."),
      },
      annotations: {
        readOnlyHint: true,
        destructiveHint: false,
        idempotentHint: true,
        openWorldHint: false,
      },
    },
    async ({ files }) => {
      try {
        const projectRoot = await resolveProjectRoot();
        const home = await findDevEcoHome();
        const node = nodePath(home);
        const script = assetPath("arkts-check.cjs");

        const normalizedFiles = await Promise.all(
          files.map(async (file) => {
            if (!file.endsWith(".ets")) throw new Error(`arkts_check only accepts .ets files: ${file}`);
            const inside = await requirePathInsideProject(projectRoot, file, "files[]");
            return inside;
          }),
        );

        const out = await runCommand([node, script, "--project", projectRoot, "--deveco-home", home, "--files", ...normalizedFiles], {
          cwd: projectRoot,
          timeoutMs: 120_000,
          env: { ...process.env, DEVECO_HOME: home },
        });
        const stdout = out.stdout.trim();
        const stderr = out.stderr.trim();
        if (!stdout) throw new Error(stderr || `arkts-check exited with code ${out.exitCode} but produced no output`);

        let parsed: ScriptOutput;
        try {
          parsed = JSON.parse(stdout) as ScriptOutput;
        } catch {
          throw new Error(`Failed to parse arkts-check output: ${stdout.slice(0, 500)}`);
        }

        if (parsed.error && (!parsed.errors || parsed.errors.length === 0)) throw new Error(parsed.error);

        const diagnostics = parsed.errors ?? [];
        const errors = diagnostics.filter((d) => d.severity === "error");
        const warnCount = diagnostics.length - errors.length;
        if (errors.length === 0) {
          return {
            content: [{ type: "text" as const, text: `No errors found in ${normalizedFiles.length} file(s).` }],
            structuredContent: { errorCount: 0, warnCount, fileCount: normalizedFiles.length, diagnostics },
          };
        }

        const text = [
          `ArkTS check found ${errors.length} error(s):`,
          ...errors.map((d) => `${d.file}:${d.line}:${d.column} - ${d.severity}: ${d.message}${d.rule ? ` (${d.rule})` : ""}`),
        ].join("\n");
        return {
          isError: true,
          content: [{ type: "text" as const, text }],
          structuredContent: { errorCount: errors.length, warnCount, fileCount: normalizedFiles.length, diagnostics },
        };
      } catch (error) {
        return toolError(error, "Call switch_cwd first if the MCP project root is not your HarmonyOS project root.");
      }
    },
  );
}
