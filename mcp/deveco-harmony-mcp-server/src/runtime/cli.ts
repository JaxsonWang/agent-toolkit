import { createRequire } from "node:module";
import { runCommand } from "./command.js";
import { resolveProjectRoot } from "./project.js";

const require = createRequire(import.meta.url);

export async function runDevEcoCli(args: string[]): Promise<string> {
  const entry = require.resolve("@deveco-test/deveco-cli-common/dist/cli.js");
  const result = await runCommand([process.execPath, entry, ...args], {
    cwd: await resolveProjectRoot(),
    timeoutMs: 120_000,
  });
  if (result.exitCode !== 0) {
    throw new Error(`devecocli ${args.slice(0, 2).join(" ")} failed (code=${result.exitCode}, signal=${result.signal}): ${result.stderr || result.stdout}`);
  }
  return result.stdout.trim();
}
