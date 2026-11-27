# HarmonyOS upstream synchronization

## Baseline

- Host: https://gitcode.com/openharmony-sig/deveco-code
- Branch/revision: `develop` / `b98435ec02cec9fcfde995132895c966fb8731f0` (2026-11-26)
- Current ownership: `docs/harness-npm-integration.md`, `src/plugin/builtin-harness.ts`
- Harness source: https://gitcode.com/build_hos/deveco_harness
- Harness: `@deveco-test/deveco-harness@0.2.0-test.16`
- CLI: `@deveco-test/deveco-cli-common@1.3.13-23.4` (the desktop implementation used by the upstream CLI wrapper)
- UI engine: `ui-verification-mcp@0.0.22`

## Adopted changes

- Replace the old cloud `bigSearch` endpoint with local CLI docs. Keep the MCP tool name and question-only entry point; add full-document read and catalog actions. Return complete document text and source instead of cutting it to 5 KB. Search snippets are navigation aids, not API evidence.
- Use the standalone UI engine for verification, task logs, and screenshots. Preserve the existing MCP names/parameters, task ids, project-local output boundary, model environment overrides, and encrypted DevEco login. Preserve engine errors and `failType` instead of treating execution errors as successful calls.
- Update the built-in UI model to `Qwen3_5_397B_A17B_w8a8_single`.
- Add the current ArkUI quick API/rule reference set under the existing grammar skill name, with upstream licensing and provenance.
- Correct standalone project creation instructions: CLI availability is required, templates belong to the CLI, and the script cannot change a parent shell/MCP working directory.

## Deliberate compatibility boundary

The existing native bridge remains responsible for `build_project` and `start_app`. Its inspector/build parameters are not replaced by CLI flags with different semantics. Existing ArkTS check and HDC/crash-log scripts remain available. No DevEco Code host-specific agents, plans, telemetry, HomeGraph, SDD, or automatic device/UI workflows are added.

Node.js 22 or later is now required by the upstream CLI. Documentation is local and no longer uses `DEVECO_ACCESS_TOKEN`; DevEco authentication remains necessary only for the built-in UI model. Client processes must be restarted after rebuilding the server to load updated tool schemas and runtime code.
