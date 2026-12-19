# Text Transfer

一个纯 C# 窗口示例，把 SwiftUI 文本卡片和输入框放在两个 `UIHostingController` 中，由 UIKit 管理窗口、布局和原生按钮。项目的目标框架取自工作负载的构建配置，平台 DLL 由 SDK 自动引用。

激活本地 macios visionOS 工作负载，在项目目录执行以下命令。

```sh
dotnet build -c Release -r visionossimulator-arm64 -o out/simulator
dotnet publish -c Release -r visionos-arm64 -p:EnableCodeSigning=false -o out/device
```

此处显式关闭了设备签名。安装 IPA 前请使用有效的签名和描述文件。

## 模拟器

启动一个 visionOS 模拟器，把它的 UDID 设为 `VISION_SIM`。

```sh
xcrun simctl install "$VISION_SIM" out/simulator/TextTransfer.app
xcrun simctl launch "$VISION_SIM" org.nativeaot.texttransfer
```

拖动上方卡片到输入框，检查按钮是否显示“松开以填入”，松开后确认文本。visionOS 27 起卡片通过拖动容器按本地标识符查询文本，早期版本使用带预览的文本拖动。接收端可把多段文本按顺序合并。

也可以点按“读取卡片文本”。按钮通过 `TryDropAsync` 让系统的 `NSItemProvider` 导出文本，再由 `Transferable` 导入并调用同一个接收函数。再次点按可以清空输入框。

加上 `--verify` 后，应用首次激活时会发送原生按钮的主操作事件，等待 C# 读取文本，核对 SwiftUI 绑定并打印 `Native button to Swift text binding PASS`。这一检查不模拟拖动手势。

```sh
xcrun simctl launch --terminate-running-process --console "$VISION_SIM" org.nativeaot.texttransfer --verify
```
