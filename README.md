# Agent Toolkit

JaxsonWang 维护的可复用 Agent Skills 与 MCP 工具集合。

## 目录

### Skills

| 名称 | 说明 | 文档 |
| --- | --- | --- |
| `adb-control-android` | Companion APK 优先、纯 ADB 保底、Root 可选增强的 Android 观察与控制 Skill | [README](skills/adb-control-android/README.md) · [SKILL.md](skills/adb-control-android/SKILL.md) |

### MCP

| 名称 | 说明 | 文档 |
| --- | --- | --- |
| `deveco-harmony-mcp-server` | 面向 HarmonyOS / DevEco Studio 的本地 STDIO MCP Server，提供构建、运行、日志、ArkTS 检查、UI 验证和知识搜索工具 | [README](mcp/deveco-harmony-mcp-server/README.md) |

MCP Server 位于 [`mcp/`](mcp/) 目录。每个 MCP 独立维护安装、构建、客户端配置和环境变量说明；`npx skills add` 只负责安装 Agent Skills，不负责构建或注册 MCP Server。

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
npx skills update adb-control-android
```

## 仓库约定

- Skill 放在 `skills/<name>/`，每个目录必须包含 `SKILL.md`。
- 面向使用者的说明放在对应目录的 `README.md`。
- MCP 工具放在 `mcp/<name>/`，并维护自己的构建、认证和客户端配置说明。
- 不提交缓存、IDE 配置、测试缓存、Gradle 构建目录或普通编译中间产物。
- Skill 必需的已签名运行时资产可以保留，并在对应 README 中明确用途和哈希。
- 不提交 `.env`、本地认证文件、API Key、Token、私钥、证书或 keystore；README 只记录环境变量名和占位符。
