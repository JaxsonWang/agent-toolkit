---
name: deveco-create-project
description: Create, initialize, or scaffold a HarmonyOS ArkTS project from scratch, including empty-directory and "0-1" requests. Load even when the target directory already exists so conflicts are handled explicitly. Requires an ASCII UpperCamelCase app name, uses bundled project assets, detects the installed DevEco SDK without guessing, and validates the generated project before feature work.
---

# Create a DevEco ArkTS project

Use the private `scripts/copy-template.mjs` script instead of recreating project files manually. The script copies the self-contained template under `assets/application/`, applies the selected app, bundle, and SDK values, and verifies required files.

## Recommended companion MCP

Use this skill together with [`deveco-harmony-mcp-server`](https://github.com/JaxsonWang/agent-toolkit/tree/main/mcp/deveco-harmony-mcp-server) when it is configured:

- `switch_cwd` explicitly points the running MCP server at the generated project root.
- `arkts_check` validates changed `.ets` files and `build_project` validates the complete project.
- `start_app` verifies install and launch after a successful build.
- `hdc_log`, `verify_ui`, `get_ui_verification_log`, and `save_ui_screenshot` support device and UI acceptance when requested.
- `arkts_knowledge_search` verifies unfamiliar or version-sensitive HarmonyOS APIs.

This skill supplies safe scaffolding, SDK selection rules, and project invariants; the MCP supplies executable checks, builds, runs, logs, UI verification, and knowledge search. Installing the skill does not install or configure the MCP. If the MCP is unavailable, create and statically inspect the project, then state that MCP build, run, device, and UI validation were not executed.

## Required parameters

Confirm required values before execution:

| Parameter | Required | Default | Example |
| --- | --- | --- | --- |
| `projectPath` | Yes | — | `/absolute/path/to/projects` |
| `appName` | Yes | — | `HelloWorld` |
| `bundleName` | No | `com.example.{appName lowercase}` | `com.example.helloworld` |
| `apiLevel` | No | Read from `DEVECO_HOME/sdk/default/sdk-pkg.json` | `21` |

### App name

`appName` must match `^[A-Za-z][A-Za-z0-9_]{0,127}$`.

For a Chinese or other non-ASCII name:

1. Propose two or three meaningful UpperCamelCase ASCII candidates. Use pinyin only when the meaning is unclear.
2. Ask the user directly to choose one before running the script; do not silently choose a translation.
3. Never pass the original non-ASCII value. The script reports `APP_NAME_INVALID` with exit code `4` if this rule is violated.

### Existing target

If `{projectPath}/{appName}` already exists and is not empty, the script reports `PROJECT_EXISTS` with exit code `2` before copying any template file. Ask whether the user wants to choose a different path/name, explicitly clear or replace the existing directory, or cancel. Do not delete or overwrite existing content without that explicit decision.

### SDK source of truth

When the user supplies `apiLevel`, pass it through unchanged. It must be within `17..defaultApiVersion`, where `defaultApiVersion` comes from `DEVECO_HOME/sdk/default/sdk-pkg.json` at `data.apiVersion`.

When the user omits it, omit `--api-level`; never invent or hardcode a fallback. The script's stdout fields `apiLevel`, `sdkVersion`, `modelVersion`, `source`, and `detectedFrom` are authoritative.

`DEVECO_HOME` must point to a valid DevEco Studio installation. Do not modify anything under `DEVECO_HOME/sdk/`.

## Structured failure contract

For a non-zero exit, report the emitted `code`, `message`, and `hint` and stop that creation attempt. Do not mask the error with a guessed API, alternate SDK scan, manual template repair, or a second creation path.

| Error code | Meaning |
| --- | --- |
| `APP_NAME_INVALID` | `appName` is not valid ASCII ArkTS project syntax |
| `PROJECT_EXISTS` | Target directory exists and is not empty |
| `TEMPLATE_DIR_MISSING` | Bundled `assets/application/` is missing |
| `DEVECO_HOME_MISSING` | `DEVECO_HOME` is not set |
| `DEVECO_HOME_INVALID` | DevEco root or its built-in Node is missing |
| `SDK_PKG_MISSING` | Default SDK metadata is missing |
| `SDK_PKG_INVALID` | SDK metadata is invalid or lacks `data` |
| `SDK_API_INVALID` | `data.apiVersion` is missing, non-integer, or below 17 |
| `SDK_PLATFORM_VERSION_MISSING` | `data.platformVersion` is missing |
| `API_LEVEL_OUT_OF_RANGE` | Requested API is outside the installed supported range |
| `API_CONFIG_MISSING` | The selected non-default API has no template version mapping |
| `TEMPLATE_COPY_INCOMPLETE` | Required generated files are missing |

## Workflow

### 1. Capture requirements

For a complex app request, make one concise checklist covering pages, launch page, navigation, key behavior, and acceptance points. Reuse an already approved plan rather than asking for approval again. Load `arkts-grammar-standards` before implementing `.ets` UI or business code.

### 2. Generate the project

Run with Node.js:

```bash
node "{SKILL_DIR}/scripts/copy-template.mjs" \
  --project-path "{projectPath}" \
  --app-name "{appName}" \
  --bundle-name "{bundleName}" \
  --api-level "{apiLevel}"
```

Omit `--api-level` when it was not explicitly supplied. `bundleName` may also be omitted to use the documented default.

Do not manually copy template files or import scripts from the source repository. If `node` is missing or the script fails, surface the failure and stop that attempt.

### 3. Verify generated invariants

Confirm at least these files exist:

- `build-profile.json5`
- `AppScope/app.json5`
- `entry/src/main/ets/entryability/EntryAbility.ets`
- `entry/src/main/ets/pages/Index.ets`
- `entry/src/main/resources/base/profile/main_pages.json`

Read `EntryAbility.ets` and `main_pages.json`. The path passed to `windowStage.loadContent()` must be present in the page profile; keep them synchronized whenever the first page changes.

### 4. Set MCP project context explicitly

If the companion MCP is available, call `switch_cwd` with the absolute generated project root. A shell `cd` only changes that shell process; it does not change the cwd of an already running MCP server.

### 5. Implement requested features

Load `arkts-grammar-standards`, read the actual launch page and entry ability, and make the requested feature reachable from the first screen. Do not finish with an unreachable page or component.

### 6. Validate in order

When the companion MCP is available:

1. Run `arkts_check` for every changed `.ets` file.
2. Run `build_project` and resolve the real diagnostics.
3. After a successful build, run `start_app`.
4. Run `verify_ui` only when device-side UI acceptance is requested; retain its ID for logs or screenshots.

## Report

Report the absolute project path, app name, bundle name, API level, SDK selection `source`, template integrity result, MCP cwd result, and the checks/build/run/UI validation actually executed.
