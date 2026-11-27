import assert from "node:assert/strict";
import { test } from "node:test";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { CallToolResultSchema } from "@modelcontextprotocol/sdk/types.js";
import { DEFAULT_UI_VERIFY_MODEL } from "../dist/auth/types.js";

test("MCP keeps its entry points and searches/reads local docs without authentication", { timeout: 120_000 }, async () => {
  const env = Object.fromEntries(Object.entries(process.env).filter((entry) => entry[1] !== undefined));
  delete env.DEVECO_ACCESS_TOKEN;
  env.UI_VERIFY_BASE_URL = "http://127.0.0.1:1";
  env.UI_VERIFY_API_KEY = "test-only-no-model-call";
  env.UI_VERIFY_MODEL_NAME = "test-only";
  const transport = new StdioClientTransport({ command: process.execPath, args: ["dist/index.js"], env });
  const client = new Client({ name: "toolkit-test", version: "1.0.0" });
  try {
    await client.connect(transport);
    const { tools } = await client.listTools();
    assert.deepEqual(tools.map((tool) => tool.name).sort(), [
      "arkts_check", "arkts_knowledge_search", "build_project", "deveco_auth_login",
      "deveco_auth_logout", "deveco_auth_status", "get_ui_verification_log",
      "hdc_log", "save_ui_screenshot", "start_app", "switch_cwd", "verify_ui",
    ]);
    const call = (name, args) => client.callTool({ name, arguments: args }, CallToolResultSchema, { timeout: 120_000 });
    const invalid = await call("arkts_knowledge_search", { action: "read" });
    assert.equal(invalid.isError, true);
    assert.match(invalid.content[0].text, /document_id is required/);
    const missingQuestion = await call("arkts_knowledge_search", {});
    assert.equal(missingQuestion.isError, true);
    assert.match(missingQuestion.content[0].text, /question is required/);

    const search = await call("arkts_knowledge_search", { question: "wrapBuilder", limit: 1 });
    assert.notEqual(search.isError, true);
    assert.equal(search.structuredContent.question, "wrapBuilder");
    assert.match(search.structuredContent.result, /Title:/);
    const id = search.structuredContent.result.split(/\r?\n/).find((line) => line && !/^\s/.test(line));
    assert.ok(id, "search must return a document id");
    const read = await call("arkts_knowledge_search", { action: "read", document_id: id });
    assert.notEqual(read.isError, true);
    assert.equal(read.structuredContent.source, id);
    assert.match(read.structuredContent.result, /wrapBuilder/);
    assert.ok(read.structuredContent.result.length > 5120, "full document must not be cut at the old 5 KB limit");
    const catalog = await call("arkts_knowledge_search", { action: "catalog" });
    assert.notEqual(catalog.isError, true);
    assert.ok(catalog.structuredContent.result.length > 0);

    const outside = await call("save_ui_screenshot", { id: "test", dirname: "../outside-project" });
    assert.equal(outside.isError, true);
    assert.match(outside.content[0].text, /must stay inside project root/);
    assert.equal(DEFAULT_UI_VERIFY_MODEL, "Qwen3_5_397B_A17B_w8a8_single");
  } finally {
    await client.close();
    await transport.close();
  }
});

test("UI engine logs use the upstream child process and preserve task errors without a model call", { timeout: 30_000 }, async () => {
  process.env.UI_VERIFY_BASE_URL = "http://127.0.0.1:1";
  process.env.UI_VERIFY_API_KEY = "test-only-no-model-call";
  process.env.UI_VERIFY_MODEL_NAME = "test-only";
  const { callUIVerification, stopUIVerification } = await import("../dist/runtime/uiVerification.js");
  try {
    await assert.rejects(callUIVerification(process.cwd(), "get_ui_verification_log", { id: 123 }), /Invalid arguments: must be string/);
    const result = await callUIVerification(process.cwd(), "get_ui_verification_log", { id: "toolkit-nonexistent-task", searchKeywords: "" });
    assert.equal(result.isError, false);
    assert.match(result.content[0].text, /No log found/);
  } finally {
    await stopUIVerification();
  }
});
