# ADB Control Companion

`skills/adb-control-android/assets/adb-control-companion.apk` 的可审计源码工程。当前 RPC protocol 为 `2`，仅监听 Android `localabstract` socket；Host token 只能通过 shell/root UID 调用的 pairing Provider 写入。行为契约不兼容时必须升级 protocol，旧 Host/APK 组合会在动作分发前显式失败。

主界面的 Root 增强只包含显式检测、固定诊断和启用 Companion Accessibility。打开应用不会自动启动 `su`，任意 Root shell 也不属于 APK 或 Host 协议。

## Build

Release 构建只读取项目根目录下的 `keystore.properties`：

```properties
storeFile=keystore/jaxson.p12
storePassword=STORE_PASSWORD
keyAlias=KEY_ALIAS
keyPassword=KEY_PASSWORD
```

```bash
export ANDROID_HOME=/absolute/path/to/Android/sdk
./gradlew testDebugUnitTest lintRelease assembleRelease
```

`keystore.properties` 和 `keystore/` 只保存在本地并由 Git 忽略；密码不会写入 Gradle 文件、APK 或 Skill ZIP。属性或 keystore 缺失时 release packaging 直接失败，不影响 Debug 单测。

## Publish to the Skill

先校验刚构建的 release，再替换 Skill 资产并重新打包：

```bash
APK=app/build/outputs/apk/release/app-release.apk
"$ANDROID_HOME/build-tools/36.0.0/apksigner" verify --verbose "$APK"
"$ANDROID_HOME/build-tools/36.0.0/aapt" dump badging "$APK"
"$ANDROID_HOME/build-tools/36.0.0/aapt" dump xmltree "$APK" AndroidManifest.xml

cp "$APK" ../../skills/adb-control-android/assets/adb-control-companion.apk
python3 ../../skills/adb-control-android/scripts/package_skill.py
```

## Signer transition

历史 `0.1.0` 资产由本机 Android Debug 证书签名，`0.2.0` 起使用独立 release signer。Android 不允许两个 signer 直接覆盖安装；Host 会显式报告 `INSTALL_FAILED_UPDATE_INCOMPATIBLE`，不会自动卸载或清除设备状态。
