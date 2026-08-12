---
name: arkts-error-fixes
description: Solutions for ArkTS compilation errors and type mismatches. Load this skill when compilation fails or when fixing ArkTS type errors.
---

# Harmony Error Fixes

This skill provides solutions for common ArkTS compilation errors and type mismatches encountered during HarmonyOS development.

## Recommended companion MCP

Use this skill together with [`deveco-harmony-mcp-server`](https://github.com/JaxsonWang/agent-toolkit/tree/main/mcp/deveco-harmony-mcp-server) when it is configured:

1. Capture the real diagnostic with `arkts_check` for the affected `.ets` file or `build_project` for project-level failures.
2. Classify the diagnostic and load only the matching file under `references/` and its positive/negative example collection under `assets/`.
3. Use `arkts_knowledge_search` when the failing SDK API or type contract is unfamiliar or version-sensitive; it supplements rather than replaces this error library.
4. Apply the smallest root-cause fix, then rerun `arkts_check` and `build_project`.
5. After a successful build, use `start_app` when runtime verification is relevant and `verify_ui` only when UI acceptance is explicitly requested.

The skill supplies the diagnosis workflow, error references, and positive/negative example collections; the MCP supplies executable checks, builds, runs, logs, and UI verification. Some asset files contain multiple alternatives and are not standalone pages; copy only the relevant snippet. If the MCP is unavailable, perform the static/reference analysis and clearly mark build and device validation as not executed.

## Error Categories

| Category | Description |
|-----------|-------------|
| Notification API Type Errors | ContentType type incompatibility |
| Window API Type Errors | Type inference issues with `window.getLastWindow` |
| AppStorage Type Errors | Type inference errors with `AppStorage.get()` |
| Object Spread Type Errors | Type inference issues with object spread |
| @StorageLink Default Value Errors | Missing default values for `@StorageLink` properties |
| Object Literal Interface Errors | Object literals without explicit interfaces |
| Object Literal Type Errors | Using object literal types in return type annotations |
| Function Return Type Errors | Limited return type inference |
| Arrow Function Conversion Errors | Using function expressions instead of arrow functions |
| Color Property Errors | Non-existent `Color` properties |
| Interface Method Signature Errors | Method signature mismatches in object literals |
| AvoidArea Type Errors | Missing `visible` property in `AvoidArea` type |
| Standalone Function `this` Errors | Using `this` in standalone functions |
| TitleButtonRect Type Errors | Incorrect return type for `getTitleButtonRect`; accessing non-existent properties (left, top) |
| Catch Clause Type Errors | Type annotations in catch clauses |
| ESObject Type Errors | Restricted usage of ESObject type |
| Resource Conversion Errors | Resource to string/number conversion errors |
| Unused Variable Warnings | Declared but never used variables |
| IDataSource Type Errors | LazyForEach requires IDataSource implementation |
| Duplicate Entry Errors | Multiple @Entry decorators in same file |
| Possibly Null Errors | Object possibly null when accessing properties |

## Quick Reference

| Error Type | Solution |
|------------|-----------|
| Notification type error | Cast to `number` type |
| Window type error | Use callback pattern for `getLastWindow` |
| AppStorage type error | Use `@StorageLink` with `LocalStorage` or `AppStorage.setAndLink` (avoid `setOrCreate`) |
| Object spread error | Explicitly type objects |
| @StorageLink default value error | Add `= undefined` or specific default value |
| Object literal interface error | Define interface before using object literal |
| Object literal type error | Define interface and use it as return type |
| Function return type error | Add explicit return type annotation |
| Arrow function conversion error | Convert `function` to arrow function `=>` |
| Color property error | Use hex color values instead of non-existent Color properties |
| Interface method signature error | Use property syntax `method: () => {}` instead of method syntax |
| AvoidArea type error | Add `visible: false` property to AvoidArea object |
| Standalone function `this` error | Pass context as parameter: `function foo(context: Context)` |
| TitleButtonRect type error | Use `window.TitleButtonRect` instead of `window.Rect`; only `width` and `height` properties available |
| Catch clause type error | Remove the catch parameter annotation and narrow the value before use |
| ESObject type error | Use `ESModule` or specific types instead of `ESObject` |
| Resource conversion error | Use Resource directly in UI components or use ResourceManager |
| Unused variable warning | Use console.info/hilog or delete unused variable |
| IDataSource type error | Implement IDataSource interface for LazyForEach |
| Duplicate Entry error | Remove extra @Entry, use @Component for child components |
| Possibly Null error | Use !== null check or optional chaining |

## Detailed Error Solutions

### Notification API Type Errors
- [Notification Type Error](./references/notification_errors.md)
- [Code Example](./assets/NotificationError.ets)

### Window API Type Errors
- [Window Type Inference Error](./references/window_type_errors.md)
- [Code Example](./assets/WindowTypeError.ets)

### AppStorage Type Errors
- [AppStorage Type Error](./references/appstorage_errors.md)
- [Code Example](./assets/AppStorageError.ets)

### Object Spread Type Errors
- [Object Spread Type Error](./references/object_spread_errors.md)
- [Code Example](./assets/ObjectSpreadError.ets)

### @StorageLink Default Value Errors
- [@StorageLink Default Value Error](./references/storage_link_default_errors.md)
- [Code Example](./assets/StorageLinkDefaultError.ets)

### Object Literal Interface Errors
- [Object Literal Interface Error](./references/object_literal_interface_errors.md)
- [Code Example](./assets/ObjectLiteralInterfaceError.ets)

### Object Literal Type Errors
- [Object Literal Type Error](./references/object_literal_type_errors.md)
- [Code Example](./assets/ObjectLiteralTypeError.ets)

### Function Return Type Errors
- [Function Return Type Error](./references/function_return_type_errors.md)
- [Code Example](./assets/FunctionReturnTypeError.ets)

### Arrow Function Conversion Errors
- [Arrow Function Conversion Error](./references/arrow_function_conversion_errors.md)
- [Code Example](./assets/ArrowFunctionConversionError.ets)

### Color Property Errors
- [Color Property Error](./references/color_property_errors.md)
- [Code Example](./assets/ColorPropertyError.ets)

### Interface Method Signature Errors
- [Interface Method Signature Error](./references/interface_method_signature_errors.md)
- [Code Example](./assets/InterfaceMethodSignatureError.ets)

### AvoidArea Type Errors
- [AvoidArea Type Error](./references/avoid_area_type_errors.md)
- [Code Example](./assets/AvoidAreaTypeError.ets)

### Standalone Function `this` Errors
- [Standalone Function `this` Error](./references/standalone_function_errors.md)
- [Code Example](./assets/StandaloneFunctionError.ets)

### TitleButtonRect Type Errors
- [TitleButtonRect Type Error](./references/title_button_rect_type_errors.md)
- [Code Example](./assets/TitleButtonRectTypeError.ets)

### Catch Clause Type Errors
- [Catch Clause Type Error](./references/catch_clause_type_errors.md)
- [Code Example](./assets/CatchClauseTypeError.ets)

### ESObject Type Errors
- [ESObject Type Error](./references/esobject_type_errors.md)
- [Code Example](./assets/ESObjectTypeError.ets)

### Resource Conversion Errors
- [Resource Conversion Error](./references/resource_conversion_errors.md)
- [Code Example](./assets/ResourceConversionError.ets)

### Unused Variable Warnings
- [Unused Variable Warning](./references/unused_variable_warnings.md)
- [Code Example](./assets/UnusedVariableWarning.ets)

### IDataSource Type Errors
- [IDataSource Type Error](./references/idata_source_errors.md)
- [Code Example](./assets/IDataSourceError.ets)

### Duplicate Entry Errors
- [Duplicate Entry Error](./references/duplicate_entry_errors.md)
- [Code Example](./assets/DuplicateEntryError.ets)

### Possibly Null Errors
- [Possibly Null Error](./references/possibly_null_errors.md)
- [Code Example](./assets/PossiblyNullError.ets)

### Window Rect/Size Type Errors
- [Window Rect/Size Type Error](./references/window_rect_size_errors.md)
- [Code Example](./assets/WindowRectSizeError.ets)

## Additional migrated cases

The source library also contains the following focused cases. Load one only when the real diagnostic or API matches. If an older example conflicts with `arkts-grammar-standards`, current SDK declarations, or `arkts_check`, those verified sources take precedence.

| Diagnostic or API | Reference | Example collection |
| --- | --- | --- |
| `arkts-no-any-unknown` | [Explicit types](./references/any_type_errors.md) | [AnyTypeError.ets](./assets/AnyTypeError.ets) |
| GridRow breakpoint/media query type mismatch | [Breakpoint types](./references/breakpoint_type_errors.md) | [BreakpointTypeError.ets](./assets/BreakpointTypeError.ets) |
| UI implementation outside a component/build context | [Implementation not allowed](./references/implementation_not_allowed_errors.md) | [ImplementationNotAllowedError.ets](./assets/ImplementationNotAllowedError.ets) |
| Hard-coded color/theme warning | [Color consistency](./references/color_consistency_errors.md) | [ColorConsistencyError.ets](./assets/ColorConsistencyError.ets) |
| Display module versus instance listener mismatch | [Display listeners](./references/display_listener_type_errors.md) | [DisplayListenerTypeError.ets](./assets/DisplayListenerTypeError.ets) |
| Unsupported TypeScript utility type | [Utility types](./references/utility_type_errors.md) | [UtilityTypeError.ets](./assets/UtilityTypeError.ets) |
| `@State` on a non-component class | [Decorator state](./references/decorator_state_errors.md) | [DecoratorStateError.ets](./assets/DecoratorStateError.ets) |
| `Context | undefined` passed as `Context` | [Context narrowing](./references/context_type_errors.md) | [ContextTypeError.ets](./assets/ContextTypeError.ets) / [StandaloneFunctionContext.ets](./assets/StandaloneFunctionContext.ets) |
| `fontColor` applied to a container | [fontColor ownership](./references/fontcolor_property_errors.md) | [FontColorPropertyError.ets](./assets/FontColorPropertyError.ets) |
