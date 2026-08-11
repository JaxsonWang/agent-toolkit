# Skills

可复用的 Codex Agent Skills。

## adb-control-android

通过 ADB 连接并控制指定 Android 设备。优先使用 Companion APK 提供 Accessibility 语义操作、Unicode 文本、剪贴板、截图、事件等待和可验证的节点动作；Companion 不可用时保留纯 ADB 后端。

Skill 入口：[adb-control-android/SKILL.md](adb-control-android/SKILL.md)

### 项目级安装

```bash
mkdir -p TARGET/.agents/skills
cp -R adb-control-android TARGET/.agents/skills/
```

### 用户级安装

```bash
mkdir -p "$HOME/.agents/skills"
cp -R adb-control-android "$HOME/.agents/skills/"
```

`adb-control-android/assets/adb-control-companion.apk` 是 Companion 安装流程所需的运行时资产；仓库不包含 Gradle 构建目录、Python 缓存、测试缓存或打包产物。
