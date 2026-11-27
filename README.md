# Agent Toolkit

## 目录

### Skills

| 名称                      | 说明                                                                      | 文档                                                                                             |
| ------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `adb-control-android`     | Companion APK 优先、纯 ADB 保底、Root 可选增强的 Android 观察与控制 Skill | [README](skills/adb-control-android/README.md) · [SKILL.md](skills/adb-control-android/SKILL.md) |
| `arkts-grammar-standards` | ArkTS/ArkUI 语法约束、SDK 签名速查、UI 结构规则与生成后校验流程           | [SKILL.md](skills/arkts-grammar-standards/SKILL.md)                                              |
| `arkts-error-fixes`       | ArkTS 编译和类型错误诊断库、修复规则与 `.ets` 正反例集合                  | [SKILL.md](skills/arkts-error-fixes/SKILL.md)                                                    |
| `arkts-runtime-fix`       | HarmonyOS JSCrash、faultlogger 和 hilog 证据驱动诊断流程                  | [SKILL.md](skills/arkts-runtime-fix/SKILL.md)                                                    |
| `bugx-triage`             | [BugX](http://bugx.co/) 自用                                               | [README](skills/bugx-triage/README.md) · [SKILL.md](skills/bugx-triage/SKILL.md)                 |
| `deveco-create-project`   | 调用 DevEco CLI 创建 ArkTS 工程、检测 SDK 并验证工程完整性                    | [SKILL.md](skills/deveco-create-project/SKILL.md)                                                |
| `figma-mcp-bridge`        | 配合 [gethopp/figma-mcp-bridge](https://github.com/gethopp/figma-mcp-bridge) | [SKILL.md](skills/figma-mcp-bridge/SKILL.md)                                                     |
| `swagger-api`             | Swagger 2.0/OpenAPI 3.x 实时接口查询、模型展开与代码联调辅助               | [README](skills/swagger-api/README.md) · [SKILL.md](skills/swagger-api/SKILL.md)       |
| `tempad-figma-design-to-code` | 配合 [JaxsonWang/tempad-dev](https://github.com/JaxsonWang/tempad-dev/tree/codex/mcp-multi-selection)，避免与官方 Figma Skills 重名 | [SKILL.md](skills/tempad-figma-design-to-code/SKILL.md) |

### MCP

| 名称                        | 说明                                                                                                            | 文档                                              |
| --------------------------- | --------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| `deveco-harmony-mcp-server` | 面向 HarmonyOS / DevEco Studio 的本地 STDIO MCP Server，提供构建、运行、日志、ArkTS 检查、UI 验证和知识搜索工具 | [README](mcp/deveco-harmony-mcp-server/README.md) |

MCP Server 位于 [`mcp/`](mcp/) 目录。每个 MCP 独立维护安装、构建、客户端配置和环境变量说明；`npx skills add` 只负责安装 Agent Skills，不负责构建或注册 MCP Server。

## DevEco/HarmonyOS 推荐组合

鸿蒙部分已对照上游 `develop@b98435ec`（2026-11-26）与其 Harness `0.2.0-test.16` 更新：本地文档搜索/全文读取、独立 UI 验证引擎、Qwen3.5 默认模型及 ArkUI 快速参考。MCP 现在需要 Node.js >= 22；保留原有工具名与构建/运行参数。同步范围见 [UPSTREAM.md](mcp/deveco-harmony-mcp-server/UPSTREAM.md)。

HarmonyOS 开发建议同时配置以下两层：

- **知识与工作流层**：`arkts-grammar-standards`、`arkts-error-fixes`、`arkts-runtime-fix`、`deveco-create-project`。
- **执行层**：[`deveco-harmony-mcp-server`](mcp/deveco-harmony-mcp-server/README.md)，提供 `switch_cwd`、`arkts_check`、`build_project`、`start_app`、`hdc_log`、`verify_ui` 和 `arkts_knowledge_search` 等工具。

推荐顺序：

1. 安装上面的 DevEco/HarmonyOS Skills。
2. 安装并构建 `deveco-harmony-mcp-server`；使用内置 UI 验证模型时再登录。
3. 在目标 HarmonyOS 项目中注册 MCP，并把项目根目录设为 `cwd`。
4. 重启 Codex / Claude，使 Skills 和 MCP 进程同时生效。
5. 按“规则生成 → `arkts_check` → `build_project` → `start_app` → 按需 `verify_ui`”执行。

Skills 没有 MCP 时仍可做静态规则、参考库和私有脚本处理，但不应把未执行的构建、设备或 UI 验证报告为成功。MCP 没有 Skills 时仍可直接调用工具，但不会自动获得生成约束、错误知识库、崩溃诊断和自包含建项流程。

一次安装全部 4 个 DevEco/HarmonyOS Skills：

```bash
for skill in \
  arkts-grammar-standards \
  arkts-error-fixes \
  arkts-runtime-fix \
  deveco-create-project
do
  npx skills add JaxsonWang/agent-toolkit \
    --skill "$skill" \
    --agent codex \
    --global \
    --copy \
    -y
done
```

## 安装 Skills

先查看仓库中可安装的 Skills：

```bash
npx skills add JaxsonWang/agent-toolkit --list
```

交互式安装：

```bash
npx skills add JaxsonWang/agent-toolkit
```

安装指定 Skill：

```bash
npx skills add JaxsonWang/agent-toolkit --skill adb-control-android
```

### Codex

安装到当前项目的 `.agents/skills/`：

```bash
npx skills add JaxsonWang/agent-toolkit \
  --skill adb-control-android \
  --agent codex \
  --copy \
  -y
```

安装到 Codex 用户目录 `~/.codex/skills/`：

```bash
npx skills add JaxsonWang/agent-toolkit \
  --skill adb-control-android \
  --agent codex \
  --global \
  --copy \
  -y
```

也可以直接使用 Skill 目录 URL：

```bash
npx skills add \
  https://github.com/JaxsonWang/agent-toolkit/tree/main/skills/adb-control-android \
  --agent codex \
  --copy \
  -y
```

安装其他 Agent 时，把 `--agent codex` 换成对应 Agent 名称，或者省略 `--agent` 让 CLI 自动检测。

## 更新

```bash
npx skills update <skill-name>
```

## 仓库约定

- Skill 放在 `skills/<name>/`，每个目录必须包含 `SKILL.md`，详细知识按需拆分到 `references/`，可执行逻辑放在 `scripts/`，输出模板放在 `assets/`。
- 仅当 Skill 还包含需要独立交付的人类安装说明或运行时资产说明时添加目录级 `README.md`；Agent 的核心使用说明写在 `SKILL.md`。
- MCP 工具放在 `mcp/<name>/`，并维护自己的构建、认证和客户端配置说明。
- 不提交缓存、IDE 配置、测试缓存、Gradle 构建目录或普通编译中间产物。
- Skill 必需的已签名运行时资产可以保留，并在对应 README 中明确用途和版本。
- 不提交 `.env`、本地认证文件、API Key、Token、私钥、证书或 keystore；README 只记录环境变量名和占位符。
