# Agent Skills & MCP

JaxsonWang 维护的可复用 Agent Skills 与 MCP 工具集合。

## 目录

### Skills

| 名称 | 说明 | 文档 |
| --- | --- | --- |
| `adb-control-android` | Companion APK 优先、纯 ADB 保底、Root 可选增强的 Android 观察与控制 Skill | [README](adb-control-android/README.md) · [SKILL.md](adb-control-android/SKILL.md) |

### MCP

后续 MCP 工具会在这里登记。每个 MCP 目录会提供独立的安装、配置和环境变量说明；`npx skills add` 只负责安装 Agent Skills，不负责注册 MCP Server。

## 安装 Skills

先查看仓库中可安装的 Skills：

```bash
npx skills add JaxsonWang/skills --list
```

交互式安装：

```bash
npx skills add JaxsonWang/skills
```

安装指定 Skill：

```bash
npx skills add JaxsonWang/skills --skill adb-control-android
```

### Codex

安装到当前项目的 `.agents/skills/`：

```bash
npx skills add JaxsonWang/skills \
  --skill adb-control-android \
  --agent codex \
  --copy \
  -y
```

安装到 Codex 用户目录 `~/.codex/skills/`：

```bash
npx skills add JaxsonWang/skills \
  --skill adb-control-android \
  --agent codex \
  --global \
  --copy \
  -y
```

也可以直接使用 Skill 目录 URL：

```bash
npx skills add \
  https://github.com/JaxsonWang/skills/tree/main/adb-control-android \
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

- 每个 Skill 使用独立目录并包含 `SKILL.md`。
- 面向使用者的说明放在对应目录的 `README.md`。
- MCP 工具使用独立目录并维护自己的配置说明。
- 不提交缓存、IDE 配置、测试缓存、Gradle 构建目录或普通编译中间产物。
- Skill 必需的已签名运行时资产可以保留，并在对应 README 中明确用途和哈希。
