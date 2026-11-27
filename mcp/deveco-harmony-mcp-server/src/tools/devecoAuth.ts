import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { z } from "zod";
import { loginService } from "../auth/loginService.js";
import { authStoragePaths } from "../auth/storage.js";
import { toolError } from "../runtime/errors.js";

export function registerDevEcoAuthTools(server: McpServer): void {
  server.registerTool(
    "deveco_auth_login",
    {
      title: "Login to DevEco Account",
      description:
        "Open the Huawei DevEco login page in the browser, wait for callback, and store an encrypted local token for built-in DevEco UI verification. Documentation search does not require login. Only China site accounts are supported.",
      inputSchema: {
        wait: z.boolean().default(true).describe("Wait for browser login callback before returning. Keep true for normal use."),
      },
      annotations: {
        readOnlyHint: false,
        destructiveHint: false,
        idempotentHint: false,
        openWorldHint: true,
      },
    },
    async () => {
      try {
        const result = await loginService.login();
        if (!result.success) {
          return toolError(result.error || "DevEco login failed", "Retry deveco_auth_login and complete the browser login flow within 10 minutes.");
        }
        return {
          content: [
            {
              type: "text" as const,
              text: [`DevEco login successful.`, `user: ${result.userInfo?.userName || result.userInfo?.userId || "unknown"}`].join("\n"),
            },
          ],
          structuredContent: {
            success: true,
            userId: result.userInfo?.userId,
            userName: result.userInfo?.userName,
            storage: authStoragePaths(),
          },
        };
      } catch (error) {
        return toolError(error, "Make sure your browser can open the DevEco login page and localhost callback ports are free.");
      }
    },
  );

  server.registerTool(
    "deveco_auth_status",
    {
      title: "DevEco Auth Status",
      description: "Check whether this MCP server has a local DevEco login token. Does not reveal tokens.",
      inputSchema: {},
      annotations: {
        readOnlyHint: true,
        destructiveHint: false,
        idempotentHint: true,
        openWorldHint: false,
      },
    },
    async () => {
      const status = loginService.status();
      const text = status.loggedIn
        ? [`DevEco auth: logged in`, `user: ${status.userName || status.userId || "unknown"}`, `expiresInSeconds: ${status.expiresInSeconds ?? "unknown"}`].join("\n")
        : "DevEco auth: not logged in";
      return { content: [{ type: "text" as const, text }], structuredContent: { ...status, storage: authStoragePaths() } };
    },
  );

  server.registerTool(
    "deveco_auth_logout",
    {
      title: "Logout DevEco Account",
      description: "Remove this MCP server's local encrypted DevEco auth token and JWT token.",
      inputSchema: {},
      annotations: {
        readOnlyHint: false,
        destructiveHint: true,
        idempotentHint: true,
        openWorldHint: false,
      },
    },
    async () => {
      loginService.logout();
      return { content: [{ type: "text" as const, text: "DevEco auth token removed for this MCP server." }], structuredContent: { success: true } };
    },
  );
}
