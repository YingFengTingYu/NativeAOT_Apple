# Text Transfer

一个纯 C# 窗口示例，把 SwiftUI 文本卡片和输入框放在两个 `UIHostingController` 中，由 UIKit 管理窗口、布局和原生按钮。项目的目标框架取自工作负载的构建配置，平台 DLL 由 SDK 自动引用。

激活本地 macios visionOS 工作负载，在项目目录执行以下命令。

```sh
dotnet publish -c Release -r visionossimulator-arm64 -o out/simulator
dotnet publish -c Release -r visionos-arm64 -o out/device
```

真机产物默认使用临时签名。要安装到设备上，请使用有效的签名和描述文件。

## 模拟器

启动一个 visionOS 模拟器，把它的 UDID 设为 `VISION_SIM`。

```sh
xcrun simctl install "$VISION_SIM" out/simulator/TextTransfer.app
xcrun simctl launch "$VISION_SIM" org.nativeaot.texttransfer
```

拖动上方卡片到输入框，检查预览和文本。也可以点按“读取卡片文本”，通过系统的 `NSItemProvider` 异步加载 UTF-8 文本并写回绑定。再次点按可以清空输入框。

加上 `--verify` 后，应用首次激活时会发送原生按钮的主操作事件，等待 C# 读取文本，核对 SwiftUI 绑定并打印 `Native button to Swift text binding PASS`。这一检查不模拟拖动手势。

```sh
xcrun simctl launch --terminate-running-process --console "$VISION_SIM" org.nativeaot.texttransfer --verify
```
