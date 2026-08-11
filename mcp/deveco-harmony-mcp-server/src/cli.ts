#!/usr/bin/env node
import { loginService } from "./auth/loginService.js";
import { authStoragePaths } from "./auth/storage.js";

function usage(): string {
  return [
    "Usage: deveco-harmony-auth <command>",
    "",
    "Commands:",
    "  login    Use existing token if valid; otherwise open browser and log in",
    "           Options: --force  Force browser login even when a token exists",
    "  status   Show local DevEco auth status without revealing tokens",
    "  logout   Remove local encrypted DevEco auth tokens",
    "  paths    Show local auth storage paths",
  ].join("\n");
}

function printStatus(): void {
  const status = loginService.status();
  if (!status.loggedIn) {
    console.log("DevEco auth: not logged in");
    return;
  }
  console.log("DevEco auth: logged in");
  console.log(`user: ${status.userName || status.userId || "unknown"}`);
  console.log(`expiresInSeconds: ${status.expiresInSeconds ?? "unknown"}`);
}

async function main(): Promise<void> {
  const command = process.argv[2];

  if (!command || command === "help" || command === "--help" || command === "-h") {
    console.log(usage());
    return;
  }

  if (command === "paths") {
    const paths = authStoragePaths();
    console.log(`configDir: ${paths.configDir}`);
    console.log(`authFile: ${paths.authFile}`);
    console.log(`tokenFile: ${paths.tokenFile}`);
    return;
  }

  if (command === "status") {
    printStatus();
    return;
  }

  if (command === "logout") {
    loginService.logout();
    console.log("DevEco auth token removed for deveco-harmony-mcp-server.");
    return;
  }

  if (command === "login") {
    const force = process.argv.includes("--force");
    if (!force) {
      const auth = await loginService.getValidAuth();
      if (auth?.access) {
        console.log("DevEco auth already valid. Skipping browser login.");
        printStatus();
        return;
      }
    }

    console.log("Opening Huawei DevEco login page in your browser...");
    console.log("Waiting for localhost callback. Timeout: 10 minutes.");
    const result = await loginService.login();
    if (!result.success) {
      console.error(`DevEco login failed: ${result.error || "unknown error"}`);
      process.exitCode = 1;
      return;
    }
    console.log("DevEco login successful.");
    console.log(`user: ${result.userInfo?.userName || result.userInfo?.userId || "unknown"}`);
    return;
  }

  console.error(`Unknown command: ${command}`);
  console.error(usage());
  process.exitCode = 2;
}

main().catch((error: unknown) => {
  console.error(error instanceof Error ? error.stack || error.message : String(error));
  process.exit(1);
});
