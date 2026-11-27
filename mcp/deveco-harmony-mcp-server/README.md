# DevEco Harmony MCP Server

source: https://gitcode.com/build_hos/deveco_harness

上游迁移说明：[DevEco Code Harness 集成](https://gitcode.com/openharmony-sig/deveco-code/blob/develop/docs/harness-npm-integration.md)。公开发布包：[`@deveco-test/deveco-harness`](https://www.npmjs.com/package/@deveco-test/deveco-harness)。

当前同步基线：上游 `b98435ec`（2026-11-26）、Harness `0.2.0-test.16`。上游已将鸿蒙工具迁到 Harness；本 MCP 同步本地文档检索与独立 UI 验证引擎，构建/运行保留 native bridge，以保留现有 `clean`、`module@target`、`enable_inspector_source_jump` 等调用契约。详见 [UPSTREAM.md](UPSTREAM.md)。

面向 HarmonyOS / DevEco Studio 本地开发的 STDIO MCP Server。它把 DevEco Code 里常用的构建、运行、日志、ArkTS 检查、UI 验证和知识搜索能力提炼成可复用 MCP 工具，供 Codex / Claude Code 等 MCP 客户端使用。

默认包管理器：`pnpm`。

这个目录是 MCP Server 源码，不是 Agent Skill，因此不使用 `npx skills add`。克隆仓库后需要安装依赖、构建 `dist/`，再将 STDIO 启动命令注册到 MCP Client。

## 推荐配套 Skills

建议将本 MCP 与仓库中的 DevEco/HarmonyOS Skills 一起使用：

| Skill | 职责 |
| --- | --- |
| [`arkts-grammar-standards`](../../skills/arkts-grammar-standards/SKILL.md) | ArkTS/ArkUI 生成约束、SDK 签名速查、跨文件类型与 UI 结构规则 |
| [`arkts-error-fixes`](../../skills/arkts-error-fixes/SKILL.md) | 编译诊断分类、常见类型错误修复库和 `.ets` 正反例集合 |
| [`arkts-runtime-fix`](../../skills/arkts-runtime-fix/SKILL.md) | JSCrash/faultlogger/hilog 证据采集、解析和最小根因修复流程 |
| [`deveco-create-project`](../../skills/deveco-create-project/SKILL.md) | 调用 DevEco CLI 创建工程、SDK 自动检测和工程完整性校验 |

MCP 是**执行层**，负责真实的项目 cwd、ArkTS 检查、构建、运行、设备日志、UI 验证和知识搜索；Skills 是**知识与工作流层**，负责触发条件、生成约束、错误库、崩溃诊断流程、references、assets 和私有脚本。只配置 MCP 仍可直接调用全部工具，但配合 Skills 才能覆盖“生成前约束 → 真实诊断 → 修复 → 构建 → 运行/UI 验收”的完整链路。

一次安装全部 4 个 DevEco/HarmonyOS Skills 到 Codex 用户目录：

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

Skill 安装不会安装、构建或注册本 MCP；MCP 配置也不会自动安装 Skills。完成两部分后需要重启 Codex / Claude，让新的 Skill 和 MCP 进程同时生效。

## 工具列表

- `deveco_auth_login` / `deveco_auth_status` / `deveco_auth_logout`：登录华为 DevEco 账号，并将本地 token 加密保存，用于内置 UI 验证模型。
- `switch_cwd`：切换后续工具使用的 HarmonyOS 项目根目录。
- `build_project`：通过 DevEco native bridge 构建当前 HarmonyOS 项目。
- `start_app`：将当前 HarmonyOS 应用安装/启动到模拟器或真机。
- `hdc_log`：列出设备、清理 hilog、采集过滤后的 hilog。
- `arkts_check`：对 `.ets` 文件执行快速 ArkTS 静态检查。
- `verify_ui`：通过上游 `ui-verification-mcp@0.0.22` 执行自然语言 UI 验证；优先使用 `UI_VERIFY_*` 环境变量，未配置时使用登录后的内置 Qwen3.5 模型。保留引擎的 `failType`，区分应用验证失败、能力不支持、无效计划、执行中断与证据不足。
- `get_ui_verification_log`：使用 `verify_ui` 返回的 `id` 获取对应设备运行日志。
- `save_ui_screenshot`：使用 `verify_ui` 返回的 `id` 保存校验过程截图；输出目录会限制在当前项目根目录内。
- `arkts_knowledge_search`：通过随包固定版本 DevEco CLI 查询本地文档，无需登录。兼容原有 `{ "question": "@Builder" }`；新增 `action: search/read/catalog`、`document_id` 和 `limit`。先搜索，再单独读取命中的完整文档，回答引用 Title/source；不再调用旧云端 `bigSearch` 接口。

## 环境要求

必需：

- Node.js `>= 22`；执行 `command -v node` 获取 MCP Client 应使用的绝对路径。
- DevEco Studio，并设置 `DEVECO_HOME`。macOS 可填：
  - `/Applications/DevEco-Studio.app`
  - `/Applications/DevEco-Studio.app/Contents`
- HarmonyOS 项目根目录，优先通过 MCP client 的 `cwd` 指定。`DEVECO_PROJECT_ROOT` 只是可选覆盖项，不是必填项。

可选：

- `UI_VERIFY_BASE_URL` / `UI_VERIFY_API_KEY` / `UI_VERIFY_MODEL_NAME`：覆盖 `verify_ui` 使用的多模态模型。若不配置，先运行 `pnpm auth:login` 使用 DevEco 内置模型。

文档知识库由 CLI 依赖提供；首次查询会准备本地索引。`DEVECO_ACCESS_TOKEN` 已不参与文档检索；仅使用检索、构建和静态检查时，无需登录。

## 安装与构建

```bash
git clone https://github.com/JaxsonWang/agent-toolkit.git
cd agent-toolkit/mcp/deveco-harmony-mcp-server
pnpm install --frozen-lockfile
pnpm typecheck
pnpm build
```

仓库不提交 `node_modules/` 和 `dist/`。首次克隆或源码更新后需要重新执行构建：

```bash
pnpm install --frozen-lockfile
pnpm typecheck
pnpm build
```

## 在 MCP 项目内登录 DevEco

不建议在 Codex / Claude 的 MCP 运行过程中触发浏览器登录。推荐先在本项目内登录：

```bash
cd /absolute/path/to/agent-toolkit/mcp/deveco-harmony-mcp-server
pnpm build
pnpm auth:login
pnpm auth:status
```

`pnpm auth:login` 会先检查本地登录态：

- token 有效：立即返回，不打开浏览器；
- token 过期但可刷新：刷新后返回；
- 没有 token 或刷新失败：打开浏览器完成 DevEco 登录。

如需强制重新走网页登录：

```bash
node dist/cli.js login --force
```

本 MCP server 和独立 auth CLI 共用同一套加密 token 存储：

```text
~/.config/deveco-harmony-mcp-server/
```

其他认证命令：

```bash
pnpm auth:paths
pnpm auth:logout
```

登录成功后，重启 Codex / Claude，再进入 HarmonyOS 项目使用 MCP 工具即可。`verify_ui` 会自动读取本地加密登录态，不需要再手写 `UI_VERIFY_*`；文档检索无需登录。

认证文件不会写入仓库目录。上述 token 和认证字段使用本机随机生成的 AES-256-GCM 密钥加密，目录权限为 `0700`，文件权限为 `0600`。不要把该目录、`.env`、API Key、Token、私钥或证书复制到 Git 仓库。

## Codex 项目配置示例

在 HarmonyOS 项目的 `.codex/config.toml` 中配置：

```toml
[mcp_servers.deveco_harmony]
command = "/absolute/path/to/node"
args = ["/absolute/path/to/agent-toolkit/mcp/deveco-harmony-mcp-server/dist/index.js"]
cwd = "/absolute/path/to/HarmonyProject"
startup_timeout_sec = 20
tool_timeout_sec = 900
enabled = true
default_tools_approval_mode = "prompt"

[mcp_servers.deveco_harmony.env]
DEVECO_HOME = "/Applications/DevEco-Studio.app"
```

`UI_VERIFY_BASE_URL` / `UI_VERIFY_API_KEY` / `UI_VERIFY_MODEL_NAME` 是 UI 模型可选覆盖项；默认使用 `pnpm auth:login` 的本地 DevEco 登录态，不需要写入 `config.toml`。

也可以使用 Codex CLI 注册用户级 STDIO MCP：

```bash
codex mcp add deveco_harmony \
  --env DEVECO_HOME=/Applications/DevEco-Studio.app \
  -- \
  /absolute/path/to/node \
  /absolute/path/to/agent-toolkit/mcp/deveco-harmony-mcp-server/dist/index.js
```

查看注册结果：

```bash
codex mcp get deveco_harmony --json
codex mcp list
```

Codex 的 ChatGPT desktop app、CLI 和 IDE extension 共用 MCP 配置。项目级 `.codex/config.toml` 只会在项目被信任后加载。参考 [OpenAI 官方 MCP 文档](https://learn.chatgpt.com/docs/extend/mcp)。

## Claude Code 项目配置示例

在 HarmonyOS 项目的 `.mcp.json` 中配置：

```json
{
  "mcpServers": {
    "deveco-harmony": {
      "type": "stdio",
      "command": "/absolute/path/to/node",
      "args": [
        "/absolute/path/to/agent-toolkit/mcp/deveco-harmony-mcp-server/dist/index.js"
      ],
      "env": {
        "DEVECO_HOME": "/Applications/DevEco-Studio.app"
      }
    }
  }
}
```

## 常用验证

列出 MCP 工具：

```bash
pnpm build
pnpm inspect
```

非交互认证状态检查：

```bash
pnpm auth:status
```

源码发布前验证：

```bash
pnpm install --frozen-lockfile
pnpm typecheck
pnpm test
```

## 敏感信息边界

- `UI_VERIFY_API_KEY` 和 DevEco 登录 token 只能通过本地环境或加密登录态提供。
- `.env`、`.npmrc`、认证 JSON、加密 token、密钥、证书和 keystore 已加入忽略规则。
- `pnpm-lock.yaml` 只包含公开依赖解析信息，不应包含私有 registry 凭据或本机 `file:` 依赖。
- README 和客户端配置只使用环境变量名与绝对路径占位符，不提交个人目录、设备标识或真实凭据。

## 使用约束

- 修改 `.ets` 后，优先运行 `arkts_check`，再运行 `build_project`。
- `build_project` 成功后再运行 `start_app`。
- `verify_ui` 成本较高，只在明确需要 UI 验证时使用。
- `verify_ui` 返回的 `id` 可继续传给 `get_ui_verification_log` 或 `save_ui_screenshot`。
- 日志采集优先使用 `hdc_log`，不要让 Agent 自行拼复杂 `hdc shell` 命令。
- `log_path`、`dirname` 等文件路径参数会被限制在项目根目录内，避免越界写入。
