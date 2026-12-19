# Material Gallery

将同一球体网格和同一个 sRGB 颜色应用于三种 RealityKit 材质。左侧关闭光照，中间使用简单材质，右侧使用较低粗糙度的金属材质。三块文字标签是 SwiftUI 附件。示例只包含 C#，不需要编写 Swift 或配置额外的平台 DLL 引用。

在 Apple Silicon Mac 上安装并激活配套的 visionOS workload，将本目录复制到独立目录。进入复制出的项目目录，发布需要的目标。

```sh
dotnet build -c Release -r visionossimulator-arm64 -o output/simulator
dotnet publish -c Release -r visionos-arm64 -p:EnableCodeSigning=false -o output/device
```

项目从已安装的 SDK 读取目标框架。模拟器需要已启动的 Apple Vision Pro 设备。将 `VISION_SIM` 设为该设备的 UDID 后运行以下命令。

```sh
xcrun simctl install "$VISION_SIM" output/simulator/MaterialGallery.app
xcrun simctl launch "$VISION_SIM" org.nativeaot.materialgallery
```

真机目标的本地发布只验证构建和打包。安装到头显还需要适用的签名身份和描述文件。
