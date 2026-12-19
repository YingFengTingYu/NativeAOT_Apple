# Component Wave

这个纯 C# 示例在体积窗口中绘制一排随时间起伏的彩色柱体。SwiftUI 标签用 0.35 秒从下方移入，点击它可以暂停或继续。

标签的目标变换相对于父实体 `root`。调用 `Move` 后可以释放返回的控制器包装器，RealityKit 会继续播放动画。若需要控制播放，保留该控制器直到操作完成。

在 Apple Silicon Mac 上激活配套的 visionOS workload，将本目录复制到独立目录。项目从 SDK 读取目标框架并自动引用平台程序集。在复制出的项目目录中执行以下命令。

```sh
dotnet build -c Release -r visionossimulator-arm64 -o output/simulator
dotnet publish -c Release -r visionos-arm64 -p:EnableCodeSigning=false -o output/device
```

将 `VISION_SIM` 设置为已启动的 Apple Vision Pro 模拟器 UDID，运行以下命令。

```sh
xcrun simctl install "$VISION_SIM" output/simulator/ComponentWave.app
xcrun simctl launch --console "$VISION_SIM" org.nativeaot.componentwave
```

每根柱体由一个空实体和两个组件组成。首次调用 `Set(model, pose)` 一次写入网格材质和变换。每帧只修改变换并调用 `Set(pose)` 写回。第 30 次更新时，示例通过实体重新取得组件集合，读取模型、缩放和位移，并用 `Scene.PerformQuery` 查询带有 `ModelComponent` 的实体。查询会返回底座等其他模型，示例按实体 ID 核对 25 根柱体。全部找到后输出 `Scene query matched all 25 bars` 和 `Component wave verified after 30 updates`。这项检查不依赖显示器刷新率。

场景重建时先释放帧订阅，再释放保存的变换、集合和实体句柄。网格和材质在创建时由 RealityKit 保留，因此初始包装对象可以提前释放。真机安装还需要适用的签名身份和描述文件。
