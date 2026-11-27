import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import { toolError } from "../runtime/errors.js";
import { runDevEcoCli } from "../runtime/cli.js";

export function registerKnowledgeTool(server: McpServer): void {
  server.registerTool(
    "arkts_knowledge_search",
    {
      title: "HarmonyOS ArkTS Documentation",
      description:
        "Search or read local HarmonyOS documentation through the bundled DevEco CLI; no login required. First search concise API keywords, then read a documentId copied verbatim from the returned hits in a separate call. Search snippets are not full API documentation. Cite the returned Title/source. Existing question-only calls perform search.",
      inputSchema: {
        action: z.enum(["search", "read", "catalog"]).default("search"),
        question: z.string().min(2).max(1000).optional().describe("Search keywords; required for search. Use API symbols rather than a long sentence."),
        document_id: z.string().min(1).optional().describe("Exact documentId returned by search; required for read. Never derive it from a title."),
        limit: z.number().int().min(1).max(50).default(10).describe("Maximum search hits."),
      },
      annotations: {
        readOnlyHint: true,
        destructiveHint: false,
        idempotentHint: true,
        openWorldHint: false,
      },
    },
    async ({ action, question, document_id, limit }) => {
      try {
        const args = ["docs", action];
        if (action === "search") {
          if (!question?.trim()) throw new Error("question is required for search");
          args.push("--limit", String(limit), "--", ...question.trim().split(/\s+/));
        } else if (action === "read") {
          if (!document_id) throw new Error("document_id is required for read");
          args.push("--", document_id);
        }
        const result = await runDevEcoCli(args);
        const source = action === "read" ? document_id : `devecocli docs ${action}`;
        return {
          content: [{ type: "text" as const, text: `source: ${source}\n\n${result}` }],
          structuredContent: { action, question, source, result },
        };
      } catch (error) {
        return toolError(error, "Use search first, then read an exact documentId from its results. Reinstall dependencies if the bundled CLI is unavailable.");
      }
    },
  );
}
