# Apple Silicon 上的 visionOS .NET SDK

这个实验性工作负载让普通 `Microsoft.NET.Sdk` 项目使用 `net11.0-visionos`。C# 编译器自动引用 `NativeAOT.visionOS.dll`，应用无需引用 WindEngine。`dotnet build` 编译托管代码，`dotnet publish` 运行本仓库的 NativeAOT 和 Xcode，生成已签名的 ARM64 应用。

## 已安装时直接创建项目

在新的 bash 或 zsh 会话中运行。项目放在运行时源码树外，避免继承仓库的构建设置。

```sh
source "$HOME/.local/share/NativeAOT_Apple/visionos-sdk/activate.sh"
cd "$HOME/repos"
dotnet new visionos -n HelloVision
dotnet publish HelloVision -c Release -r visionossimulator-arm64 -o out/sim
dotnet publish HelloVision -c Release -r visionos-arm64 -o out/device
```

省略 `-r` 时默认选模拟器。两个目录分别包含 `HelloVision.app`，其中的可执行文件使用不同的 Mach-O 平台标记。用 `xcrun vtool -show-build out/device/HelloVision.app/HelloVision` 检查真机目标。

```sh
xcrun simctl list devices available
export VISION_SIM='<Apple Vision Pro 模拟器 UDID>'
xcrun simctl bootstatus "$VISION_SIM" -b
xcrun simctl install "$VISION_SIM" out/sim/HelloVision.app
xcrun simctl launch "$VISION_SIM" org.nativeaot.HelloVision
```

[模板示例](../Sample/Program.cs) 使用 C# 创建 UIKit 窗口、设置最小窗口尺寸、读取资源、响应滑块和按钮。UI 操作在主线程执行，后台任务可使用 `await MainThread.InvokeAsync(...)`。`UIControl.AddAction` 返回的订阅可在主线程释放。`WillConnect` 接收启动选项，`OpenURLContexts` 接收运行期间打开的 URL。自定义 scheme 需在 `Info.plist` 的 `CFBundleURLTypes` 声明。

## 从源码安装

在含有本目录的 NativeAOT_Apple 仓库根目录运行。需要 Apple Silicon、与[版本配置](../../apple/Versions.props)匹配的 .NET SDK、完整 Xcode 及匹配的 XROS 和 XRSimulator SDK、Python 3.9+、CMake 3.24+、Ninja 和首次 NuGet 还原所需的网络。运行 UI 测试还需安装模拟器运行时。

```sh
sdk="$HOME/.local/share/NativeAOT_Apple/visionos-sdk"
python3 ports/visionos/sdk/install.py --output "$sdk"
dotnet new install "$sdk/templates"
source "$sdk/activate.sh"
dotnet new list visionos
```

安装脚本默认输出到仓库的 `artifacts/visionos-sdk`。指定 `--output` 可选择专用目录。重装会替换该目录，请将自己的项目保存在其他位置。模板只需注册一次，可用 `dotnet new uninstall "$sdk/templates"` 注销。激活脚本仅改变当前终端的 `DOTNETSDK_WORKLOAD_MANIFEST_ROOTS` 和 `DOTNETSDK_WORKLOAD_PACK_ROOTS`，关闭终端即可退出。系统 SDK 保持原样。当前使用本地 manifest 和 pack，暂未通过 `dotnet workload install visionos` 分发。

## 接入现有项目

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net11.0-visionos</TargetFramework>
    <OutputType>Exe</OutputType>
    <ApplicationId>org.example.hello</ApplicationId>
    <ApplicationTitle>Hello</ApplicationTitle>
    <ApplicationDisplayVersion>1.0</ApplicationDisplayVersion>
    <ApplicationVersion>1</ApplicationVersion>
  </PropertyGroup>
  <ItemGroup>
    <BundleResource Include="Welcome.txt" />
  </ItemGroup>
</Project>
```

在项目内添加入口和资源。类库可省略 `OutputType`，通过 `ProjectReference` 引用。`#if VISIONOS` 可用于跨平台源码。需要自动跟随本地工作负载的项目可读 `$(NativeAOTVisionOSTargetFramework)`。发布器已执行 AOT 和链接，请省略 `PublishAot`、`SelfContained`、`PublishTrimmed` 和 `PublishSingleFile`。

| 配置 | 用法 |
| --- | --- |
| `SupportedOSPlatformVersion` | 设置应用最低系统版本。原生对象、最终链接与 `MinimumOSVersion` 使用同一值，不能低于运行时配置 |
| `VisionOSInfoPlist` | 默认合并项目下的 `Info.plist`，可设置权限说明和 URL scheme。应用标识、版本等以项目属性为准 |
| `BundleResource` | `LogicalName` 或 `Link` 指定包内相对路径。普通 `Content` 也可用 `CopyToPublishDirectory` |
| `VisionOSNativeSource` 和 `VisionOSFramework` | 添加 Objective-C 源文件和要链接的 Apple 框架名 |
| `NativeReference` 和 `VisionOSDirectPInvoke` | 添加目标平台的静态库路径和需要直接调用的 P/Invoke 模块名 |
| `VisionOSSceneDelegate` | 使用自定义原生宿主时设置场景代理类，默认使用 SDK 的 UIKit 代理 |

默认使用临时签名，适用于模拟器和真机包结构检查。要安装到设备，请同时提供匹配 `ApplicationId` 的 `CodesignKey` 签名身份、`CodesignProvision` 描述文件路径和 `CodesignEntitlements` 权限文件路径。尚未验证实体设备安装、商店归档和分发。

## 升级与回归测试

[Versions.props](../../apple/Versions.props) 集中维护运行时和依赖版本、最低部署版本、pack 修订号。安装时根据 `dotnet --version` 推导 SDK 功能带，用 `xcrun` 读取两个 SDK 的版本与构建号，生成工作负载 manifest、TFM、RID 图和模板。切换 Xcode 或 .NET SDK 后重新安装，脚本会检测不匹配的运行时产物。编辑编译器或运行时源码后主动运行 `python3 ports/apple/build.py`。跨 .NET 大版本升级还需要合入相应的 `dotnet/runtime` 源码并验证其依赖和 ABI。

在仓库根目录设置 `sdk` 和 `VISION_SIM` 后运行以下检查。前两项可独立执行，最后一项会安装和卸载一个使用随机标识的测试应用。

```sh
python3 ports/visionos/smoke.py --device "$VISION_SIM"
python3 ports/visionos/sdk/check.py --sdk "$sdk" --publish --device "$VISION_SIM"
python3 ports/visionos/sdk/check-ui.py "$VISION_SIM" --sdk "$sdk"
```

- 运行时检查覆盖 GC、异常、线程、压缩、加密、本地化等，依赖源码树的构建产物。
- 项目检查覆盖普通 .NET 项目隔离、平台 DLL、错误 RID、类库引用、两种平台、资源、签名和模拟器执行。
- UI 检查使用临时模板目录，验证场景、窗口、主队列、事件解绑、系统 URL 发送及接收。需要复测外部链接时可在自有应用中注册 scheme，运行 `xcrun simctl openurl "$VISION_SIM" 'myapp://test/hello'` 并在模拟器确认。

## 公开 API 的覆盖范围

[索引器](../bindings/surface.py) 通过 Clang 从本机公开头文件提取 Objective-C 符号。`python3 ports/visionos/bindings/surface.py UIKit Foundation` 可单独重新索引。修改[类型和方法清单](../bindings/types.json)以及[生成器](../bindings/generate.py)，再安装 SDK，会生成静态 C# 和 Objective-C ARC 桥，并在两个 SDK 上编译检查。

升级前可保存旧 pack 的 `bound.json`。生成新绑定后运行以下命令。省略 `--baseline` 可只生成报告。

```sh
python3 ports/visionos/bindings/coverage.py --baseline /path/to/previous/bound.json
```

报告位于 `artifacts/obj/apple/visionos-api/coverage.json`。它统计 Foundation 和 UIKit 中可用的 Objective-C 方法和属性，并按类是否已纳入清单列出未生成的成员。手写绑定、构造函数、Swift 声明和其他框架不在生成数量内。报告只检查符号增减，行为和 ABI 仍需运行测试。SwiftUI、RealityKit、ARKit 和沉浸式宿主尚未覆盖。运行时当前复用 iOS NativeAOT 包中除 CoreLib 之外的托管框架 IL，原生库面向 visionOS 单独构建。更多限制见[运行时指南](../README.md)。
