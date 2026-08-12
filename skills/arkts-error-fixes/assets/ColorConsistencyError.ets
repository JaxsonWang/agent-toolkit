/**
 * Positive/negative color reference collection.
 * The app.color resources are defined in references/color_consistency_errors.md.
 */

@Entry
@Component
struct ColorConsistencyExample {
  build() {
    Column() {
      Text('硬编码颜色（不推荐）')
        .fontSize(14)
        .fontColor('#666666')
        .margin({ bottom: 8 })

      Column() {
        Text('散落在页面中的固定颜色')
          .fontSize(16)
          .fontColor('#333333')
          .padding(12)
          .width('100%')
          .backgroundColor('#FFFFFF')
          .borderRadius(8)
      }
      .width('100%')
      .padding(16)
      .backgroundColor('#F5F5F5')
      .borderRadius(8)
      .margin({ bottom: 20 })

      Text('应用颜色资源（推荐）')
        .fontSize(14)
        .fontColor($r('app.color.text_primary'))
        .margin({ bottom: 8 })

      Column() {
        Text('由 base/dark 资源提供主题值')
          .fontSize(16)
          .fontColor($r('app.color.text_primary'))
          .padding(12)
          .margin({ bottom: 8 })
          .width('100%')
          .backgroundColor($r('app.color.surface'))
          .borderRadius(8)

        Divider()
          .color($r('app.color.divider'))

        Button('操作按钮')
          .backgroundColor($r('app.color.primary'))
          .fontColor($r('app.color.text_on_primary'))
          .margin({ top: 16 })
      }
      .width('100%')
      .padding(16)
      .backgroundColor($r('app.color.surface'))
      .borderRadius(8)
    }
    .width('100%')
    .height('100%')
    .padding(20)
    .backgroundColor($r('app.color.page_background'))
  }
}
