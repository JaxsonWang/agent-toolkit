#!/usr/bin/env node
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { registerArktsCheckTool } from "./tools/arktsCheck.js";
import { registerDevEcoAuthTools } from "./tools/devecoAuth.js";
import { registerHarmonyBridgeTools, stopHarmonyBridge } from "./tools/harmonyBridge.js";
import { registerHdcLogTool } from "./tools/hdcLog.js";
import { registerKnowledgeTool } from "./tools/knowledge.js";
import { registerSwitchCwdTool } from "./tools/switchCwd.js";

const INSTRUCTIONS = `HarmonyOS/DevEco local tools. Use switch_cwd before build_project/start_app when the target project root is not the MCP server cwd. Run arkts_check on edited .ets files before build_project. build_project must pass before start_app. verify_ui is opt-in, expensive, and should be limited to explicit UI verification requests. Use get_ui_verification_log/save_ui_screenshot with the id returned by verify_ui. Use hdc_log instead of arbitrary hdc shell commands for logs. Run deveco_auth_login to use the built-in DevEco model for verify_ui; UI_VERIFY_* remain optional overrides. arkts_knowledge_search uses local DevEco CLI docs without login: search first, then read an exact returned document_id in a separate call; cite Title/source and do not code from snippets.`;

const server = new McpServer(
  {
    name: "deveco-harmony-mcp-server",
    version: "0.2.0",
  },
  {
    instructions: INSTRUCTIONS,
  },
);

registerDevEcoAuthTools(server);
registerSwitchCwdTool(server);
registerHdcLogTool(server);
registerArktsCheckTool(server);
registerHarmonyBridgeTools(server);
registerKnowledgeTool(server);

async function main(): Promise<void> {
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

process.on("SIGINT", () => {
  void stopHarmonyBridge().finally(() => process.exit(0));
});
process.on("SIGTERM", () => {
  void stopHarmonyBridge().finally(() => process.exit(0));
});

main().catch((error: unknown) => {
  console.error(error instanceof Error ? error.stack || error.message : String(error));
  process.exit(1);
});
