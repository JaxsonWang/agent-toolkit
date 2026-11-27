# Catch Clause Variable Type Annotation Error

## 错误描述

ArkTS 的 catch 子句不写变量类型注解。诊断文本沿用 TypeScript 的提示，但 ArkTS 同时禁止 `any` 和 `unknown`，不能按提示将它们加到 catch 参数上。

## 错误示例

```typescript
try {
  await someAsyncOperation();
} catch (error: Error) {
  console.error('发生错误:', error);
}
```

**错误信息：**
```
Catch clause variable type annotation must be 'any' or 'unknown' if specified.
```

## 解决方案

### 方案1：移除类型注解（推荐）

```typescript
try {
  await someAsyncOperation();
} catch (error) {
  console.error('发生错误:', error);
}
```

### 读取 SDK 错误字段

```typescript
import { BusinessError } from '@kit.BasicServicesKit';

try {
  await someAsyncOperation();
} catch (error) {
  const businessError = error as BusinessError;
  console.error(`code: ${businessError.code}, message: ${businessError.message}`);
}
```

## 详细说明

同步 catch 使用 `catch (error)`；在捕获 SDK 错误后，再将变量断言为 `BusinessError` 读取 `code` 和 `message`。Promise `.catch()` 的回调形参不属于 catch 子句，应按具体接口错误类型标注。

## 简单示例

```typescript
import { camera } from '@kit.CameraKit';

@Entry
@Component
struct CameraExample {
  private cameraManager: camera.CameraManager | null = null;

  async aboutToAppear() {
    try {
      const context = this.getUIContext().getHostContext() as common.UIAbilityContext;
      this.cameraManager = camera.getCameraManager(context);
    } catch (error) {
      console.error('初始化相机失败:', error);
    }
  }

  build() {
    Text('Camera Example')
  }
}
```

## 详细代码示例

> [CatchClauseTypeError.ets](../assets/CatchClauseTypeError.ets) - 完整的 catch 子句类型注解错误示例和修复方案
