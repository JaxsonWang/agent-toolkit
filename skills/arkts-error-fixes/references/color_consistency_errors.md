# 颜色资源一致性

## 问题描述

在 ArkUI 中直接散落硬编码颜色，会触发分层参数警告，并且难以统一处理主题和深色模式：

```text
It is recommended that you use layered parameters for easier color mode switching and theme color changing.
```

```typescript
// ❌ 页面中直接散落颜色值
Text('内容')
  .fontColor('#333333')
  .backgroundColor('#FFFFFF')
```

## 规则

- 应用品牌色、页面背景色、文字色和分割线色统一定义为 `app.color.*` 资源。
- 浅色和深色资源使用相同名称，通过 `resources/base` 与 `resources/dark` 提供不同值。
- 只有当前 SDK 明确定义的系统语义色才能使用 `sys.color.*`；不得根据 `ohos_id_color_*` 命名规律推导不存在的资源名。
- 不是所有颜色都必须改成系统颜色。业务品牌色应由应用资源维护。

## 应用颜色资源

`resources/base/element/color.json`：

```json
{
  "color": [
    { "name": "page_background", "value": "#F5F5F5" },
    { "name": "surface", "value": "#FFFFFF" },
    { "name": "primary", "value": "#007DFF" },
    { "name": "text_primary", "value": "#182431" },
    { "name": "text_on_primary", "value": "#FFFFFF" },
    { "name": "divider", "value": "#E5E5E5" }
  ]
}
```

`resources/dark/element/color.json`：

```json
{
  "color": [
    { "name": "page_background", "value": "#121212" },
    { "name": "surface", "value": "#1F1F1F" },
    { "name": "primary", "value": "#5EA1FF" },
    { "name": "text_primary", "value": "#F1F3F5" },
    { "name": "text_on_primary", "value": "#FFFFFF" },
    { "name": "divider", "value": "#3A3A3A" }
  ]
}
```

ArkUI 代码只引用稳定的应用资源名：

```typescript
@Entry
@Component
struct ColorResourceExample {
  build() {
    Column() {
      Text('标题')
        .fontColor($r('app.color.text_primary'))

      Button('操作')
        .backgroundColor($r('app.color.primary'))
        .fontColor($r('app.color.text_on_primary'))
    }
    .backgroundColor($r('app.color.page_background'))
  }
}
```

## 系统颜色资源

当当前 SDK 已经明确提供某个系统语义色时，可以直接使用它。不要从已有名称推导相似名称，也不要维护一张脱离 SDK 版本的 `sys.color.*` 猜测表。

## 示例集合

[ColorConsistencyError.ets](../assets/ColorConsistencyError.ets) 展示硬编码颜色与应用资源颜色的对比。该示例依赖上面的应用颜色资源定义。
