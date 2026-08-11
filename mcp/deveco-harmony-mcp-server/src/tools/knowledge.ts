import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import { toolError } from "../runtime/errors.js";
import { loginService } from "../auth/loginService.js";

const BASE_URL = "https://cn.devecostudio.huawei.com/codeGenie/bigSearch";
const MAX_RESULT_LENGTH = 5 * 1024;

interface KnowledgeResult {
  code?: number;
  desc?: string;
  answer?: { prompt?: string };
}

interface KnowledgeResponseSuccess {
  code?: number;
  body?: KnowledgeResult;
}

interface KnowledgeResponseError {
  error_code?: number;
  error_msg?: string;
}

type KnowledgeResponse = KnowledgeResponseSuccess | KnowledgeResponseError;

export function registerKnowledgeTool(server: McpServer): void {
  server.registerTool(
    "arkts_knowledge_search",
    {
      title: "HarmonyOS ArkTS Knowledge Search",
      description:
        "Search HarmonyOS / ArkTS / ArkUI knowledge. Requires DEVECO_ACCESS_TOKEN. Use before answering questions about .ets code, ArkUI decorators/lifecycle, @kit.* or @ohos.* APIs, and DevEco/hvigor build errors.",
      inputSchema: {
        question: z.string().min(2).max(1000).describe("Concise question with key symbols, APIs, decorators, lifecycle names, error text, or observed symptom."),
      },
      annotations: {
        readOnlyHint: true,
        destructiveHint: false,
        idempotentHint: true,
        openWorldHint: true,
      },
    },
    async ({ question }) => {
      try {
        const token = process.env.DEVECO_ACCESS_TOKEN?.trim() || (await loginService.getValidAuth())?.access;
        if (!token) {
          return toolError(
            "arkts_knowledge_search is not configured: no DEVECO_ACCESS_TOKEN env config and no DevEco auth token.",
            "Run deveco_auth_login first, or export DEVECO_ACCESS_TOKEN in the MCP client environment.",
          );
        }

        const response = await fetch(BASE_URL, {
          method: "POST",
          headers: {
            Authorization: token,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ question }),
        });
        const data = (await response.json()) as KnowledgeResponse;

        if ("code" in data && data.code === 200) {
          const prompt = data.body?.answer?.prompt;
          if (!prompt) {
            return { content: [{ type: "text" as const, text: "No answer found for question" }], structuredContent: { question, result: null } };
          }
          const mark = "【检索信息】：";
          const index = prompt.indexOf(mark);
          const result = (index >= 0 ? prompt.substring(index + mark.length) : prompt).slice(0, MAX_RESULT_LENGTH);
          return { content: [{ type: "text" as const, text: result }], structuredContent: { question, result } };
        }

        if ("error_code" in data) {
          if (data.error_code === 4016) throw new Error("Authorization failed. Refresh DEVECO_ACCESS_TOKEN and retry.");
          throw new Error(`Service error: ${data.error_msg || "Unknown error"}`);
        }
        throw new Error("Unknown response format from knowledge service");
      } catch (error) {
        return toolError(error, "Check network access and DEVECO_ACCESS_TOKEN.");
      }
    },
  );
}
