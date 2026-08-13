# ADB Control Android

一个 **Companion APK 优先、纯 ADB 保底、Root 可选增强** 的 Android 观察与控制 Agent Skill。

它通过电脑上的 ADB 精确绑定 Android 设备，由 Host Python Controller 选择执行后端：

```text
Agent / Terminal
       │
       ▼
Host Python Controller
       │
       ├── Companion Backend（优先）
       │      └── ADB forward → authenticated localabstract RPC
       │              └── Accessibility / Clipboard / Screenshot / optional Root
       │
       └── ADB Backend（保底）
              └── UIAutomator / Window View Dump / input / screencap
```

## 主要能力

- 精确选择 ADB `SERIAL`，多设备时不会随机操作。
- Companion 可用时执行 Accessibility 语义点击、长按、滚动和事件等待。
- 结构化 UI observation、节点新鲜度校验和动作后验证。
- 中文、emoji、Unicode 文本输入、替换、清空和剪贴板粘贴。
- Accessibility 或 ADB 截图及坐标空间校验。
- 启动 App、发送白名单按键、等待前台包名或文本。
- Companion 未安装或不可达时保留纯 ADB 后端。
- Root 默认关闭，只提供显式、类型化的可选增强操作。

## 环境要求

电脑端：

- Node.js 与 `npx`，用于安装 Skill。
- Python 3.10+。
- Android Platform Tools，确保 `adb` 位于 `PATH`；也可以通过 `--adb ADB_PATH` 指定。

Android 端：

- Android 8.0（API 26）或更新版本。
- 已启用 USB 调试或无线调试。
- Companion 语义控制需要用户启用 **ADB Control Companion** Accessibility service。
- Accessibility screenshot 需要 Android 11（API 30）或更新版本。
- Root 完全可选；普通 `root-status` 不启动 `su`，只有显式允许的类型化 Root 操作才可能请求 Root Manager 授权。

## 安装

### Codex 项目级安装

在目标项目根目录执行：

```bash
npx skills add JaxsonWang/agent-toolkit \
  --skill adb-control-android \
  --agent codex \
  --copy \
  -y
```

安装位置：

```text
TARGET/.agents/skills/adb-control-android
```

CLI 还会在项目中维护 `skills-lock.json`，用于记录来源和更新状态。

### Codex 用户级安装

```bash
npx skills add JaxsonWang/agent-toolkit \
  --skill adb-control-android \
  --agent codex \
  --global \
  --copy \
  -y
```

安装位置：

```text
~/.codex/skills/adb-control-android
```

### 其他 Agent

交互式选择目标 Agent：

```bash
npx skills add JaxsonWang/agent-toolkit --skill adb-control-android
```

也可以显式传递 Skills CLI 支持的 Agent 名称：

```bash
npx skills add JaxsonWang/agent-toolkit \
  --skill adb-control-android \
  --agent claude-code \
  --copy \
  -y
```

安装前查看仓库中可发现的 Skills：

```bash
npx skills add JaxsonWang/agent-toolkit --list
```

## 在 Agent 中使用

自然语言调用示例：

```text
使用 adb-control-android 检查 SERIAL 当前前台界面，并返回可交互节点。
```

显式调用：

```text
$adb-control-android
```

Agent 应先运行 `devices` 和 `status`，然后在每个设备命令中传递同一个完整 `SERIAL`。

## 命令行使用

项目级安装后：

```bash
SKILL_ROOT=".agents/skills/adb-control-android"
TOOL="$SKILL_ROOT/scripts/adb_control.py"
```

查看设备：

```bash
python3 "$TOOL" devices
```

查看完整状态：

```bash
python3 "$TOOL" --serial SERIAL status
```

观察当前界面：

```bash
python3 "$TOOL" --serial SERIAL observe --max-nodes 500
```

带截图观察：

```bash
python3 "$TOOL" --serial SERIAL observe \
  --max-nodes 500 \
  --screenshot
```

完整参数和动作命令参见 [references/command-reference.md](references/command-reference.md)。

## Companion APK

Skill 已包含 Companion 运行时资产：

```text
assets/adb-control-companion.apk
```

当前资产为 `0.3.2`（versionCode `7`）、protocol `2`、minSdk `26`、targetSdk `36` 的非 debuggable release APK。源码和构建说明位于 [`../../android/adb-control-companion`](../../android/adb-control-companion)。

`0.1.0` 资产使用 Android Debug 证书，不能直接覆盖安装当前 release signer。设备仍安装旧版时，`install-companion` 会以 `COMPANION_INSTALL_FAILED` 明确报告签名迁移；只有用户明确同意清除旧 Companion 数据和 Accessibility 配置后，才执行一次卸载并重新安装。

安装 Skill 本身不会自动修改手机。只有用户明确要求 Companion setup 后，才执行：

```bash
python3 "$TOOL" --serial SERIAL install-companion
python3 "$TOOL" --serial SERIAL open-companion-settings
python3 "$TOOL" --serial SERIAL companion-status
```

`install-companion` 会：

1. 使用 `adb install -r` 安装或升级 APK。
2. 通过仅接受 Android shell/root Binder UID 的 Provider 写入本机随机配对 token。
3. 打开 Companion 页面，等待用户确认 Accessibility 配置。

RPC 不监听局域网端口，只监听 Android `localabstract` socket；Host 调用时临时建立 ADB forward，并在调用结束后移除。

## 后端选择

全局参数必须写在子命令之前：

```bash
python3 "$TOOL" --serial SERIAL --backend auto status
```

| 参数 | 行为 |
| --- | --- |
| `--backend auto` | 默认。直接尝试 Companion 实际动作；仅在请求发送前确认端点不可达时使用 ADB。 |
| `--backend companion` | 必须使用 Companion；条件不满足时显式失败。 |
| `--backend adb` | 强制纯 ADB，不调用 Companion GUI 后端。 |

已经发送给 Companion 的动作不会因为响应不明确而自动再用 ADB 执行，避免点击、粘贴等非幂等动作重复发生。

## 节点动作

先观察并保存返回的 observation 路径：

```bash
python3 "$TOOL" --serial SERIAL observe --max-nodes 500
```

点击节点：

```bash
python3 "$TOOL" --serial SERIAL tap-element \
  --observation OBSERVATION_JSON \
  --index INDEX
```

也可以在同一 observation 上使用精确 Selector 代替 index：

```bash
python3 "$TOOL" --serial SERIAL tap-element \
  --observation OBSERVATION_JSON \
  --node-resource-id PACKAGE:id/submit \
  --node-text Submit
```

Selector 支持 `--node-resource-id`、`--node-text`、`--node-desc`、`--node-class-name` 和 `--node-package-name`。字段采用精确匹配，并且必须唯一命中；不会默认选择第一个重复节点。

长按节点：

```bash
python3 "$TOOL" --serial SERIAL long-press-element \
  --observation OBSERVATION_JSON \
  --index INDEX
```

节点不能跨后端或跨 Companion session 复用。页面内容变化、snapshot 超时、service 重启或设备身份变化后，需要重新执行 `observe`。

## 文本与剪贴板

```bash
python3 "$TOOL" --serial SERIAL input-text --text '中文🙂 and ASCII'
python3 "$TOOL" --serial SERIAL replace-text --text '完整新值'
python3 "$TOOL" --serial SERIAL clear-text
python3 "$TOOL" --serial SERIAL paste-text --text '要插入的 Unicode 文本'
python3 "$TOOL" --serial SERIAL set-clipboard --text 'clipboard value'
python3 "$TOOL" --serial SERIAL get-clipboard
```

没有 Companion 时，纯 ADB 文本操作仅接受 Skill 定义的安全 ASCII 子集；Unicode、emoji 和可靠 clipboard paste 会显式失败，不会报告伪成功。

## 等待、按键与启动 App

```bash
python3 "$TOOL" --serial SERIAL wait-text \
  --text 'Success' \
  --match contains \
  --timeout-ms 10000

python3 "$TOOL" --serial SERIAL wait-package \
  --package PACKAGE \
  --timeout-ms 10000

python3 "$TOOL" --serial SERIAL wait-node \
  --node-resource-id PACKAGE:id/submit \
  --until enabled \
  --timeout-ms 10000

python3 "$TOOL" --serial SERIAL press-key --key BACK
python3 "$TOOL" --serial SERIAL launch-app --package PACKAGE
python3 "$TOOL" --serial SERIAL launch-app --activity PACKAGE/ACTIVITY
python3 "$TOOL" --serial SERIAL launch-app --uri URI
```

## 可选 Root 增强

Root policy 默认是：

```text
--root-policy disabled
```

查看当前 Root policy，不启动 `su`：

```bash
python3 "$TOOL" --serial SERIAL root-status
```

设置 `--root-policy allowed` 后，下面的显式类型化 Root 操作都可能启动 `su` 并触发 Root Manager 授权：

```bash
python3 "$TOOL" \
  --serial SERIAL \
  --root-policy allowed \
  root-status \
  --probe

python3 "$TOOL" --serial SERIAL \
  --root-policy allowed root-diagnostics

python3 "$TOOL" --serial SERIAL \
  --root-policy allowed root-force-stop --package PACKAGE

python3 "$TOOL" --serial SERIAL \
  --root-policy allowed root-enable-companion-accessibility
```

Skill 仅暴露 `root-status`、`root-diagnostics`、`root-force-stop` 和 `root-enable-companion-accessibility` 等类型化操作，不提供任意 Root shell RPC。详细策略参见 [references/root-policy.md](references/root-policy.md)。

Companion 主界面同时提供显式 Root 检测、固定诊断和 Root 启用 Accessibility。打开 APK 或刷新普通状态不会自动启动 `su`。

## 更新

```bash
npx skills update adb-control-android
```

## 安全与边界

- 所有设备动作绑定到显式 `SERIAL`。
- 多设备场景不猜测目标。
- Companion 安装、Accessibility 配置和所有类型化 Root 操作必须由用户明确要求。
- 旧 observation、跨 session 节点和身份变化后的节点默认 fail-closed。
- `FLAG_SECURE`、SELinux 和 OEM Root Manager 限制不会因为 Accessibility 或 UID 0 自动消失。
- 使用前应检查 `SKILL.md` 和脚本；Agent Skills 运行时具有 Agent 可用的本地权限。
