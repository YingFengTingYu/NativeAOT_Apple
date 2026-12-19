# visionOS 原版 SDK 对照基线

新项目请先参阅 [macios 版应用 SDK](../macios/README.md)，它自动引用 `Microsoft.visionOS.dll`。下文保留早期绑定方案和测试。两套工作负载使用同一个标识 `visionos`，请使用各自独立的 CLI 目录和终端会话。

这个实验性工作负载让普通 `Microsoft.NET.Sdk` 项目使用 `net11.0-visionos`。C# 编译器自动引用 `NativeAOT.visionOS.dll`，应用无需引用 WindEngine。`dotnet build` 编译托管代码，`dotnet publish` 运行本仓库的 NativeAOT 和 Xcode，生成 ARM64 应用。

## 已安装时直接创建项目

以下示例使用标准 CLI 安装模式。在新的 bash 或 zsh 会话中运行。项目放在运行时源码树外，避免继承仓库的构建设置。

```sh
source "$HOME/.local/share/NativeAOT_Apple/visionos-cli/activate.sh"
dotnet workload list
cd "$HOME/repos"
dotnet new visionos -n HelloVision
dotnet publish HelloVision -c Release -r visionossimulator-arm64 -o out/sim
dotnet publish HelloVision -c Release -r visionos-arm64 -o out/device
```

省略 `-r` 时默认发布到真机目标，普通构建和运行仍选模拟器。两个目录分别包含 `HelloVision.app`，其中的可执行文件使用不同的 Mach-O 平台标记。用 `xcrun vtool -show-build out/device/HelloVision.app/HelloVision` 检查真机目标。真机发布默认还生成 `HelloVision.ipa`，可用 `-p:BuildIpa=false` 关闭。可用 `IpaPackageDir` 和 `IpaPackageName` 改变输出位置与名称，或直接提供优先级更高的 `IpaPackagePath`。

```sh
xcrun simctl list devices available
export VISION_SIM='<Apple Vision Pro 模拟器 UDID>'
xcrun simctl bootstatus "$VISION_SIM" -b
dotnet run --project HelloVision -c Release
```

`dotnet run` 会打包、安装并启动应用，控制台输出保留在当前终端。只有一个 visionOS 模拟器已启动时，可以省略 `VISION_SIM`。指定的 UDID 必须对应已开机的 visionOS 模拟器。可用 `--` 向应用传参。真机请使用发布命令和自己的签名。

[模板示例](../Sample/Program.cs) 使用 C# 创建 UIKit 窗口、设置最小窗口尺寸、读取资源、响应滑块和按钮。UI 操作在主线程执行，后台任务可使用 `await MainThread.InvokeAsync(...)`。`UIControl.AddAction` 返回的订阅可在主线程释放。`WillConnect` 接收启动选项，`OpenURLContexts` 接收运行期间打开的 URL。自定义 scheme 需在 `Info.plist` 的 `CFBundleURLTypes` 声明。

## NativeAOT 静态回调

当原生源码需要调用托管程序集中的 `[UnmanagedCallersOnly(EntryPoint = "...")]` 时，在应用项目的 `ItemGroup` 内加入 `<VisionOSUnmanagedEntryPointAssembly Include="PlatformLib" />`。填写已引用程序集的简单名称，应用自身可填 `$(AssemblyName)`。这些入口可供应用内的原生代码在静态链接时引用，符号可见性为隐藏。工作负载的 [双目标发布测试](check.py) 验证了原生源码调用独立类库中未从 C# 调用的入口。

## SwiftUI 窗口与沉浸式空间

```sh
dotnet new visionos-swiftui -n MySpace
dotnet run --project MySpace -c Release
```

在主窗口选择“打开空间”显示球体，选择“关闭空间”返回。这个模板将 `VisionOSAppHost` 设为 `SwiftUI`，交由 SwiftUI 建立场景。默认的 `visionos` 模板仍使用 UIKit。自定义 `Info.plist` 时，请勿用 UIKit 场景代理覆盖 SwiftUI 的场景清单。

[示例入口](../SwiftScenes/Program.cs)在主线程调用 `VisionApplication.Main`。应用可注册一个命名窗口组和一个可选的命名沉浸式空间。只需要普通窗口时可仅传入一个 `SwiftBindings.SwiftUI.View`。应用也可用内置的 `Text` 或 `RealityView` 作为根视图。

- `ScenePhaseChanged` 通知每个根视图的活跃、非活跃和后台状态。同一应用有多个场景时可能收到多次通知。当前接口不区分每个场景实例。
- `OpenWindowAsync`、`DismissWindowAsync`、`OpenImmersiveSpaceAsync`、`DismissImmersiveSpaceAsync` 使用活动场景的环境。打开空间后应处理 `Opened`、`UserCancelled` 和 `Error` 三种结果。窗口动作完成仅表示请求已发出。
- C# 可以在 `RealityView` 的创建和更新回调内操作 `RealityViewContent`。回调是同步的，返回后临时内容对象即失效。`GetEntities()` 和 `Entity.GetChildren()` 返回独立的实体快照，调用方应释放各包装对象。`ModelEntity.AsEntity()` 可用于层级和变换操作。`System.Numerics.Matrix4x4` 的行映射到 Swift 矩阵的列。
- 在 UIKit 应用中，`UIWindowSceneDelegate.RestoreInteractionState` 可能收到空活动。可覆盖 `StateRestorationActivity` 返回用于恢复的 `NSUserActivity`，或在没有状态时返回空值。

在主线程同步处理 `VisionApplication.ScenePhaseChanged` 时可调用 `GetSceneEnvironment()`，取得触发事件的窗口或沉浸式空间的环境副本。在回调外调用会返回 `null`。修改副本不会写回视图树。用 `using` 释放环境和从中读取的 Swift 对象。

```csharp
VisionApplication.ScenePhaseChanged += phase =>
{
    using var environment = VisionApplication.GetSceneEnvironment();
    if (environment == null) return;
    using var size = environment.DynamicTypeSize;
    Console.WriteLine($"{phase}  scale={environment.DisplayScale}  accessibilitySize={size.IsAccessibilitySize}  reduceMotion={environment.AccessibilityReduceMotion}");
};
```

## RealityKit 碰撞查询

对实体调用 `GenerateCollisionShapes(true)` 可为层级创建碰撞形状。将实体加入场景并等待 RealityKit 同步后，在主线程使用 `entity.Scene` 取得场景。可通过 `Raycast` 传入起点与终点，或传入原点、方向与长度。`ConvexCast` 还可指定移动的形状和起止旋转。完整调用见[场景测试](../SwiftScenes/Checks.cs.in)。

同步和异步绑定都可以传递已投影 Swift 类型的数组。返回的每个元素都持有独立引用，使用完需要逐个释放。输入数组可以为空集合，允许为空的数组还可以传 `null`。元素本身不能为 `null`。

## ARKit 会话

使用 `SwiftBindings.ARKit` 中的 `ARKitSession` 和 `WorldTrackingProvider`。下例只查询授权状态。其他追踪能力可能需要权限说明、授权或特定硬件。

```csharp
using var session = ARKitSession.Create();
var states = await session.QueryAuthorizationAsync(ARKitSession.AuthorizationType.WorldSensing);
```

各提供程序通过 `IDataProvider` 传给 `RunAsync`。例如 `PlaneDetectionProvider.RequiredAuthorizations` 返回平面检测所需的授权类型，可以传给 `QueryAuthorizationAsync`。查询支持状态、读取所需权限和启动会话是三个独立步骤。调用较新系统的 API 时，平台 DLL 会检查系统版本。在较旧系统上应处理 `PlatformNotSupportedException`，这也适用于提供程序的静态属性。

明确需要请求权限时再调用 `RequestAuthorizationAsync`。`IsAuthorizationAvailable` 判断该系统能否表示指定的授权类型。运行会话前还应检查对应提供程序的 `IsSupported`。用 `await session.RunAsync(world)` 启动已创建的跟踪提供程序，结束时调用 `session.Stop()`。模拟器测试会验证会话状态、权限查询和数据转换。真实传感器数据与交互授权仍需设备验证。

通过 `session.Events` 逐条等待 ARKit 的状态和授权事件。要观察启动过程，应先开始迭代，再从另一个任务调用 `RunAsync`。用 `CancellationToken` 取消挂起的等待。事件、`item.Error` 和每次读取 `DataProviders` 得到的对象各自持有一个 Swift 引用，需要独立释放。

```csharp
static async Task Observe(ARKitSession session, CancellationToken token)
{
    await foreach (var item in session.Events.WithCancellation(token))
    {
        using (item)
        {
            Console.WriteLine(item.Description);
            using var error = item.Error;
            if (error != null) Console.WriteLine($"{error.Code} {error.FailureReason} {error.RecoverySuggestion}");
            foreach (var provider in item.DataProviders)
                using (provider) Console.WriteLine(provider.GetType().Name);
        }
    }
}
```

## 用本地 NuGet 源安装工作负载

已安装者可以跳过本节。使用解压后的工作负载目录或从源代码生成的 `artifacts/visionos-feed`。需要与构建工具链匹配的 Apple Silicon .NET SDK、Xcode（包含真机和模拟器 SDK）和 Python 3.9+。以下操作可在普通用户权限下完成。

```sh
python3 bootstrap.py
source "$HOME/.local/share/NativeAOT_Apple/visionos-cli/activate.sh"
dotnet workload search visionos
dotnet workload install visionos --source "$VISIONOS_WORKLOAD_FEED" --skip-manifest-update
dotnet new list visionos
```

`bootstrap.py` 在全新目录中复制本机 .NET 主机、匹配的 SDK、基础引用包及本地源，预置 visionOS manifest。可使用 `--output` 指定其他尚不存在的目录。它不会覆盖已有 SDK。`dotnet workload install` 从本地源安装 SDK 包和模板包。该源只包含自定义工作负载，使用 `--skip-manifest-update` 可保留已选的清单。这里的 `visionos` 由此项目提供，未发布到微软的公共源。

激活脚本仅对当前 shell 及子进程生效，选择独立的 `dotnet`、`DOTNET_ROOT` 和 `DOTNET_CLI_HOME`。不会继承其他已安装工作负载。关闭终端即可恢复系统环境。请在新终端中激活，避免与下文开发模式的 manifest 和 pack 路径混用。

在已激活的私有 CLI 中可以卸载、从应用项目恢复工作负载。请在项目所在目录的上级执行。

```sh
dotnet workload uninstall visionos
dotnet workload restore HelloVision/HelloVision.csproj --source "$VISIONOS_WORKLOAD_FEED" --skip-manifest-update
```

## 从源码生成本地源

在含有本目录的 NativeAOT_Apple 仓库根目录运行。需要 Apple Silicon、与[版本配置](../../apple/Versions.props)匹配的 .NET SDK、完整 Xcode 及匹配的 XROS 和 XRSimulator SDK、Python 3.9+、CMake 3.24+、Ninja 和首次 NuGet 还原所需的网络。运行 UI 测试还需安装模拟器运行时。

```sh
python3 ports/visionos/sdk/feed.py --archive
python3 ports/visionos/sdk/check-workload.py --device "$VISION_SIM"
```

第一条命令生成本地源和带版本号的 ZIP 文件，第二条命令在临时 .NET 目录中测试安装、模板发现、卸载、缺包诊断、项目自动恢复、两种发布目标和模拟器启动。省略 `--device` 可在未启动模拟器时检查打包。新版本应提高 pack 修订号并生成新源，先在新目录验证后再切换激活脚本。

### 开发模式

只需调试平台 DLL、原生桥或发布目标时，也可以跳过 NuGet 打包，使用以下方式直接加载工作负载目录。与上面的独立 CLI 任选其一。

```sh
sdk="$HOME/.local/share/NativeAOT_Apple/visionos-sdk"
python3 ports/visionos/sdk/install.py --output "$sdk"
dotnet new install "$sdk/templates"
source "$sdk/activate.sh"
dotnet new list visionos
```

安装脚本默认输出到仓库的 `artifacts/visionos-sdk`。指定 `--output` 可选择专用目录。重装会替换该目录，请将自己的项目保存在其他位置。模板只需注册一次，可用 `dotnet new uninstall "$sdk/templates"` 注销。激活脚本仅改变当前终端的 `DOTNETSDK_WORKLOAD_MANIFEST_ROOTS` 和 `DOTNETSDK_WORKLOAD_PACK_ROOTS`，关闭终端即可退出。系统 SDK 保持原样。开发模式不注册 CLI 安装记录。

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
| `VisionOSSwiftSource` 和 `VisionOSSwiftModule` | 为应用编译 Swift 文件并生成 C# 绑定，默认模块名为 `AppSwift` |
| `VisionOSNativeSource` 和 `VisionOSFramework` | 添加 Objective-C 源文件和要链接的 Apple 框架名 |
| `NativeReference` 和 `VisionOSDirectPInvoke` | 添加目标平台的静态库路径和需要直接调用的 P/Invoke 模块名 |
| `VisionOSSceneDelegate` | 使用自定义原生宿主时设置场景代理类，默认使用 SDK 的 UIKit 代理 |

未配置签名时，独立 `.app` 默认使用临时签名，IPA 内的 `Payload/HelloVision.app` 未签名，不能直接安装到设备。`-p:EnableCodeSigning=false` 可同时关闭两个真机产物的签名。要签名，请同时提供匹配 `ApplicationId` 的 `CodesignKey` 签名身份、`CodesignProvision` 描述文件路径和 `CodesignEntitlements` 权限文件路径。尚未验证实体设备安装、商店归档和分发。

## 升级与回归测试

[Versions.props](../../apple/Versions.props) 集中维护运行时和依赖版本、最低部署版本、pack 修订号。安装时根据 `dotnet --version` 推导 SDK 功能带，用 `xcrun` 读取两个 SDK 的版本与构建号，生成工作负载 manifest、TFM、RID 图和模板。切换 Xcode 或 .NET SDK 后重新安装，脚本会检测不匹配的运行时产物。编辑编译器或运行时源码后主动运行 `python3 ports/apple/build.py`。跨 .NET 大版本升级还需要合入相应的 `dotnet/runtime` 源码并验证其依赖和 ABI。

开发模式可以在仓库根目录设置 `sdk` 和 `VISION_SIM` 后运行以下检查。前两项可独立执行，最后一项会安装和卸载一个使用随机标识的测试应用。

```sh
python3 ports/visionos/smoke.py --device "$VISION_SIM"
python3 ports/visionos/sdk/check.py --sdk "$sdk" --publish --device "$VISION_SIM"
python3 ports/visionos/sdk/check-ui.py "$VISION_SIM" --sdk "$sdk"
```

- 运行时检查覆盖 GC、异常、线程、压缩、加密、本地化等，依赖源码树的构建产物。
- 项目检查覆盖普通 .NET 项目隔离、平台 DLL、错误 RID、类库引用、两种平台、资源、签名和模拟器执行。
- UI 检查验证场景、窗口、主队列、事件解绑、QuartzCore 图层、WebKit 本地页面与系统 URL 收发。传入 `--run` 可直接检查 `dotnet run`。需要复测外部链接时可在自有应用中注册 scheme，运行 `xcrun simctl openurl "$VISION_SIM" 'myapp://test/hello'` 并在模拟器确认。

## Swift 自动绑定

普通 `net11.0-visionos` 项目已经可以使用平台 DLL 中的 Swift 类型。以下代码在主线程创建 SwiftUI 内容并交给 UIKit 窗口显示。可将模板的 `WillConnect(UIWindowScene scene)` 方法体替换为这段代码，保留类里的 `window` 字段。

```csharp
using var text = SwiftBindings.SwiftUI.Text.CreateVerbatim("你好，visionOS");
using var bold = text.Bold();
using var view = bold.AsAnyView();
using var padded = view.Padding(16);
using var center = SwiftBindings.SwiftUI.Alignment.Center;
using var framed = padded.Frame(320, null, center);
using var styled = framed.Opacity(0.9);
using var controller = styled.CreateHostingController();
window = new UIWindow(scene) { RootViewController = controller };
window.MakeKeyAndVisible();
```

上例指定宽度为 320，高度传入 `null` 交给 SwiftUI 决定。同步 Swift 调用的可选数值和布尔值对应 C# 可空值类型，`null` 与零、`false` 会分别传递。三维布局可以使用 `Frame(depth, depthAlignment)` 和 `ScaleEffect(x, y, z, anchor)`。

在主线程调用 `AsAnyView()` 可以把平台视图和应用自定义视图转成可组合的 `AnyView`。布局、阴影、字体、焦点等修饰符会返回独立的 SwiftUI 视图值，可以直接交给 `VisionApplication.Main` 或 `CreateHostingController()`。中间视图用 `using` 及时释放。

`SwiftBindings.Spatial` 提供三维点、向量、旋转、姿态、仿射与投影变换、射线和包围盒。Swift 的可失败构造器返回可空对象，例如 `Pose3D.CreateTransform(transform)`。`SwiftBindings.RealityKit` 提供实体与网格等类型。可通过 `SwiftBindings.ARKit.WorldTrackingProvider.IsSupported` 查询能力。此查询不会请求授权或启动追踪。框架覆盖范围见[平台清单](../swift/platform.json)。

双精度 SIMD 类型在 `SwiftBindings.Simd` 下。矩阵按列传递，例如 `Double4x3` 的 `C3` 是变换中的平移向量。每列的元素独立复制，不假定 Swift 向量与托管结构具有相同的内存对齐。

Spatial 运算符使用静态方法，例如 `Vector3D.Add(a, b)`、`Vector3D.Multiply(a, 2)` 和 `Vector3D.AreEqual(a, b)`。带 `Assign` 后缀的方法会修改传入的左操作数。

### 添加应用自己的 Swift 代码

在应用的项目文件中加入以下元素。模块名默认为 `AppSwift`，可用 `VisionOSSwiftModule` 指定。将 Swift 文件放在独立的源码子目录，避免通配符包含 `obj` 下的生成结果。

```xml
<PropertyGroup>
  <VisionOSSwiftModule>Greetings</VisionOSSwiftModule>
</PropertyGroup>
<ItemGroup>
  <VisionOSSwiftSource Include="Native/**/*.swift" />
</ItemGroup>
```

新建 `Native/Greeting.swift`，公开需要从 C# 调用的类型、构造函数和函数。

```swift
import SwiftUI

public struct Greeting: View {
    public let name: String
    public init(name: String) { self.name = name }
    public var body: some View { Text(verbatim: name).bold().padding() }
}

public func greet(_ name: String) async -> String { "Hello " + name }
```

现在可以把上例中从 `using var text` 到 `using var controller` 的代码替换成以下两行。异步 C# 方法中还可以调用 `await SwiftBindings.Greetings.Functions.GreetAsync("visionOS")`。

```csharp
using var view = SwiftBindings.Greetings.Greeting.CreateName("来自 SwiftUI 的问候");
using var controller = view.CreateHostingController();
```

`dotnet build` 会为当前 RID 编译 Swift 模块，提取公开声明，生成 C# 和静态库。`dotnet publish` 自动链接对应的库。添加 Swift 源文件的应用会为生成代码启用 `AllowUnsafeBlocks`。请在应用项目中声明 `VisionOSSwiftSource`，目前不支持从引用的类库传递 Swift 静态库。

- 输出在各 RID 的 `obj/.../visionos-swift/` 目录中。`SwiftBindings.g.cs` 给出实际的 C# 方法名。`swift-bound.json` 记录已提取符号的处理结果和跳过原因。私有或平台不可用的声明可能已被 Swift 工具过滤。
- 简单数值函数会核对真实导出符号并直接使用 `CallConvSwift`。字符串按长度传递 UTF-8，支持内嵌零字节。框架内部可能对字符串另有限制，例如实测 RealityKit 的实体名会在零字节处截断。
- 类和结构体由 Swift 保存。用 `using` 管理 C# 包装对象，按需读取和设置属性。支持可空字符串和同模块可空对象。同步 `@MainActor` 调用和视图托管须在主线程执行，可用 `UIKit.MainThread.InvokeAsync`。创建托管控制器时会传入视图的当前值。
- 字符串键的 Swift 字典对应 `IReadOnlyDictionary<string, T>`。值可以是字符串或生成器支持的同模块具体对象。输入按调用时的内容复制，空字典与 `null` 分开传递。Swift 认为等价的两个键会触发 `ArgumentException`。读取结果时，每个非字符串值的包装对象都需要单独释放。
- 常规 `throws` 转为 `InvalidOperationException`。生成器将支持的 `async`、`async throws` 映射为 `Task` 或 `Task<T>`。参数支持非空标量、字符串、UUID，同模块的对象、对象数组和上述字典。返回值支持标量、字符串、对象、对象数组、字典或无返回值。对象、对象数组和字典可为空。异步属性通过 `Get…Async()` 读取，例如 `await world.GetAllAnchorsAsync()`。通用异步方法仍不支持取消和类型化错误。
- 泛型、任意协议存在类型、闭包、集合和不透明返回值仍有限制。可在 Swift 内部实现复杂逻辑，公开一个支持的签名。识别到具体的 `SwiftUI.View` 后，生成器会在 Swift 侧实例化 `UIHostingController`，视图的 `body` 保留在 Swift 中。当前已接入基础 SwiftUI 应用和沉浸式宿主，复杂场景组合仍有限制。

### 验证与扩展

激活 SDK 后从源码仓库运行下列命令。测试会复制[多文件示例](../SwiftBindings/Program.cs)到临时目录，验证两种目标的链接、签名、增量生成和模拟器调用。前面的 UI 检查还会将[自定义视图](../Sample/ProbeView.swift)和 SwiftUI 文本加入真实窗口。

```sh
python3 ports/visionos/sdk/check-swift-bindings.py --device "$VISION_SIM"
python3 ports/visionos/sdk/check-scenes.py --device "$VISION_SIM"
python3 ports/visionos/swift/coverage.py
python3 ports/visionos/swift/symbols.py ARKit RealityFoundation RealityKit SwiftUICore SwiftUI Spatial --output artifacts/swift-index
```

[生成器](../swift/generate.py)使用 Xcode 公开符号图和最低部署版本。扩展平台清单时，按模块、类型和精确的 Swift 参数标签选取成员。重新构建工作负载会检查真机和模拟器的 C# 导入是否一致。平台绑定报告随工作负载放在 `tools/runtime/<rid>/swift-bound.json`。应用代码还可以参考下面的底层接口。

## Swift ABI 互操作

.NET 的 [Swift 调用约定](https://learn.microsoft.com/en-us/dotnet/standard/native-interop/abi-support#swift) 可以直接调用已知 ABI 的 Swift 符号。应用先用与 RID 匹配的 Swift 编译目标生成静态库，通过 `NativeReference` 链接，然后对 `__Internal` 使用 `DllImport` 和 `UnmanagedCallConv`。Swift 符号名必须与实际编译产物一致。请勿将任意 Swift 对象按普通 C 结构体读写。

[示例](../SwiftInterop/Program.cs) 使用 .NET 运行时仓库的 Swift 测试库，验证实例上下文、冻结结构体、间接返回、Swift 调用 C# 及 `throws` 的成功和错误路径。激活本地 SDK 后，在源码仓库根目录运行以下命令。省略 `--device` 可只检查双目标链接和签名。

```sh
python3 ports/visionos/sdk/check-swift.py --device "$VISION_SIM"
```

该测试针对已知的 Swift 类型布局。它没有处理任意泛型、自动引用计数、Swift 并发或 SwiftUI 视图的自动绑定。

## UIKit 应用代理

通过 `UIApplication.Main` 注册派生自 `UIApplicationDelegate` 的应用代理。启动时，带 `NSDictionary?` 的 `WillFinishLaunching` 和 `FinishedLaunching` 默认转发到原有的单参数方法。重写 `ConfigurationForConnecting` 可为新会话返回配置，返回 `null` 时沿用会话配置。启用安全状态恢复需要重写保存和恢复的两个判断方法，再通过 `NSCoder` 编解码状态。

注册通知的结果由 `DidRegisterForRemoteNotifications` 和 `DidFailToRegisterForRemoteNotifications` 接收。`DidReceiveRemoteNotificationAsync` 返回 `UIBackgroundFetchResult`，`HandleEventsForBackgroundURLSessionAsync` 返回 `Task`，`HandleWatchKitExtensionRequestAsync` 返回可空字典。任务结束后，SDK 在主线程调用原生完成回调。发生异常时记录错误，并分别回报失败、结束或空字典引用。仅当应用的 `Info.plist` 在 `UIBackgroundModes` 中包含 `remote-notification` 时，代理才向 UIKit 声明支持后台通知回调。应用仍需为实际使用的系统服务配置权限和签名。模拟器测试使用本地构造的通知、请求和 Intent。

## 公开 API 的覆盖范围

Objective-C 枚举的整数值分别由真机和模拟器目标的 Clang 读取，只有两端一致时才生成公共类型。命名的 NSString 类型映射为 C# 字符串。晚于最低部署版本的已绑定成员会在托管端检查系统版本，原生端也使用 Xcode 的可用性条件。调用方可用 `VisionOS.Platform.IsAtLeast` 做版本分支，当前系统不支持的接口会抛出 `PlatformNotSupportedException`。

`UIWindowSceneDelegate` 支持访问窗口、处理有效几何变化、选择方向、返回窗口控制样式、接收共享元数据和异步处理快捷操作。`PerformShortcutAsync` 返回的布尔值会通过主队列回复系统。应用自行决定如何处理 CloudKit 共享邀请，SDK 不会替应用接受共享。

用 `python3 ports/visionos/host_coverage.py` 检查[宿主重点类型清单](../host-api.json)。`artifacts/obj/apple/visionos-host/coverage.md` 汇总每个类型已接通和待绑定的成员，`coverage.json` 提供逐符号明细。该统计包含后续系统版本引入的声明。

[索引器](../bindings/surface.py) 通过 Clang 从本机公开头文件提取 Objective-C 符号。`python3 ports/visionos/bindings/surface.py` 可单独重新索引。修改[类型和方法清单](../bindings/types.json)以及[生成器](../bindings/generate.py)，再安装 SDK，会生成静态 C# 和 Objective-C ARC 桥，并在两个 SDK 上编译检查。

未限定类型的 Objective-C `id` 映射为 `NSObject?`。通过 `As<NSNumber>()`、`As<NSString>()` 等检查和读取已绑定类型，类型不符返回 `null`，成功时返回独立持有的包装对象。使用 `NSString.FromString` 可向这些接口传入原生字符串。传入 `ObjCSelector` 时请写完整的原生方法名并确保目标支持该签名，例如 `new ObjCSelector("addSubview:")`。

头文件中的可变参数不能直接映射为固定参数调用。`NSPredicate.PredicateWithFormat` 通过 Foundation 的参数数组实现。`NSAttributedString.LocalizedAttributedStringWithFormat` 系列四个已有重载只接受文字和转义的 `%%`，遇到占位符会抛出 `NotSupportedException`。这四项暂不计入完整绑定。

带元素类型的 `NSArray` 和 `NSSet` 会映射为 C# 数组快照。数组保留顺序，集合去重且不保证顺序。写入时数组元素不能为 `null`，允许为空的属性可用 `null` 清空。系统可能忽略部分设置，例如模拟器中的主屏幕快捷操作。

`UISceneSession.UserInfo`、`NSUserActivity.UserInfo` 等属性支持 `NSDictionary`。读取时按值类型使用 `GetString`、`GetNumber`、`GetData`、`GetDictionary` 或 `GetUrl`。没有对应键或类型不匹配时返回 `null`。`NSMutableDictionary.SetString` 和 `Set` 可写入内容，传入 `null` 会删除该键。键不能包含空字符。二进制数据可用 `NSData.FromBytes` 和 `ToArray()` 拷贝。

场景配置的 `SceneClass` 和 `DelegateClass` 使用 `Foundation.ObjCClass`。可通过 `ObjCClass.FromName("UIWindowScene")` 查找类，未找到时返回 `null`。弱引用属性返回的托管对象持有独立引用，应在使用后释放。

生成器从 SDK 读取基类，保留已有方法的 C# 名称。新方法拼接选择子的各段，例如 `UIView.ConvertRectToView` 和 `UIView.ConvertRectFromView`。只有显式列出的初始化方法生成带参构造函数。块回调、指针、可变参数和专用内存管理方法需要单独处理。部分类型只有属性和方法，缺少可直接调用的构造函数。

升级前可保存旧 pack 的 `bound.json`。生成新绑定后运行以下命令。省略 `--baseline` 可只生成报告。

```sh
python3 ports/visionos/bindings/coverage.py --baseline /path/to/previous/bound.json
```

报告位于 `artifacts/obj/apple/visionos-api/coverage.json`。它统计 Foundation、UIKit、Intents、CloudKit、QuartzCore 和 WebKit 中的 Objective-C 方法和属性，将最低部署版本和较新版本的绑定分开，并按类是否已纳入清单列出未生成的成员。明确声明且已投影的无参构造函数纳入统计。手写绑定、继承的默认构造函数、Swift 声明和其他框架不在 Objective-C 生成数量内。报告只检查符号增减，行为和 ABI 仍需运行测试。另有 `lifecycle.json` 记录 UIKit 代理方法的路由情况。Swift 框架由独立清单和生成器管理，详见[逐符号覆盖率检查](../swift/README.md)。运行时当前复用 iOS NativeAOT 包中除 CoreLib 之外的托管框架 IL，原生库面向 visionOS 单独构建。更多限制见[运行时指南](../README.md)。

## 立体窗口

要以立体窗口启动，在 C# 项目中将 `VisionOSAppHost` 设为 `SwiftUI`，将 `VisionOSDefaultSceneRole` 设为 `Volumetric`。也可以在发布时传入 `-p:VisionOSDefaultSceneRole=Volumetric`。这会写入启动角色，代码还需用 `VolumetricWindowStyle` 声明立体窗口。普通窗口无需设置该属性。自定义 Info.plist 已声明首选角色时，配置必须一致。

```csharp
using SwiftBindings.Spatial;
using SwiftBindings.SwiftUI;

using var text = Text.CreateVerbatim("Hello, volume");
using var options = new SceneConfiguration();
using var style = VolumetricWindowStyle.Volumetric;
using var volume = options.WindowStyle(style);
using var size = Size3D.CreateWidthHeightDepth(720, 540, 360);
using var sized = volume.DefaultSize(size);
return VisionApplication.Main(sized, text);
```

这里的尺寸以点为单位。SwiftUI 决定布局和实际显示比例。
