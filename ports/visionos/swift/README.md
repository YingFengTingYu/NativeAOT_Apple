# visionOS 公开 API 绑定进度

验收范围是应用宿主及其依赖。应用与场景生命周期、窗口、沉浸式空间、SwiftUI 视图托管、RealityKit 场景和 ARKit 会话是重点。为了让遗漏可见，Swift 报告按框架列出全部公开成员，包含宿主以外的 API。不能将全框架数字直接当作宿主覆盖率。未支持的签名保留在缺口清单中。

从仓库根目录执行以下命令。版本来自共享构建配置和当前 Xcode。

```sh
python3 ports/visionos/sdk/install.py
python3 ports/visionos/bindings/coverage.py
python3 ports/visionos/swift/coverage.py
```

- Objective-C 报告位于 `artifacts/obj/apple/visionos-api/coverage.json`，区分最低部署版本可用和后续版本引入的方法和属性，两个范围的未生成项均保留在 `notGenerated`。手工实现不自动计入。
- Swift 报告位于 `artifacts/obj/apple/visionos-swift/<rid>/coverage.json`。按 Swift 精确标识符去重，包含基础模块、跨模块扩展和覆盖模块中的方法、属性、构造器、枚举值、运算符和下标。暂不计入类型声明、别名、宏和编译器合成成员。已弃用和不可用项单独统计。新系统引入的 API 仍计入待办。
- [平台配置](platform.json) 的 `types` 按类型选择范围。生成器自动检查其中所有可用的公开成员和重载，`modifiers` 会把满足结果类型约束的 SwiftUI View 和 Scene 方法分别投影到 AnyView 与 SceneConfiguration。新增普通方法不再需要登记成员名。协议的具体实现、特殊生命周期及跨模块适配仍需配置。若 Swift 静态属性和工厂同名，`preferMethodNames` 指定优先保留工厂名的类型，此时属性增加 Default 前缀。
- `typeDiscovery` 控制依赖类型的发现范围。`referenced` 从已选类型与修饰器的非泛型签名中查找参数和返回类型，包含数组、可选值和必要的外层类型。只展开一层。`all` 对 Spatial 的全部公开具体值类型执行同样的生成和检查。两种模式都跳过未选的视图、开放泛型、不可用或弃用的类型，以及已有专门封装的类型。新增类型本身不增加已绑定成员数。
- 标量别名必须由本目标的公开符号图确认，例如 `Audio.Decibel` 和 `Entity.ID`。别名和它所在的类型一起解析，防止把不同类型的同名嵌套声明混用。
- 对符合 Swift 编解码协议签名的值类型，`EncodeJson()` 和 `DecodeJson(string)` 使用 Foundation 的 JSON 编解码器。覆盖报告中的 `codingCall` 沿编译器生成的协议实现追踪到实际调用目标，核对解码构造器及编码方法。此封装仅支持 JSON。
- 对符号图未显式标记但 swiftc 在重载解析后诊断为弃用的候选，自动去掉它的 Swift 和 C# 入口，在 `notGenerated` 中以 `compiler-deprecated` 保留原始诊断。对已发布的入口，覆盖率基线仍会阻止丢失或改名。遇到不支持的依赖类型、泛型约束和回调形状时，优先补充通用的签名转换和对应测试。
- 每个目标的 `swift-bound.json` 为自动生成的桥接方法、属性读取和写入分别记录 `imports.call`、`imports.get` 和 `imports.set`。每项包含托管 P/Invoke 方法名和该目标静态库中实际的 Swift 链接符号。手写适配器可能合并多个公开 API，单独记录为 `adapter`，不伪造自动生成的入口。
- Swift 平台生成阶段会先对包装函数运行 `swiftc -typecheck`，补充符号图缺失的 visionOS 引入版本。生成的 Swift 函数带有 `@available`，C# 使用同一版本生成 SupportedOSPlatform 并在调用前检查运行时版本。属性的读写方法分别检查引入版本，版本过低时抛出 `PlatformNotSupportedException`。报告中的 `requires` 给出完整属性的要求，若某个访问器可提前使用，则在对应的 `imports` 项单独记录其要求。值为 `null` 时可从最低部署版本使用。
- `notGenerated` 分别记录引入版本、可用状态和待绑定原因。实际生成失败的项目保留生成器的诊断。未选择的 Swift 声明按原始签名分类，协议成员单列，尚未编译的候选项仍算待绑定。只有双目标编译出的绑定才进入 `bound`。使用 `--require-complete` 可以要求所有被统计的 Swift 成员零缺口。普通检查也会阻止已有映射丢失或改名。验证通过后用 `--record` 更新基线并检查差异。
- 每批变更要验证生成结果、真机和模拟器链接及签名，并在可用的模拟器上执行行为测试。需要传感器、授权或硬件的路径单独标记。发布前运行离线工作负载和 WindEngine 回归。

### 音频与 Core Foundation 标量

生成器在两个目标上用 Swift 编译器验证参数与返回值的类型等价性。AVAudioFrameCount 使用 uint，AVAudioNodeBus 使用 nint，AVAudioFramePosition 使用 long，CFTypeID 使用 nuint。向 AVAudioPCMBuffer.FrameLength 或 AVAudioCompressedBuffer.PacketCount 写入超过容量的值会抛出 ArgumentOutOfRangeException。AVAudioTime 原生时间戳按 Float64 保存采样位置，绝对值超过 2⁵³ 时可能舍入。AUParameterEvent 的采样位置保留完整有符号整数。应用自定义 Swift 类型不套用平台别名表。

### UIKit 视图失效与延迟加载

在主线程使用 SwiftBindings.UIKit.InvalidatingView.Create，传入一至十个 Action<UIView>。将 View 加入视图层级，给 Value 赋 NSObject 或 null。UIKit 使用原生相等性比较，值变化时按顺序回调。InvalidatePair 可以单独触发两个操作。回调仅在本次调用期间进入托管代码，异常在返回后重新抛出。

ViewLoadingController.Create 在 viewDidLoad 时写入给定对象，CreateWithInitial 将对象交给属性包装器初始化。读取 Value 触发原生加载。这两种封装都拥有返回的 UIKit 宿主，使用完毕后释放封装。它们只支持上述对象类型和专用视图子类。

### 使用选项字典

`MTKTextureLoader.Option` 等以字符串为原始值的键使用 `IReadOnlyDictionary<string, SwiftAny>`。调用时把 macios 常量的值作为键，Swift 侧还原具体选项类型。异步调用会在挂起前取得字典快照。下例中的 `loader` 和 `data` 分别是 `SwiftBindings.MetalKit.MTKTextureLoader` 和 `Foundation.NSData`。

```csharp
using var key = MetalKit.MetalKitConstants.MTKTextureLoaderOptionGenerateMipmaps;
using var flag = Foundation.NSNumber.FromBoolean (true);
using var enabled = SwiftBindings.SwiftAny.FromObject (flag);
var options = new Dictionary<string, SwiftBindings.SwiftAny> { [key.ToString ()] = enabled };
using var texture = await loader.NewTextureAsync (data, options);
```

`[AnyHashable: Any]` 使用 `Foundation.NSDictionary`，可以保留数字键。传入无法桥接的键会抛出 `ArgumentException`。可选的字典参数允许传入 `null`。

### 跨框架传递对象数组

CoreML、MetalPerformanceShadersGraph 等框架直接接收 macios 对象数组。例如 `MLMultiArray.CreateShapeDataType` 的形状参数是 `Foundation.NSNumber[]`。输入的数组会被复制，非可选元素为 `null` 时会抛出 `ArgumentException`。可选数组保留 `null` 和空数组的区别，例如 `MPSGraph.Placeholder` 用 `null` 表示未指定维度。

### Swift 动态值和异构集合

`SwiftBindings.SwiftAny` 由 Swift 持有原始值，适用于 `Any`、`Any?`、`[Any]` 和 `[String: Any]`。用 `FromString`、`FromInt64` 或 `FromObject` 构造输入。读取时，`AsString()`、`AsInt64()` 和 `AsObject()` 在类型不能转换时返回 `null`。可选参数的 `null` 表示 Swift 的 `nil`。接收数组或字典后，需要逐个释放返回的 `SwiftAny`。对象可否作为某个 API 的有效输入仍由该 API 决定，例如 UserDefaults 只能保存支持的属性列表值。

```csharp
using var title = SwiftBindings.SwiftAny.FromString ("星图");
using var count = SwiftBindings.SwiftAny.FromInt64 (42);
using var entries = SwiftBindings.Foundation.NSArray.CreateArray (new [] { title, count });
using var value = entries.Object (1);
Console.WriteLine (value.AsInt64 ());
```

### MetalKit 与原生协议

`SwiftBindings.MetalKit.MTKView.CreateFrameDevice` 接收 `CoreGraphics.CGRect` 和可选的 `Metal.IMTLDevice`。设置设备或委托前检查原生协议，返回的对象通过 macios 静态注册器接管所有权。委托由视图弱引用，订阅期间需自行持有，结束时设置 `view.Delegate = null`。颜色使用 `SwiftBindings.Metal.MTLClearColor`，像素格式与纹理选项使用 macios 的 `Metal` 枚举。

MetalKit 双端声明按符号和签名核对。`currentMTL4RenderPassDescriptor` 只存在于真机 SDK，Swift 清单列出此差异。使用 macios 的 `MetalKit.MTKView.CurrentMtl4RenderPassDescriptor` 需要受支持的真机。

### 文本范围

Swift 的 `NSRange` 使用 macios 提供的 `Foundation.NSRange`。位置和长度按 UTF-16 代码单元计数。字符串搜索失败时可通过 `range.Location == nint.MaxValue` 判断。visionOS 26 起，`SwiftBindings.UIKit.UITextView.SelectedRanges` 可读写多个范围，数组在调用边界复制。可选范围有独立的存在标记。

### 跨框架使用媒体时间

`SwiftBindings.CoreMedia` 的 `CMTime`、`CMTimeRange`、`CMTimeMapping` 和 `CMTimebase` 可用于 AVFoundation、MediaPlayer、Speech 等框架。数值、时间刻度和 epoch 使用有符号的 64、32 和 64 位整数。可选结果保留 `null`，异步调用在挂起前获取参数值。下例在释放原始区间后仍可读取广告时段。

```csharp
using var start = CMTime.CreateValueTimescale (1, 3);
using var duration = CMTime.CreateSecondsPreferredTimescale (0.25, 600);
using var ad = MakeRange (start, duration);
using var snapshot = ad.TimeRange;

static SwiftBindings.MediaPlayer.MPAdTimeRange MakeRange (CMTime start, CMTime duration) {
    using var range = CMTimeRange.CreateStartDuration (start, duration);
    return SwiftBindings.MediaPlayer.MPAdTimeRange.Create (range);
}
```

### UIKit 环境变化

`SwiftBindings.UIKit.UIViewTraits`、`UIViewControllerTraits` 和 `UIWindowSceneTraits` 直接接收 macios 原生对象。注册和注销使用 bgen 生成的 `IUITraitChangeObservable` 方法，参数中的 `Class` 表示 trait 定义。处理函数接收触发变化的对象和旧的 trait 集合。也可以使用 `RegisterTraitAction` 或 `RegisterTraitTarget` 注册 Objective-C selector。

```csharp
using Traits = SwiftBindings.UIKit.UIViewTraits;
var style = new ObjCRuntime.Class ("UITraitUserInterfaceStyle");
using var token = Traits.RegisterForTraitChanges (view, [style],
    (sender, previous) => Console.WriteLine (previous.UserInterfaceStyle));
try {
    // 在主线程上观察 view 的变化。
} finally {
    Traits.UnregisterForTraitChanges (view, token);
}
```

### WebKit 脚本和文档

通过 `FromNative` 把 macios 视图交给 Swift 调用。两个包装器引用同一对象，分别释放。需要在主线程创建包装器和启动操作，等待任务时保持 UI 线程可用。以下示例假定 `nativeView` 已加载网页。

```csharp
using var view = SwiftBindings.WebKit.WKWebView.FromNative (nativeView);
using var world = SwiftBindings.WebKit.WKContentWorld.Page;
using var title = await view.EvaluateJavaScriptAsync ("document.title", null, world);
Console.WriteLine (title?.ToString ());
```

脚本参数使用字符串键的 `Foundation.NSDictionary`。WebKit 负责校验值的类型。结果通过 Foundation 桥接为可空的 `NSObject`，使用后需释放。带 `WithCompletionAsync` 后缀的方法调用 Swift 的完成回调重载，返回单次完成的任务。脚本和导出失败时任务抛出带原生错误描述的 `InvalidOperationException`。查找和 PDF 配置也可用 `FromNative` 传入，PDF 和网页归档返回 `NSData`。

### 框架全局常量

读取 `SwiftBindings.ImageIO.Functions.KCGImagePropertyPixelWidth` 等静态属性会调用对应的 SDK 入口。只读字符串和 `CFString` 都返回 C# 字符串。可写的全局变量保留在待审清单里。

Swift 的 Dispatch 覆盖层会把 `DISPATCH_TIME_NOW` 替换成获取当前时刻的方法。为保留原有哨兵值，生成器通过 SDK 的 `dispatch.h` 读取整数宏。Metal 的 `MTLAttributeStrideStatic` 和 `MTLBufferLayoutStrideDynamic` 在符号图中显示为 `Int`，但两个目标的头文件都将其定义为 `NSUIntegerMax`。C# 属性返回 `nuint`，并由生成的头文件检查宽度和值。仅出现在模拟器侧的 ARKit 全局声明不会进入共享程序集。

```csharp
using D = SwiftBindings.Dispatch.Functions;
Console.WriteLine (D.DISPATCH_TIME_NOW);     // 0
Console.WriteLine (D.DISPATCH_TIME_FOREVER); // ulong.MaxValue
```

音频和媒体常量保留 SDK 类型别名的符号位和宽度。例如 `SwiftBindings.CoreMIDI.Functions.KMIDIDeviceIDUMPGroup` 返回 `byte`，`SwiftBindings.CoreVideo.Functions.KCVReturnInvalidArgument` 返回 `int`。生成的 Swift 函数把 SDK 表达式直接返回给对应的标量类型，编译器会检查两者兼容。

Foundation 同时导出两个同名声明。`Functions.NSNotFound` 读取 Swift getter，`Functions.NSNotFoundNative` 从 Foundation 头文件读取 C 常量。两者单独生成并检查。

### Swift 集合参数与返回值

对于已支持元素类型的 `Set<T>`，C# 接口使用数组。传入时由 Swift 按元素的 `Hashable` 约定去重，返回顺序不固定。`Set<T>?` 的 `null` 和空数组分别表示未设置和空集合。返回值中持有原生对象的元素仍要逐一释放。

```csharp
using var button = SwiftBindings.UIKit.UIBarButtonItem.Create ();
button.PossibleTitles = ["雨", "rain", "雨"];
Console.WriteLine (button.PossibleTitles?.Length); // 2
button.PossibleTitles = [];
button.PossibleTitles = null;
```

### UIKit 数值运算和文本

`SwiftBindings.UIKit.UIWindowLevel`、`UIFontWeight`、`UIFontWidth` 和 `UILayoutPriority` 提供 `Add`、`Subtract`、`AddAssign` 和 `SubtractAssign`。前两个方法返回运算结果，后两个更新传入的第一个包装对象。布局优先级的标量为 `float`，其余三类使用 `double`，各自来自 Swift 公开的原始值初始化器。

```csharp
using var normal = SwiftBindings.UIKit.UIWindowLevel.Normal;
using var elevated = SwiftBindings.UIKit.UIWindowLevel.Add(normal, 1);
double offset = SwiftBindings.UIKit.UIWindowLevel.Subtract(elevated, normal);
```

Objective-C 导入的 `String!` 和 `[String]!` 分别公开为 `string?` 与 `string[]?`。为 `UITextView.Text` 赋 `null` 可清空文本，读回的值由 UIKit 决定。框架的 `CGVector` 参数与返回值使用 `CoreGraphics.CGVector`，按原生顺序传递 dx 和 dy。

### RealityKit 的公开子模块

从 `SwiftBindings.RealityKit` 访问低级渲染、网格变形、纹理采样、布料和着色器图 API。构建时核对两端 `RealityKit.swiftinterface` 的公开导出，再读取各子模块声明。报告用 `sourceModule` 保留来源，重复出现的 USR 在同一目标的 RealityKit 成员清单里只计一次。

```csharp
using var sort = SwiftBindings.RealityKit.LowLevelRendererSortConfiguration
    .CreateCameraPosition(new System.Numerics.Vector3(1, -2, 3));
sort.CameraPosition = System.Numerics.Vector3.Zero;
```

示例需要 visionOS 27。为保留原有 C# 名称，`LowLevelMesh.Part` 仍映射为 `LowLevelMeshPart`，渲染器的独立同名类映射为 `RendererLowLevelMeshPart`。当前句柄依赖值可复制且可逃逸，因此 `LowLevelRenderer.RenderState` 和 `LowLevelDeformation` 中的四个不可复制值类型仍需按作用域设计调用方式。描述符的构建与读写测试没有执行实际 GPU 渲染或布料模拟。

### 在 macios 和 Swift 之间传递 Foundation 对象

平台框架的 Swift 签名可以直接接收 macios 提供的 `NSCoder`、`NSUserActivity`、`NSPredicate` 和 `NSNumber`。Swift 的 `IndexPath`、`DateComponents` 和 `URLRequest` 按值转换为 `NSIndexPath`、`NSDateComponents` 和 `NSUrlRequest`。Foundation 自身已有的 Swift 值类型签名保持不变。

```csharp
using var activity = new Foundation.NSUserActivity("com.example.open");
using var configuration = SwiftBindings.UIKit.UIWindowSceneActivationConfiguration
    .CreateUserActivityOptionsPreview(activity, null, null);
using var returned = configuration.UserActivity;
Console.WriteLine(returned.ActivityType);
```

异步包装函数在启动 Swift 任务之前读取输入。返回的原生对象由 macios 接管，复用已有的托管包装。请在完成所有使用后释放对象。解码时传入与原编码格式匹配的解档器，`init(coder:)` 自身不会替应用验证归档来源。

### Swift actor 和默认参数

`ImmersiveMediaSupport.VenueDescriptor` 和 `PencilKit.PKStrokeRecognizer` 的实例操作通过 Swift 任务进入各自的 actor。即使原始声明是同步的，在 C# 跨隔离域读取时也要等待任务。生成器在启动任务前取得 Swift 值和对象的所有权。只读属性以 `Get…Async()` 公开，静态成员和显式 `nonisolated` 成员保留原有调用方式。需要跨 actor 写入属性的声明仍在缺口表中。

```csharp
using var venue = SwiftBindings.ImmersiveMediaSupport.VenueDescriptor.CreateDevice(null);
var cameras = await venue.GetCamerasAsync();
try {
    Console.WriteLine(cameras.Length);
} finally {
    foreach (var camera in cameras) camera.Dispose();
}
```

该示例需要 visionOS 26 或更新版本。也可以向 `CreateDevice` 传入 macios 的 `Metal.IMTLDevice`。visionOS 27 起，`SwiftBindings.PencilKit.PKStrokeRecognizer.Create()` 使用 SDK 默认的语言列表。该辅助方法不计作带任意语言参数的构造器绑定。异步返回可空字符串时，Swift 的 nil 映射为 C# 的 `null`。

AppIntents 的 `IntentCollectionSize.init(exactly:)` 和 `init(min:max:)` 要求编译期字面量。报告以 `compile-time-literal-required` 记录编译器诊断，并保留可实际传入数值的 `CreateIntegerLiteral` 重载。

### 通知名称和属性键

Swift 公开的 `Notification.Name` 和 `NSNotification.Name` 在 C# 中共用 `SwiftBindings.Foundation.NSNotificationName`。UIKit、AVFAudio 等模块返回同一类型，通知本体则使用 `SwiftBindings.Foundation.Notification`。用 `RawValue` 读取原生字符串，用 `CreateRawValue` 创建自定义名称。异常名和富文本属性键保留独立类型，防止混用。

```csharp
using var name = SwiftBindings.UIKit.UITextView.TextDidChangeNotification;
Console.WriteLine(name.RawValue);
using var key = SwiftBindings.Foundation.NSAttributedStringKey.CreateRawValue("editor.style");
```

在主线程读取 UIKit 通知名称。visionOS 26 起，`SwiftBindings.UIKit.UITextViewTextDidChangeMessage.Name` 也能读取对应的类型化消息名称。测试逐项对照 macios 从 SDK 导出的常量。该测试只验证了名称，未验证每条消息的投递和订阅。生成器单独审计继承自 RawRepresentable 的读取入口，覆盖率中只统计 SDK 声明。

选中的 Hashable 类型通过 `HashInto(SwiftBindings.SwiftHasher)` 调用 Swift 的 `hash(into:)`。Swift 持有 Hasher 的真实存储，C# 在同一个句柄上串行追加、读取和释放。`GetCurrentHash()` 对副本执行 finalize，可以继续追加其他框架的值。哈希只用于当前进程，不能持久化。其他 inout 参数仍按各自的可变性和生命周期单独处理。

SwiftUI 的 AnyView 修饰符支持返回 `some View` 和带 `AccessibilityAttachmentModifier` 的视图。对已选的无参数和 Bool 回调，Swift 闭包共同持有一个托管委托句柄。Swift 最后一个副本释放时归还句柄，临时 AnyView 可以先行释放。可选的 onAppear、onDisappear 接受 null。尚未支持的回调签名继续单独列为缺口。

嵌套类型在 Swift 一侧保留完整名称，C# 类型名按外层到内层拼接。例如 `HandSkeleton.JointName` 映射为 `HandSkeletonJointName`，`HandSkeleton.Joint` 映射为 `HandSkeletonJoint`。生成器拒绝拼接后重名的类型和未指定泛型实参的父类型。可空值、数组和异步返回值采用同一映射。可执行 `python3 ports/visionos/swift/test_projection.py` 测试命名与版本规则。应用内的三级嵌套类型、异步数组、值复制及释放由 `sdk/check-swift-bindings.py` 检查。

ARKit 会话的 `Events.makeAsyncIterator()` 和 `Events.Iterator.next()` 通过公开的 `ARKitSession.GetEvents()` 投影，使用返回的 `IAsyncEnumerable<Event>` 创建枚举器并调用 `MoveNextAsync()`。私有的原生等待辅助函数不属于公开 API。

ARKit 的平面方向、重建模式、会话授权类型、授权状态和错误码均可通过 Swift 原生值包装器读取说明、比较、计算哈希。PlaneDetectionProvider.Alignments 和 SceneReconstructionProvider.Modes 返回的数组各元素独立持有 Swift 值，调用者应释放它们。会话和提供器构造所用的 C# 枚举与标志位保持可用。覆盖率使用 12 个枚举项的直接 Swift 入口，每个符号只统计一次。

ARKit 提供器返回的只读 `some AsyncSequence<Element, Never>` 映射为 `ProviderUpdates<T>`，支持 `await foreach`、`WithCancellation` 和独立释放。包括世界锚点共享状态、共享坐标空间事件和视觉保真度数据。下例的 `provider` 是已加入 ARKit 会话的 `WorldTrackingProvider`，`token` 控制取消。

```csharp
if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26))
{
    using var updates = provider.WorldAnchorSharingAvailability;
    await foreach (var value in updates.WithCancellation(token))
    {
        using (value) Console.WriteLine(value.Description);
    }
}
```

如果 `CameraFrameUpdates(format)` 返回非空对象，也可以直接异步枚举。每一项是独立持有的 `CameraFrame`，用完后释放。实际帧依赖受支持的设备、格式和授权。模拟器没有报告可用格式时，只能检查链接与 Swift 编译器的调用记录。

从 visionOS 26.0 起，可以用 `CameraFrameSample.Buffer` 读取相机帧，也可以通过 `CameraRegionAnchor.PixelBuffer` 读取指定区域。后者可能为空。返回的 `CVReadOnlyPixelBuffer` 独立持有 Swift 对象，使用后要释放。真实相机帧仍需要受支持的设备和相应授权。

`GetPlane` 返回平面宽高和原生行跨度，打包格式按单平面处理。`CopyRows` 在 Core Video 读锁内复制每行指定的字节数，目标行之间没有额外填充。字节数取决于像素格式。下例只处理 NV12 的亮度平面，每个像素取一个字节。模拟数据来自 `CreateNv12`，在帧回调中可将 `sample.Buffer` 或非空的 `anchor.PixelBuffer` 交给同一个方法。

<!-- visionos-guide CameraPixelsGuide -->
```csharp
using SwiftBindings.CoreVideo;
using SwiftBindings.ARKit;
using System.Runtime.Versioning;

if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26))
{
    byte[] nv12 = [16, 64, 128, 235, 128, 128];
    using var buffer = CVReadOnlyPixelBuffer.CreateNv12(2, 2, nv12);
    Console.WriteLine(string.Join(", ", CameraPixels.Luma(buffer)));
}

[SupportedOSPlatform("visionos26.0")]
static class CameraPixels
{
    public static byte[] Luma(CVReadOnlyPixelBuffer image)
    {
        // Core Video NV12 formats '420v' and '420f'.
        if (image.PixelFormat is not (0x34323076u or 0x34323066u))
            throw new NotSupportedException("This example expects NV12.");
        var plane = image.GetPlane(0);
        var pixels = new byte[checked(plane.Width * plane.Height)];
        image.CopyRows(0, plane.Width, pixels);
        return pixels;
    }

    public static byte[] FromSample(CameraFrameSample sample)
    {
        using var image = sample.Buffer;
        return Luma(image);
    }

    public static byte[]? FromRegion(CameraRegionAnchor anchor)
    {
        using var image = anchor.PixelBuffer;
        return image == null ? null : Luma(image);
    }
}
```

### 用图像和控制器作为 ARKit 输入

macios 工作负载提供两个 `ReferenceImage.Create` 重载，接收 `CGImage` 或 `CVPixelBuffer`。物理尺寸以米为单位，方向默认为 `Up`。下面的例子画出两块色块，创建参考图后释放原始输入，再读取尺寸。实际追踪应选用细节丰富、比例与实物相符的图像。

<!-- visionos-guide TrackingGuide -->
```csharp
using CoreGraphics;
using CoreVideo;
using GameController;
using ImageIO;
using SwiftBindings.ARKit;
using System.Runtime.Versioning;

using var space = CGColorSpace.CreateDeviceRGB();
using var bitmap = new CGBitmapContext(0, 64, 48, 8, 64 * 4, space,
    CGImageAlphaInfo.PremultipliedLast);
bitmap.SetFillColor(1, 1, 1, 1);
bitmap.FillRect(new CGRect(0, 0, 64, 48));
bitmap.SetFillColor(0, 0, 0, 1);
bitmap.FillRect(new CGRect(0, 0, 24, 24));
using var cg = bitmap.ToImage() ?? throw new InvalidOperationException();
using var image = ReferenceImage.Create(cg, new CGSize(0.32, 0.24));
cg.Dispose();
image.Name = "Marker";
Console.WriteLine($"{image.Name} {image.PhysicalSize}");

static class Tracking
{
    public static ReferenceImage FromBuffer(CVPixelBuffer pixels, CGSize meters,
        CGImagePropertyOrientation orientation) => ReferenceImage.Create(pixels, meters, orientation);

    [SupportedOSPlatform("visionos26.0")]
    public static async Task<Accessory> LoadAsync(IGCDevice device)
    {
        if (!AccessoryTrackingProvider.IsSupported)
            throw new PlatformNotSupportedException();
        using var source = AccessorySource.Device(device);
        Console.WriteLine(source.Description);
        return await Accessory.CreateDeviceAsync(device);
    }
}
```

从 visionOS 26.0 起，可将支持配件追踪的真实控制器传给 `Tracking.LoadAsync`。调用方负责释放返回的 `Accessory`。Swift 在启动任务前持有设备对象，失败会通过 `Task` 传递到 C#。模拟器可验证来源构造和不支持追踪时的错误返回，无法确认实体配件定位。双目标报告的 `trackingCall` 指向编译器实际选择的构造函数或枚举分支。

12 个 ARKit 提供器的 `AnchorUpdates` 返回 `AnchorUpdateSequence<T>`。CameraRegionProvider 通过 `AnchorUpdates(Guid)` 指定区域。每次枚举都会创建自己的 Swift 迭代器，同一个迭代器只允许一个挂起的读取。取消令牌或释放迭代器时，会取消 Swift Task 并等它归还回调句柄。释放序列不影响已创建的迭代器。每条更新独立持有锚点，读取后应释放。

```csharp
using var updates = world.AnchorUpdates;
await foreach (var update in updates.WithCancellation(token))
{
    using (update)
        Console.WriteLine($"{update.Event} {update.Timestamp} {update.Anchor.Id}");
}
```

在模拟器上可用未启动追踪的 WorldTrackingProvider 验证取消等待。真实锚点的新增、更新、移除与时间戳需要在已授权且正在运行的会话上验证。

## 文本与本地化

`Text.Create("WindowTitle")` 使用 Swift 的 StringProtocol 重载，按普通字符串显示。若要读取应用资源表，用 `new LocalizedStringResource("WindowTitle", "SceneTitles", "en")`，并把结果传给 `Text.Create`、`NavigationTitle` 或其他接受资源的重载。省略表名或区域标识时由 Foundation 选择默认值。用 `Key` 读取键名，`Resolve()` 获取当前译文。视图持有独立的 Swift 值，用完资源包装器即可释放。`AccessibilityInputLabels(string[])` 保留顺序和重复项，拒绝空引用元素。

## 空间操作手势

visionOS 26 起，`AnyView.Manipulable` 可以由 SwiftUI 维护变换，也可以接入 `AffineTransform3DBinding`。需要单独观察手势状态时，在 `AnyView.ManipulationGesture` 传入 `ManipulableGestureStateBinding`。两种绑定的 `Value` 都返回独立快照，读取后请释放。手势状态以是否活跃和当前变换判断变化。下面的代码在主线程安装操作视图。

```csharp
using var space = LocalCoordinateSpace.Create();
using var operations = ManipulableOperationSet.All;
using var inertia = ManipulableInertia.Low;
using var identity = SwiftBindings.Spatial.AffineTransform3D.Identity;
using var transform = new AffineTransform3DBinding(identity);
using var interactive = view.Manipulable(transform, space, operations, inertia, onChanged: input =>
{
    using var value = input.Value;
    Console.WriteLine($"{input.Stage} at {value?.Timestamp}");
});
host.RootView = interactive;
```

事件对象只在回调期间有效。`Stage` 可区分活跃、结束、失败和未知状态。`Value` 可以为空，非空时可读取交互点、边界、可选变换和输入设备。取出的数据对象和设备数组中的每个设备均需单独释放。模拟器测试检查三种修饰器的挂载、绑定读写、去重和卸载后的回调回收。真实手指捏合和设备姿态需要另行验证。

## SwiftUI 阶段动画和关键帧

`MotionSequence` 复制至少两帧。每帧指定进入该帧的秒数、透明度、缩放、以点为单位的水平和垂直位移，以及以度为单位的旋转。所有值都必须有限，时间为正数，透明度在 0 到 1 之间。以下示例在主线程给现有的 `UIHostingController host` 安装动画。

```csharp
using var title = Text.CreateVerbatim("Ocean");
using var view = title.AsAnyView();
using var motion = new MotionSequence(
    new MotionFrame(0.2),
    new MotionFrame(0.4, Opacity: 0.7, Scale: 1.25, Y: -16, Degrees: 10),
    new MotionFrame(0.3));
using var animated = view.KeyframeAnimator(motion);
host.RootView = animated;
```

`KeyframeAnimator(motion, repeating: true)` 以首帧为初值，对后续帧使用五条线性轨道。`PhaseAnimator(motion)` 循环切换阶段，使用目标帧的时长。两者都有接受 `BoolBinding` 的重载，挂载后改变绑定值触发。SwiftUI 在原生侧生成内容。`motion.Latest` 只记录内容构造器最近一次求值，首次求值前为空。阶段动画报告目标值，关键帧动画报告插值。同一序列挂载多次时，记录由各个视图共享。

visionOS 2.0 起，`view.MatchedTransitionSource(id, scope, background, shadow, cornerRadius, shadowRadius, shadowX, shadowY)` 在现有命名空间中配置转场源，使用 SwiftUI 的背景色、圆角矩形裁剪和阴影。使用相同的标识和命名空间关联目标。

## SF Symbols 动画和转场

引入 `SwiftBindings.Symbols` 和 `SwiftBindings.SwiftUI`。持续效果接受 `bool isActive`，离散效果接受 `nint value`。SwiftUI 比较同一位置上前后两次提供的值，值变化时触发离散效果。

```csharp
using var image = Image.CreateSystemName("heart.fill");
using var view = image.AsAnyView();
using var pulse = PulseSymbolEffect.Pulse;
using var speed = SymbolEffectOptions.CreateSpeed(1.25);
using var active = view.SymbolEffect(pulse, isActive: true, options: speed);
using var bounce = BounceSymbolEffect.Bounce;
using var changed = active.SymbolEffect(bounce, value: 42);
```

省略 `options` 时传入 Swift 的默认配置。用 `SymbolEffectTransition.CreateSymbolEffect` 创建视图转场，用 `ContentTransition.CreateSymbolEffect` 创建内容转场。效果的四种适用范围分别对应四个 C# 接口，生成器用当前 SDK 的协议关系和 Swift 6 编译检查确定每种用法的最低系统版本。例如，visionOS 1 支持离散的 `BounceSymbolEffect`，作为持续效果使用时需要 visionOS 2。已释放的效果或选项不能再次传给修饰符。

### 富文本格式与逐行绘制

以下代码需要在主线程运行。使用 `KerningRange` 限制已设置的字距，未设置字距的文本仍由字体决定间距。`Constrain` 通过同一个 Swift 约束对单个字距进行求值，方便检查上下限。

```csharp
using var text = Text.CreateVerbatim("North\n海洋\nSouth");
using var view = text.AsAnyView();
if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26))
{
    var range = new KerningRange(-1.25, 3);
    using var constrained = view.AttributedTextFormattingDefinition(range);
    using var byType = view.AttributedTextFormattingScope(TextAttributeScope.SwiftUI);
    using var byPath = view.AttributedTextFormattingPath(TextAttributeScope.Foundation);
}
if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2))
{
    using var renderer = new TextLineRenderer(new TextLineStyle(1), new TextLineStyle(0.6, 4, 0));
    using var lines = view.TextRenderer(renderer);
    host.RootView = lines;
}
```

`AttributedTextFormattingScope` 传入属性作用域类型，`AttributedTextFormattingPath` 传入键路径。两者都可选择 Foundation、SwiftUI 或 UIKit。`AttributedTextFormattingDefinition` 当前特化为字距约束。三个入口在 Swift 端分别调用对应的系统重载。

`TextLineRenderer` 按顺序重复使用每行样式。每个样式依次指定透明度、水平偏移和垂直偏移，偏移以点为单位，不修改布局尺寸。Swift 在绘制线程中使用复制的样式，释放 C# 渲染器后视图仍能绘制。需要读取 `DrawCount` 和 `LastLineCount` 时，请保留渲染器到首帧之后。

## SwiftUI 协议参数

`viewProtocols` 选择可传给 SwiftUI 的协议。生成器读取当前 SDK 中公开、无条件的遵循关系，按精确的 Self 类型匹配协议扩展中的静态工厂。C# 接口只接受 SDK 提供的原生实例。将它们传给修饰符后，可以释放参数，SwiftUI 会保留结果需要的值。多个约束相近的重载通过 `BackgroundInsettable`、`ContainerShapeRounded` 等名称区分。

```csharp
using var text = Text.CreateVerbatim("SwiftUI");
using var view = text.AsAnyView();
using IListStyle list = PlainListStyle.Create();
using var styled = view.ListStyle(list);
using var circle = Circle.Create();
using var fill = FillStyle.CreateEoFillAntialiased(false, true);
using var clipped = styled.ClipShape(circle, fill);
using var space = LocalCoordinateSpace.Create();
using var tapped = clipped.OnTapGesture(1, space, p => Console.WriteLine($"{p.X}, {p.Y}"));
using var host = new UIHostingController(tapped);
```

坐标回调接收复制出的 `CoreGraphics.CGPoint`。若同时导入 System.IO 和 SwiftBindings.SwiftUI，可用 `using Path = System.IO.Path;` 区分文件路径和 SwiftUI 图形。关联类型、额外泛型约束以及没有具体实现的协议签名仍在缺口清单中。

## 布局与键盘回调

`AlignmentGuide` 的委托会在 SwiftUI 计算对齐位置时收到 `ViewDimensions` 或 `ViewDimensions3D`。只测量宿主的理想尺寸可能不会触发布局。需要在回调里读取宽、高或深度，返回对齐坐标。SwiftUI 可以在非主线程计算布局，避免在这里操作 UIKit。下例同时注册了键盘事件。

```csharp
using var label = Text.CreateVerbatim("Open");
using var view = label.AsAnyView();
using var center = HorizontalAlignment.Center;
using var aligned = view.AlignmentGuide(center, size => size.Width * 0.5);
using var enter = KeyEquivalent.Return;
using var phases = KeyPressPhases.Down;
using var keyed = aligned.OnKeyPress(enter, phases, key => {
    Console.WriteLine(key.Characters);
    return KeyPressResult.Handled;
});
```

回调收到的尺寸、坐标轴和按键对象只在调用期间有效。请复制需要保存的数值和字符串。键盘事件要求视图获得焦点，返回 `KeyPressResult.Ignored` 可继续交给其他处理程序。传给修饰符的呈现高度和按键集合使用 C# 数组表示，Swift 根据元素的原生相等性去重。

字符集重载使用 macios 的 `Foundation.NSCharacterSet`。例如，`FocusGuide` 只观察数字键，返回 `Ignored` 让系统继续处理。这里的字符集用于匹配按键事件。粘贴、输入法和自动化测试的文本写入都可能绕过按键事件，输入校验应检查绑定中的最终文本。模拟器上，XCUITest 的 `typeText` 让 C# 与原生 Swift 对照应用的文本都变成了 `123`，两边的按键回调均未触发。实体键盘的按键投递仍待验证。

## 小组件容器背景

从 visionOS 26 起，WidgetKit 向 SwiftUI 的 `ContainerBackgroundPlacement` 提供 `Widget`。可为内容选择样式或独立构建背景视图。下面的两个结果各自使用一个重载。

```csharp
if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26))
{
    using var placement = ContainerBackgroundPlacement.Widget;
    using var title = Text.CreateVerbatim("Today");
    using var content = title.AsAnyView();
    using var blue = Color.Blue;
    using var style = AnyShapeStyle.Create(blue);
    using var styled = content.ContainerBackground(style, placement);
    using var center = Alignment.Center;
    using var built = content.ContainerBackground(placement, center, () => Color.Indigo);
}
```

`Widget` 由 WidgetKit 的公开扩展声明生成，使用单独的可用性检查。缺少该声明或存在同名候选时生成器会报错。应用窗口里的 `UIHostingController` 已验证布局、回调异常和释放。小组件背景的可见效果需要 WidgetKit 扩展宿主，当前应用模板不会创建这种扩展。

## SwiftUI 内容构建器

当 SwiftUI 修饰符的 `@ContentBuilder` 同步返回符合 View 的内容且闭包不逃逸时，C# 接受 `Func<View>`。Swift 在需要内容时调用工厂，每次调用都应返回新创建的视图。SDK 复制其值后立即释放工厂返回的 C# 包装对象。要复用已有视图，请在工厂中返回 `existing.AsAnyView()`。工厂返回 null 会引发 InvalidOperationException，工厂抛出的异常会在调用返回到 C# 后重新抛出。工厂内创建的 onAppear 等回调仍由结果视图持有。

```csharp
using var title = Text.CreateVerbatim("Inbox");
using var content = title.AsAnyView();
using var center = Alignment.Center;
using var panel = content.Frame(320, 160, center);
using var corner = Alignment.TopTrailing;
using var overlay = panel.Overlay(corner, () => Text.CreateVerbatim("3"));
using var host = new UIHostingController(overlay);
```

两个构建器的 contextMenu 允许菜单和预览分别返回内容。需要选择数据或异步结果的泛型重载另行跟踪。属性和方法的系统版本要求按每个 Swift 精确符号生成。

## 滚动、布局与视觉效果

`ForEach.Create` 复制字符串 ID，并按 Swift 的字符串相等规则拒绝重复值。行构建器在 SwiftUI 需要时调用，返回的视图由桥接层接管。可以把结果交给 `VStack.Create` 和 `ScrollView.Create`。用 `ScrollTargetLayout(true)` 标记容器，使用 `OnScrollTargetVisibilityChange` 得到达到可见比例的 ID 快照。

在支持 `ScrollPosition` 的系统中，`ScrollPositionBinding` 可以控制位置。下面的示例按字符串 ID 标识行。读取 `Value` 会得到独立副本。在主线程调用 `next.ScrollTo(id, null)` 后，写回 `position.Value = next` 才会滚动。读回目标 ID 用 `GetTextViewID()`，空字符串与没有目标是两种状态。二维位置用 `Point` 读取，单轴位置用 `X` 或 `Y` 读取。可用版本由平台程序集的标注给出。

<!-- visionos-guide ScrollGuide -->
```csharp
using SwiftBindings.SwiftUI;

string[] names = ["海松", "青瓷", "碧波", "晴空", "群青", "鸢尾", "紫藤", "木槿", "绯红", "朱砂", "琥珀", "金茶"];
using var rows = ForEach.Create(names, name =>
{
    int index = Array.IndexOf(names, name);
    using var title = Text.CreateVerbatim($"{index + 1:D2}    {name}");
    using var font = Font.Title2;
    using var styled = title.Font(font);
    using var view = styled.AsAnyView();
    using var align = Alignment.Leading;
    using var frame = view.Frame(384, 44, align);
    using var padded = frame.Padding(18);
    using var color = Color.CreateHueSaturationBrightnessOpacity((0.44 + index * 0.059) % 1, 0.73, 0.55, 0.94);
    using var paint = AnyShapeStyle.Create(color);
    using var style = RoundedCornerStyle.Continuous;
    using var shape = RoundedRectangle.CreateCornerRadiusStyle(22, style);
    using var fill = FillStyle.CreateEoFillAntialiased(false, true);
    using var card = padded.Background(paint, shape, fill);
    using var config = ScrollTransitionConfiguration.Interactive;
    using var animated = card.ScrollTransition(config, null, phase =>
    {
        double scale = 1 - Math.Abs(phase.Value) * 0.15;
        return new(Opacity: scale, ScaleX: scale, ScaleY: scale, RotationDegrees: phase.Value * 3);
    });
    return animated.Id(name);
});
using var center = HorizontalAlignment.Center;
using var column = VStack.Create(center, 12, rows);
using var targets = column.ScrollTargetLayout(true);
using var axis = AxisSet.Vertical;
using var scroll = ScrollView.Create(axis, targets);
using var initial = OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2)
    ? ScrollPosition.CreateIdAnchor(names[0], null) : null;
using var position = OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2)
    ? new ScrollPositionBinding(initial!) : null;
using var tracked = OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2)
    ? scroll.ScrollPosition(position!, null) : scroll.AsAnyView();
using var observed = OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2)
    ? tracked.OnScrollTargetVisibilityChange(0.5, ids => Console.WriteLine("Visible IDs " + string.Join(" · ", ids)))
    : tracked.AsAnyView();
using var titleView = observed.NavigationTitle("色谱");
using var navigation = NavigationStack.Create(titleView);
using var defaults = new SceneConfiguration();
using var window = defaults.DefaultSize(520, 600);
return VisionApplication.Main(window, navigation);
```

`VisualEffect`、`VisualEffect3D` 和两种 `ScrollTransition` 的回调都返回 `VisualEffectValues`。效果依次应用平面缩放、旋转（度）、平移（点）、深度偏移（点）和透明度。用 `new VisualEffectValues()` 返回恒等效果。`HoverEffect` 的内容回调接收激活状态和几何信息，返回不含深度偏移的 `HoverEffectValues`。这些重载支持上述数值组合，不接受任意 Swift 效果类型。

几何代理和滚动阶段仅在回调中有效。需要保留的信息请复制数值。效果回调可能并发执行，避免直接修改 UIKit 或依赖主线程。回调抛出异常或返回非有限值时，桥接层向标准错误报告错误，并保留恒等效果。

## 标签页定制

`TabViewCustomizationBinding` 和 `PresentationDetentBinding` 采用同样的副本和写回规则。传给 `TabViewCustomization(null)` 会向 SwiftUI 传递空绑定。以下代码在支持标签页下标的系统上隐藏指定侧栏项。用 `GetSection` 和 `SetSection` 可读写分区。要保存用户设置，可使用 `EncodeJson()` 和 `TabViewCustomization.DecodeJson(json)`。

```csharp
using var defaults = TabViewCustomization.Create();
using var state = new TabViewCustomizationBinding(defaults, () => Console.WriteLine("Tabs changed"));
using var update = state.Value;
using var tab = update.GetTab("archive");
using var hidden = Visibility.Hidden;
tab.SidebarVisibility = hidden;
update.SetTab("archive", tab);
state.Value = update;
using var configured = view.TabViewCustomization(state);
```

## 编辑模式和工具栏标签

在主线程使用 `EnvironmentValues.EditMode`。读取非空值会得到一个能继续写回 SwiftUI 的绑定。每个 C# 包装对象可以独立释放。将环境属性设为 `null` 会清除这一项，先前取出的绑定仍然有效。若只需要当前编辑状态，用 `Value` 读取独立副本。

```csharp
using var environment = EnvironmentValues.Create();
using var inactive = EditMode.Inactive;
using var active = EditMode.Active;
using var source = new EditModeBinding(inactive, () => Console.WriteLine("Edit mode changed"));
environment.EditMode = source;
using var binding = environment.EditMode ?? throw new InvalidOperationException();
binding.Value = active;
using var current = source.Value;
Console.WriteLine(current.IsEditing);
using var setting = environment.CaptureEditMode();
using var configured = view.Environment(setting);
```

`SceneConfiguration.WindowToolbarLabelStyle` 支持固定值和 `ToolbarLabelStyleBinding` 两种重载。visionOS 当前公开的样式是 `ToolbarLabelStyle.Automatic`。在本机 SDK 中，`titleAndIcon`、`iconOnly` 和 `titleOnly` 均不可用。

## 工具栏和尺寸范围

`Toolbar`、`ToolbarBackground`、`ToolbarColorScheme` 等修饰符接受 `params ToolbarPlacement[]`。可以省略位置，或将多个位置同时传给 SwiftUI。参数个数上限取自该目标 SDK 的公开位置数量，当前为五个。超过上限会抛出 `ArgumentOutOfRangeException`。生成器为每种参数个数生成一次对应的 Swift 调用，并用编译器生成的 SIL 核对重载。

在导航栈内使用 `Toolbar(ToolbarItemPlacement, AnyView)` 添加一个工具项。需要保留自定义布局时，使用附带工具栏 ID 和工具项 ID 的重载。`ContentToolbar` 可为特定区域设置一个工具项。场景配置支持用 `Commands` 添加一个菜单，用 `CommandsReplaced` 替换已有菜单。这些重载会在 Swift 中构造单个 ToolbarItem 或 CommandMenu，菜单是否可见由系统环境决定。

`Button.Create` 直接显示字符串。`CreateLocalized` 和 `CreateResource` 分别接收本地化键和资源。按钮由 SwiftUI 持有时，绑定会保持 C# 操作的引用，直到最后一个持有该按钮的视图或场景释放。按钮操作在主线程执行。

需要自定义标签时，使用 `ViewFactory.CreateButton(action, label)`。标为 `Func<View>` 的内容闭包应在每次调用时创建一个新视图。桥接层会在 SwiftUI 取得该视图后释放临时的 C# 包装。请在主线程调用这些工厂。下例的按钮也可以写成 `Button.Create("Archive", () => Console.WriteLine("Archive requested"))`。

`ButtonStyle` 可接收 C# 回调。SwiftUI 会在需要时重新计算标签，回调可以读取配置的 `IsPressed`、`Role` 和 `Label`。配置仅在本次回调中有效。读取的标签与角色各自有独立的 Swift 句柄。

`Modifier(content => ...)` 使用 SwiftUI 的 ViewModifier 实现，系统可多次调用它。带内容构建器的 `Animation`、`Transaction` 和 `AccessibilityLabel` 重载在构造期间同步接收占位视图。回调可以对它继续应用修饰符，也可以原样返回。占位视图只在回调中有效。同步构建失败时会把原异常传回 C#。事务编辑会在内容更新时执行，初次显示不一定触发。

<!-- visionos-guide ToolbarGuide -->
```csharp
using SwiftBindings.SwiftUI;

using var title = Text.CreateVerbatim("Reading");
using var view = title.AsAnyView();
using var nav = ToolbarPlacement.NavigationBar;
using var tabs = ToolbarPlacement.TabBar;
using var shown = Visibility.Visible;
using var button = ViewFactory.CreateButton(
    role: null,
    () => Console.WriteLine("Archive requested"),
    () => Text.CreateVerbatim("Archive"));
using var action = button.ButtonStyle(config =>
{
    using var label = config.Label;
    using var content = label.AsAnyView();
    Console.WriteLine($"Archive pressed={config.IsPressed}");
    return content.Opacity(config.IsPressed ? 0.55 : 1);
});
using var position = ToolbarItemPlacement.PrimaryAction;
using var item = view.Toolbar(position, action);
using var bar = item.Toolbar(shown, nav, tabs);
using var defaults = new SceneConfiguration();
using var menu = defaults.Commands("Reading", action);
using var color = Color.Indigo;
using var style = AnyShapeStyle.Create(color);
using var tinted = bar.ToolbarBackground(style, nav);
using var small = DynamicTypeSize.Small;
using var large = DynamicTypeSize.Accessibility2;
using var range = tinted.DynamicTypeSize(small, large);
if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26))
{
    using var regular = ControlSize.Regular;
    using var maximum = ControlSize.Large;
    using var sized = range.ControlSize(regular, maximum);
    using var navigation = NavigationStack.Create(sized);
    return VisionApplication.Main(menu, navigation);
}
using var stack = NavigationStack.Create(range);
return VisionApplication.Main(menu, stack);
```

尺寸范围包含两个端点。SwiftUI 根据继承的环境值和范围确定实际尺寸。两个端点相同时可固定尺寸，上限小于下限会在进入 Swift 范围构造前抛出异常。工具栏是否显示取决于视图所在的导航或标签容器。需要 visionOS 2 的 `ToolbarVisibility`、`ToolbarBackgroundVisibility` 和 visionOS 27 的三个 `ToolbarMinimization` 方法都带有版本检查。

## 双向绑定控件

`ViewFactory.CreateToggle` 和 `CreateDisclosureGroup` 接收 `BoolBinding`。`CreateTextField`、`CreateSecureField` 和 `CreateTextEditor` 接收 `StringBinding`。本版的 `CreatePicker` 只支持用字符串作为选择值。保留绑定直到视图退出，并在主线程读写 `Value`。下面的开关每次切换会向 C# 返回新值。

进度视图可用 `ViewFactory.CreateProgressView(25, 100)` 表示已完成四分之一。传入 `null` 作为第一个参数可切换到不确定进度。Swift 的浮点泛型在这个工厂里使用 `Double`。倒计时重载接受两个 `DateTimeOffset` 和一个 `bool`，结束时刻早于开始时刻会抛出 `ArgumentOutOfRangeException`。分享文本可使用 `ViewFactory.CreateShareLinkWithItem("分享", "25%", subject: null, message: null)`。是否展示系统分享面板仍由用户操作决定。

<!-- visionos-guide ToggleGuide -->
```csharp
using SwiftBindings.SwiftUI;

using var details = new BoolBinding(false, value => Console.WriteLine($"Show details={value}"));
using var toggle = ViewFactory.CreateToggle("Show details", details);
return VisionApplication.Main(toggle);
```

## 环境变换与偏好值

环境值从外层传给内层。可以用 `EnvironmentTransform.ForLineLimit` 读取继承的行数限制并返回新值。生成器按可读写的环境键提供类型匹配的回调。设置和变换都可用于视图或 `SceneConfiguration`。下面先构造变换，再在外层提供初始值，因此收到的 4 会变为 6。SwiftUI 可能多次求值，回调应当保持同步并避免副作用。

偏好值从子视图传向父视图。当前绑定使用一个 SwiftUI `PreferenceKey`，可以按名称传递字符串和矩形边界。多个子视图的偏好值合并时，同一类数据中的同名项采用后一个值。设置为 `null` 会删除该项，空字符串会保留。

<!-- visionos-guide PreferencesGuide -->
```csharp
using SwiftBindings.SwiftUI;

using var settings = EnvironmentValues.Create();
settings.LineLimit = 4;
using var limit = settings.CaptureLineLimit();
using var title = Text.CreateVerbatim("Chapter 1");
using var view = title.AsAnyView();
using var adjusted = view.TransformEnvironment(
    EnvironmentTransform.ForLineLimit(lines => lines + 2));
using var limited = adjusted.Environment(limit);
using var values = new ViewPreferences();
values["page"] = "第一章";
using var tagged = limited.Preference(values);
using var marked = tagged.TransformAnchorPreference((items, bounds) =>
    items.SetBounds("heading", bounds));
using var edited = marked.TransformPreference(items =>
    items["page"] = items["page"] + " · 阅读中");
using var observed = edited.OnPreferenceChange(items =>
    Console.WriteLine(items["page"]));
using var preview = observed.OverlayPreferenceValue(items =>
{
    var caption = items["page"] ?? "";
    return Text.CreateVerbatim(caption);
});
return VisionApplication.Main(preview);
```

`AnchorPreference` 提供当前视图的边界和一份新的偏好值，`TransformAnchorPreference` 可以继续编辑已有数据。回调参数只在调用期间有效。需要在父视图的 `GeometryReader` 回调中定位子视图时，先用 `items.Copy()` 保存快照，再调用 `snapshot.ResolveBounds("heading", proxy)`。返回值为该坐标空间内的矩形，未找到时返回 `null`。所有使用快照的回调结束后再释放快照。内容工厂应每次返回新视图。

`OverlayPreferenceValue` 和 `BackgroundPreferenceValue` 各有带对齐参数和不带对齐参数的重载。在支持的系统上还可调用 `SpatialOverlayPreferenceValue`。目前的桥接仅覆盖上述偏好值模型和 `Anchor<CGRect>.Source.bounds`，应用自定义的 Swift 键、归并规则及其他锚点来源尚未投影。

## SwiftUI 环境和用户活动

在主线程设置 `EnvironmentValues`，再通过 `CaptureLocale()` 等方法取出指定键和当前值。之后修改或释放原环境不会改变已捕获的值。对于引用类型，快照保留对象引用。生成器只为当前目标有读写绑定的键生成捕获方法，并沿用该键的系统版本限制。`Text` 和视图的 `TypesettingLanguage("fr-FR", true)` 可以单独指定排版语言。

`EnvironmentValues.CustomValues` 和 `TraitValues` 分别使用 SwiftUI 的普通环境键和 UIKit 桥接键。两个键各存一份字符串字典，适合给多层视图传递命名选项。赋值会复制字典，读取返回独立快照。键按 Swift 字符串相等规则去重。这里使用两种预定义的 Swift 键，任意 Swift 键类型仍需额外特化。

`TextModel` 使用按可观察对象类型索引的下标，和 `EnvironmentModel` 共享 `FocusedTextModel`。设为 `null` 可以清除对象。`ManagedObjectContext` 保留 Core Data 上下文。用 `new SwiftBindings.CoreData.ManagedObjectContext()` 可创建主队列上下文，用 `IsSameContext` 核对身份。这里只提供上下文的传递和名称访问，未绑定 Core Data 的全部持久化操作。

```csharp
using var settings = EnvironmentValues.Create();
settings.CustomValues = new Dictionary<string, string> { ["title"] = "海洋" };
using var setting = settings.CaptureCustomValues();
using var reader = EnvironmentReader.Create(values =>
    Text.CreateVerbatim(values.CustomValues.GetValueOrDefault("title", "")));
using var content = reader.Environment(setting);
```

`EnvironmentReader.Create` 在 SwiftUI 更新时借出当前视图的环境，回调结束即释放这个包装对象。回调需返回新视图。读取 `TextModel` 或 `ManagedObjectContext` 得到的对象由调用者单独释放。重载审计使用 Swift 编译器输出分别核对三个下标和上下文属性的读写方法。

visionOS 26 起，`AnyView.LineHeight` 和 `EnvironmentValues.LineHeight` 都接受 `SwiftBindings.Foundation.AttributedStringLineHeight`。可以使用 `Variable`、`Normal`、`Tight`、`Loose`，或者调用 `Exact(points)`、`Multiple(factor)`、`Leading(increase)`。传入 `null` 可清空行高设置。将环境中的行高保存为 `CaptureLineHeight()`，可将同一设置应用于多个视图。

<!-- visionos-guide RegionGuide -->
```csharp
using Foundation;
using SwiftBindings.SwiftUI;

const string activityType = "org.example.read";
using var values = EnvironmentValues.Create();
using var locale = new NSLocale("fr_FR");
values.Locale = locale;
using var setting = values.CaptureLocale();
using var title = Text.CreateVerbatim("Lecture\nChapitre 1");
using var body = title.AsAnyView();
using var localized = body.Environment(setting);
using var config = new SceneConfiguration();
using var scene = config.Environment(setting);
using var resumed = localized.OnContinueUserActivity(activityType,
    activity => Console.WriteLine(activity.Title));
using var registered = resumed.UserActivity(activityType, "文档",
    (id, activity) => activity.Title = id);
if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26))
{
    using var height = SwiftBindings.Foundation.AttributedStringLineHeight.Exact(36);
    using var formatted = registered.LineHeight(height);
    return VisionApplication.Main(scene, formatted);
}
return VisionApplication.Main(scene, registered);
```

要接收恢复事件，在应用的 `Info.plist` 中把 `org.example.read` 加入 `NSUserActivityTypes` 数组。示例由 SwiftUI 托管应用和窗口。更新回调可用布尔开关控制，也可以传入可空字符串作为活动数据，传入 `null` 会停止发布。当前数据重载只覆盖字符串。回调中的 `NSUserActivity` 可能与其他 macios 代码共享同一个托管对象，请勿在回调中主动释放它。

[场景测试](../SwiftScenes/Checks.cs.in) 验证两种更新回调，并通过公开的场景委托方法传入活动以验证恢复。跨设备接力需要另行在真机上测试。

## 数组和碰撞形状

异步方法会在启动 Swift 任务之前复制数值数组，包含整数、浮点数、SIMD 向量和矩阵。C# 调用返回后可以重用输入缓冲区。返回的数组也可以独立修改。空数组与 `null` 的含义不同，非可选参数不接受 `null`。

<!-- visionos-guide ShapeGuide -->
```csharp
using System.Numerics;
using SwiftBindings.RealityKit;

Vector3[] vertices = [Vector3.Zero, Vector3.UnitX, Vector3.UnitY, Vector3.UnitZ];
ushort[] triangles = [0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3];
var convex = ShapeResource.GenerateConvexAsync(vertices);
var mesh = ShapeResource.GenerateStaticMeshAsync(vertices, triangles);
Array.Clear(vertices);
Array.Clear(triangles);
using var hull = await convex;
using var surface = await mesh;
```

静态网格每三个索引指定一个三角形。注意索引必须能用 `ushort` 表示，并且在顶点数组范围内。读取 `Entity.Anchor` 得到可空的 `Entity`，解除父子关系后仍可使用已取得的包装器，用完后调用 `Dispose()`。

在两个目标上都可以用 `Entity.anchor` 查找实体所属的锚点。用 `AnchoringReference.FromEntity(entity)` 检查实体本身是否符合 `HasAnchoring` 协议，普通实体返回 `null`。在主线程上调用 `RealityViewContent.GetRootAnchors()`，会按视图根实体的顺序返回符合协议的锚点快照。它不递归遍历子节点，也不代表整个场景的所有锚点。移除实体后，已有快照仍保留引用。请分别释放快照中的各项以及 `AsEntity()` 返回的对象。

```csharp
var anchors = content.GetRootAnchors();
try {
    foreach (var anchor in anchors) {
        using var entity = anchor.AsEntity();
        Console.WriteLine(entity.Id);
    }
} finally {
    foreach (var anchor in anchors) anchor.Dispose();
}
```

符号图列出了 `Scene.AnchorCollection` 的成员。当前两个 SDK 都禁止读取 `Scene.anchors`，集合也没有公开构造器。集合成员的原生目标和下标读写经过编译检查，缺少可用于行为测试的集合实例。数组重载使用 `AnchoringReference[]`，泛型序列重载 `AppendSequence`、`ReplaceAllSequence` 针对 `IEnumerable<AnchorEntity>` 生成。宿主报告将这些入口单列为受限项。

### 在立体窗口里渲染文字

`MeshResource.GenerateText` 直接使用 UIKit 的 `UIFont`，对齐和换行方式由 Core Text 的枚举指定。下面的示例把运行时主版本号和名称生成两个独立的文字模型。先用它们实际的包围盒计算间距，然后一起旋转，露出文字的侧面。

在 `.csproj` 的 `PropertyGroup` 中加入以下两项。

```xml
<VisionOSAppHost>SwiftUI</VisionOSAppHost>
<VisionOSDefaultSceneRole>Volumetric</VisionOSDefaultSceneRole>
```

<!-- visionos-guide MeshTextGuide Volumetric -->
```csharp
using System.Numerics;
using CoreText;
using SwiftBindings.RealityKit;
using SwiftBindings.SwiftUI;
using UIKit;

using var scene = new RealityView(content =>
{
    using var font = UIFont.FromName("AvenirNext-Bold", 0.21f) ?? UIFont.BoldSystemFontOfSize(0.21f);
    MeshResource Lettering(string value) => MeshResource.GenerateText(value, .05f, font, default,
        CTTextAlignment.Left, CTLineBreakMode.Clipping);
    using var label = Lettering(".NET");
    using var number = Lettering(System.Environment.Version.Major.ToString());
    using var left = label.Bounds;
    using var right = number.Bounds;
    var angle = Quaternion.CreateFromYawPitchRoll(-.26f, -.08f, 0);
    void Add(MeshResource text, Vector3 center, float x, UIColor color)
    {
        using var finish = SimpleMaterial.Create(color, .26f);
        using var model = ModelEntity.Create(text, finish);
        using var entity = model.AsEntity();
        entity.Orientation = angle;
        entity.Position = Vector3.Transform(new Vector3(x, 0, 0) - center, angle);
        content.Add(entity);
    }
    const float gap = .045f;
    using var blue = UIColor.FromRGBA(.15f, .48f, 1, 1);
    using var amber = UIColor.FromRGBA(1, .52f, .08f, 1);
    Add(label, left.Center, -(right.Extents.X + gap) / 2, blue);
    Add(number, right.Center, (left.Extents.X + gap) / 2, amber);
    Console.WriteLine($"Text mesh ready, width {left.Extents.X + gap + right.Extents.X} m");
});
using var configuration = new SceneConfiguration();
using var style = VolumetricWindowStyle.Volumetric;
using var volume = configuration.WindowStyle(style);
using var cm = UnitLength.Centimeters;
using var sized = volume.DefaultSize(96, 40, 44, cm);
return VisionApplication.Main(sized, scene);
```

富文本可用 `MeshResource.CreateExtrudingTextOptionsExtrusionOptions` 或它的异步版本。它们接受 `NSAttributedString`，转换为 Swift 的 `AttributedString` 后再交给 RealityKit。异步调用返回任务时已经复制了参数。字体和样式的保留范围由 Foundation 的转换规则决定。当前模拟器上，`GenerateText` 的深度传入 0.025 得到 0.025 米，富文本构造器使用 `Linear(2.88f)` 得到约 0.04 米。绑定直接转交原始值。

`MeshResourceSkeleton.CreateIdJointNamesInverseBindPoseMatricesRestPoseTransformsParentIndices` 接受名称、逆绑定矩阵、可选静止姿态和可选父节点索引数组。索引数组中单项为 `null` 表示根节点，传入整个数组为 `null` 时使用原生默认值。构造失败时返回 `null`。

### 用 C# 数组生成三叶结网格

用 `MeshBuffers` 提供的强类型键读写 `MeshDescriptor` 和 `MeshResourcePart`。每次写入时 Swift 保存一份值，赋 `null` 可以删除相应属性。键、读出的缓冲区、`Buffers` 字典快照及其 `Keys` 数组里的各个键均需独立释放。快照不会跟随源网格变化。包含对象的 `Elements` 数组也需要逐项释放。

下面的示例沿三叶结曲线放置 192 个圆环。每个环用 24 个顶点表示，相邻圆环组成三角形带。示例把位置、外法线和三角形索引交给 RealityKit 生成模型。

在项目的 `PropertyGroup` 中设置 SwiftUI 宿主和立体窗口角色，确保系统请求的首个场景与应用声明一致。

```xml
<VisionOSAppHost>SwiftUI</VisionOSAppHost>
<VisionOSDefaultSceneRole>Volumetric</VisionOSDefaultSceneRole>
```

<!-- visionos-guide MeshKnotGuide Volumetric -->
```csharp
using System.Numerics;
using SwiftBindings.RealityKit;
using SwiftBindings.SwiftUI;
using UIKit;

static Vector3 Center(float t)
{
    float r = 0.22f + 0.096f * MathF.Cos(3 * t);
    return new(r * MathF.Cos(2 * t), r * MathF.Sin(2 * t), 0.105f * MathF.Sin(3 * t));
}

using var scene = new RealityView(content =>
{
    const int rings = 192, sides = 24;
    var positions = new Vector3[rings * sides];
    var normals = new Vector3[positions.Length];
    var triangles = new uint[positions.Length * 6];
    for (int i = 0; i < rings; i++)
    {
        float t = MathF.Tau * i / rings;
        var tangent = Vector3.Normalize(Center(t + .001f) - Center(t - .001f));
        var x = Vector3.Normalize(Vector3.Cross(tangent, Vector3.UnitZ));
        var y = Vector3.Cross(tangent, x);
        for (int j = 0; j < sides; j++)
        {
            int v = i * sides + j;
            float angle = MathF.Tau * j / sides;
            normals[v] = x * MathF.Cos(angle) + y * MathF.Sin(angle);
            positions[v] = Center(t) + normals[v] * 0.043f;
            int next = i * sides + (j + 1) % sides;
            uint a = (uint)v, b = (uint)next;
            uint c = (uint)((v + sides) % positions.Length);
            uint d = (uint)((next + sides) % positions.Length);
            int p = 6 * v;
            triangles[p] = a; triangles[p + 1] = b; triangles[p + 2] = c;
            triangles[p + 3] = b; triangles[p + 4] = d; triangles[p + 5] = c;
        }
    }
    using var descriptor = MeshDescriptor.CreateName("Trefoil");
    using var position = MeshBuffers.Positions;
    using var normal = MeshBuffers.Normals;
    using var vertices = MeshBuffersPositions.Create(positions);
    using var directions = MeshBuffersNormals.Create(normals);
    using var faces = MeshDescriptorPrimitives.Triangles(triangles);
    descriptor[position] = vertices;
    descriptor[normal] = directions;
    descriptor.Primitives = faces;
    using var mesh = MeshResource.Generate([descriptor]);
    using var teal = UIColor.FromRGBA(0.065f, 0.77f, 0.78f, 1);
    using var finish = SimpleMaterial.Create(teal, 0.24f);
    using var model = ModelEntity.Create(mesh, finish);
    using var entity = model.AsEntity();
    content.Add(entity);
    Console.WriteLine($"Trefoil mesh ready, {vertices.Count} vertices, {triangles.Length / 3} triangles");
});
using var configuration = new SceneConfiguration();
using var style = VolumetricWindowStyle.Volumetric;
using var volume = configuration.WindowStyle(style);
using var cm = UnitLength.Centimeters;
using var sized = volume.DefaultSize(84, 80, 46, cm);
return VisionApplication.Main(sized, scene);
```

目前提供内置语义的类型化下标，尚未投射自定义 `MeshBufferSemantic` 协议。附加 UV 集合要求 visionOS 27 或更高版本，具名变形偏移要求 visionOS 2 或更高版本。构造关节权重时，单个顶点的权重数量必须为正，且缓冲区内的元素数应是该数量的整数倍。

### 在场景中查询实体并播放移动动画

[Component Wave](../macios/ComponentWave/Program.cs) 展示如何用 `EntityQueryPredicate.Has` 按组件类型筛选实体。用 `EntityQuery.CreateWhere` 构造查询，在主线程调用 `Scene.PerformQuery`，再用 `MakeIterator()` 遍历结果。迭代器可以独立于查询和结果对象继续工作。`Next()` 在末尾返回 `null`，每次得到的实体都需要单独释放。当前谓词支持检查一种组件，尚未提供任意 Swift 表达式。

`Entity.Move` 接受 `Transform` 或 `System.Numerics.Matrix4x4` 作为目标变换。传入参照实体、时长（秒）和 `AnimationTimingFunction` 即可取得播放控制器。参照实体为 `null` 时，位置按世界坐标解释，使用 `PositionRelativeTo(null)` 读取同一坐标系的结果。`Position` 返回相对于父实体的位置。

### 读取和写回 RealityKit 组件

在主线程调用 `Entity.Components`。读取返回独立持有的组件包装器，组件缺失时返回 `null`。修改读到的值后要写回集合。传入 `null` 可移除对应组件，已读出的值仍可使用。

| Swift 下标 | C# 读取与写入 | 最低 visionOS |
|---|---|---|
| `[componentType: T.self]` | `GetByType<T>()` / `SetByType<T>(value)` | 1 |
| `[T.self, ()]` | `GetBackDeployed<T>()` / `SetBackDeployed<T>(value)` | 1 |
| `[T.self]` | `GetOptimized<T>()` / `SetOptimized<T>(value)` | 27 |
| `[withoutAnimation: T.self]` | `GetWithoutAnimation<T>()` / `SetWithoutAnimation<T>(value)` | 27 |

前三种下标还有支持隐式动画的重载，对应 `GetAnimatedByType`、`GetAnimatedBackDeployed`、`GetAnimatedOptimized` 和各自的 `Set` 方法。前两对以及 `SetAnimated(component)` 从 visionOS 26 开始可用，优化版从 visionOS 27 开始可用。传入不支持隐式动画的类型会抛出 `ArgumentException`。这些泛型方法接受 SDK 已投影的 `IComponent<T>`，动态类型仍可通过 `ComponentType` 和原有索引器访问。

### 从组件创建实体并设置辅助功能

`Entity.CreateComponents` 接收一个 `IComponent[]` 时调用原生数组初始化器，直接传入两个组件时调用 Swift 参数包初始化器。参数包当前仅支持两个组件，其他数量可传数组。两个重载都在返回前复制组件值，可以在主线程上释放输入对象。

<!-- visionos-guide EntityGuide -->
```csharp
using System.Numerics;
using SwiftBindings.RealityKit;
using SwiftBindings.SwiftUI;

using var transform = Transform.Identity;
using var opacity = OpacityComponent.CreateOpacity(0.75f);
using var card = Entity.CreateComponents(transform, opacity);
using var badge = Entity.CreateComponents([opacity]);
using var components = badge.Components;
using var current = components.GetByType<OpacityComponent>();
if (current != null)
{
    current.Opacity = 0.5f;
    if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 27))
        components.SetWithoutAnimation(current);
    else
        components.SetByType(current);
}
components.SetByType<OpacityComponent>(null);
using var label = new LocalizedStringResource("North terminal");
using var value = new LocalizedStringResource("7");
card.AccessibilityLabelKey = label;
card.AccessibilityValue = value;
using var title = card.AccessibilityLabelKey;
Console.WriteLine(title?.Resolve());

if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2))
{
    using var world = AnchoringComponentTarget.World(Matrix4x4.Identity);
    using var tracking = AnchoringComponentTrackingMode.Once;
    using var mode = AnchoringComponentPhysicsSimulation.Isolated;
    using var anchor = AnchorEntity.CreateTrackingModePhysicsSimulation(world, tracking, mode);
    using var root = anchor.AsEntity();
    root.AddChild(card, false);
    root.AddChild(badge, false);
    badge.Name = "Badge";
    using var path = BindTarget.Entity("Badge");
    using var match = root[path];
    Console.WriteLine(match?.Name);
    using var cardPins = card.Pins;
    using var badgePins = badge.Pins;
    using var slot = cardPins.Set("corner", new Vector3(0.1f, 0.05f, 0), Quaternion.Identity);
    using var center = badgePins.Set("center", Vector3.Zero, Quaternion.Identity);
    Matrix4x4? transformToSlot = badge.Align(center, slot);
    if (transformToSlot.HasValue)
        Console.WriteLine(center.PositionRelativeTo(root));
}
```

从 visionOS 2 起，`BindTarget.Entity(name)` 创建路径，`path.Entity(childName)` 继续查找下一层。索引器找不到目标时返回 `null`。查找成功后，返回的包装器持有同一实体。重命名或移除子实体后，需要重新查找才能判断旧路径是否仍然有效。

在本机模拟器中，通过 `Entity.Observable.Components` 读取透明度后再写入 `OpacityComponent`，纯 Swift 窗口也曾在 RealityKit 的 `willSet` 中断。普通 `Entity.Components` 集合和可观察组件的约束重载有单独的行为测试。

`Align` 将徽章的中心定位点对准卡片上的目标点。定位点的坐标、朝向和对齐矩阵都可能为 `null`。用 `TransformMatrixInSpace` 查询场景坐标系下的变换时，未加入场景的实体也可能没有结果。原有的 `TransformMatrix(null)` 仍以实体层级为参考。

`AccessibilityLabelKey` 和 `AccessibilityValue` 可以赋为 `null` 清除。读取时会得到独立持有的本地化资源，用完后要释放。`AccessibilityTraits` 的 `ulong` 保留 UIKit 的 64 位原始标志。

`Entity.AccessibilityCustomActions` 接受 `SwiftBindings.SwiftUI.LocalizedStringResource[]`。在本机 visionOS 27.2 模拟器上，直接传入中文键、中文默认值或带插值的操作名会让纯 Swift 进程在 RealityKit 写入时崩溃。两个目标都在原生写入前验证整个数组。请使用不含空字符的 ASCII 键和表名，保持默认文案与字面量键一致。翻译可包含任意 Unicode 文本。比如在应用的 `SceneTitles.strings` 里写入 `"ZoomAction" = "放大 🔎";`，再在主线程执行以下代码。

```csharp
using var zoom = new LocalizedStringResource("ZoomAction", "SceneTitles", "en");
entity.AccessibilityCustomActions = [zoom];
var actions = entity.AccessibilityCustomActions;
try {
    entity.AccessibilityCustomActions = [];
    Console.WriteLine(actions[0].Resolve());
} finally {
    foreach (var action in actions) action.Dispose();
}
```

数组中有不安全的资源时，赋值会抛出 `ArgumentException` 并保留原有操作。读取的数组元素由调用者逐个释放。宿主覆盖报告会单列这项写入限制。

`StrokeStyle` 的线帽和连接类型分别用 `CoreGraphics.CGLineCap` 和 `CGLineJoin` 表示。读取 `Dash` 得到独立的 `double[]`，修改后需重新赋值才能改变原生描边。空数组表示实线。

## 场景后台任务

通过 `SceneBackgroundTask.AppRefresh(identifier, handler)` 或 `SceneBackgroundTask.UrlSession(identifier, handler)` 创建注册信息，再将 `configuration.BackgroundTask(registration)` 返回的配置用于应用场景。两种入口都接收 `Func<CancellationToken, Task>`，Swift 会等待托管任务结束，并在取消时通知该次执行的令牌。处理器应及时响应取消，界面更新要切回主线程。

应用刷新需要应用自行配置后台模式、允许的任务标识并向系统提交请求。URL 会话入口的标识应与后台会话一致。系统决定实际唤醒时机。`registration.RunOnAppear(content)` 以视图任务运行同一处理器，适合调试正常结束和视图移除时的取消。此操作不会提交后台请求。当前专门支持指定标识的两种注册方式。

## 为分类图表添加无障碍描述

`CategoryChart` 提供一个分类横轴、一个数值纵轴和一个数据系列。用 `view.AccessibilityChartDescriptor(chart)` 将它附到图表视图。示例使用中文分类名和含小数的数据。

```csharp
using var chart = new CategoryChart("降水", "按季节统计", "季节", "毫米", "总量",
    ["春", "夏", "秋", "冬"], [42.5, 87, 31, 10], 0, 100);
using var accessible = view.AccessibilityChartDescriptor(chart);
host.RootView = accessible;
```

分类与数值要一一对应并至少有一项。纵轴范围必须严格递增，所有数据应为范围内的有限值。创建时复制输入数组。在主线程调用 `chart.CreateDescriptor()` 可检查原生描述的 `LabelsAndAxes`、`Categories` 和 `Values`。调用 `descriptor.Update(next)` 可以将另一份模型应用到同一个原生描述对象。更新已挂载的视图时应使用新的模型重新构造修饰器。

## SwiftUI 变更通知和异步任务

`AnyView.OnChange` 和 `SceneConfiguration.OnChange` 可以接收无参数回调或前后两个值。启用 `initial` 后，首次回调的两个值相同。这里和 `TaskWithId` 都用 Swift String 表示可比较的键。要让 SwiftUI 比较两次输入，需在同一个视图位置上更新键。相同的键不会重启任务。

<!-- visionos-guide TaskGuide -->
```csharp
using SwiftBindings.SwiftUI;

const string document = "雾岛";
using var label = Text.CreateVerbatim(document);
using var view = label.AsAnyView();
using var observed = view.OnChange(document, true, (before, after) =>
    Console.WriteLine($"{before} → {after}"));
using var refreshed = observed.Refreshable(Load);
using var content = refreshed.TaskWithId(document, null, ViewTaskPriority.Utility, "Program.cs", 9, Load);

static async Task Load(CancellationToken cancellation)
{
    await Task.Delay(100, cancellation);
    Console.WriteLine("已加载");
}
```

将 `content` 放进视图层级后，SwiftUI 会启动任务。刷新控件通过环境中的刷新动作调用同一个加载方法。每次调用有独立的 `CancellationToken`。视图消失或键变化时，旧任务收到取消请求。把令牌传给异步操作，Swift 会等到托管任务结束。其他异常会写入标准错误，在加载方法内处理需要向用户报告的失败。访问 UIKit 时应切回主线程。带执行器偏好的重载可传入由串行队列支持的 `ViewTaskExecutor`，其可用版本由 SDK 符号决定。

`Transaction` 回调内的修改会写回 Swift，退出回调即释放参数。切勿长期保存它。按触发值选择 `SensoryFeedback` 时，返回 `null` 可跳过反馈。返回的非空包装器会被桥接层接管，下一次回调需重新创建。模拟器可验证回调和所有权，实际感受取决于硬件。

## SwiftUI 双向布尔状态

`BoolBinding` 持有可观察的 Swift 状态。主线程设置 `Value` 时，SwiftUI 会更新视图。用户关闭表单时，SwiftUI 对 `Binding<Bool>` 的写入也会更新 `Value`，可选的 C# 回调在值发生变化时执行。下面的 `host` 是已经显示的 UIHostingController，`button` 是 UIKit 按钮。示例使用本仓库工作负载的 AddAction。

```csharp
    var showDetails = new BoolBinding (false, static shown =>
        Console.WriteLine (shown ? "Showing details" : "Details closed"));
    using var summary = host.RootView;
    using var withSheet = summary.Sheet (showDetails, null,
        static () => Text.CreateVerbatim ("Details from C#"));
    host.RootView = withSheet;
    button.SetTitle ("Show details", UIControlState.Normal);
    var registration = button.AddAction (UIControlEvents.PrimaryActionTriggered, () => showDetails.Value = true);
```

将 `registration` 和 `showDetails` 保留到窗口关闭，在主线程上依次释放订阅和绑定。macios 实验包的按钮改用 `button.PrimaryActionTriggered += handler`，关闭窗口时用同一个 handler 解除订阅。避免在状态回调中强引用绑定本身。表单关闭后还可以再次展示，因此 `Sheet` 和 `FullScreenCover` 的内容工厂由修饰后的视图持有。每次展示都应返回一个新视图。工厂异常写入标准错误，SwiftUI 得到空视图。移除修饰后的最后一个视图副本后，内容工厂和关闭通知的委托才会释放。

无数据的 `Alert`、`ConfirmationDialog` 和 `NavigationDestination` 的同步内容工厂在 C# 调用期间执行。桥接层保留返回的 Swift 视图值用于下次布局。字符串标题使用 StringProtocol 重载，本地化键和 Text 有各自的重载。

## 数据和错误弹窗

`OptionalStringBinding` 对应 SwiftUI 的 `Binding<String?>`。在主线程把 `Value` 从 null 改成字符串即可显示 `Alert` 或 `ConfirmationDialog`，写入 null 则关闭弹窗。空字符串是有效数据。也可以传入 `BoolBinding` 和单独的可空字符串，分别指定展示状态与内容。使用模型时，可以把文档标识作为字符串传入，在 C# 中按标识取出对象。

数据重载的动作与消息工厂各自接收 SwiftUI 实际传入的字符串。它们可能在下一次界面更新时才执行，每次调用都应返回新视图。原生视图持有工厂，直到最后一个副本被移除。避免在工厂中捕获持有该视图的控制器。

`AlertLocalizedError` 把字符串封装为实现 LocalizedError 的 Swift 错误，可接受 `OptionalStringBinding` 或 `BoolBinding` 加可空描述。支持普通 Error 的新重载用 `AlertError`，对应的最低系统版本由 SDK 符号图决定。这两组 API 传递错误描述，暂不传递自定义错误类型的其他字段。

## 从 UIKit 托管 SwiftUI

在主线程用 `new UIHostingController(view)` 创建可替换内容的 UIKit 控制器。它对应 Swift 的 `UIHostingController<AnyView>`，可以直接用作窗口的根控制器或子控制器。应用自定义的 Swift 视图也可以作为构造参数。已有的 `view.CreateHostingController()` 继续返回承载原始具体类型的 UIViewController。

```csharp
using var label = Text.CreateVerbatim("First");
using var host = new UIHostingController(label);
using var initial = host.RootView;
using var next = Text.CreateVerbatim("Second");
using (var erased = next.AsAnyView()) host.RootView = erased;
using (var sizing = UIHostingControllerSizingOptions.IntrinsicContentSize)
    host.SizingOptions = sizing;
var size = host.SizeThatFits(new CoreGraphics.CGSize(400, 200));
host.RootView = initial;
```

读取 RootView、SizingOptions 和 SafeAreaRegions 会得到独立的 Swift 值，需要由调用方释放。设置属性时控制器保留自己的副本。上例只测量内容，在可见的窗口中要保留控制器直至将它移除。运行 `sdk/check-scenes.py` 可验证跨模块视图替换、实际尺寸，以及原控制器释放后继续使用原始根视图。

### 用 NSCoder 恢复托管内容

给定现成的视图时，`UIHostingController.FromCoder(decoder, view)` 调用 Swift 的 `init(coder:rootView:)`，视图仍由调用方持有。需要从归档生成内容时，使用 `UIHostingController.Restore(decoder, makeRoot)`。SwiftUI 要求子类实现 `init(coder:)` 并调用带根视图的父类初始化函数。SDK 中的 Swift 子类在主线程同步调用一次工厂，允许工厂使用另一个解码器嵌套恢复。不要直接调用 SwiftUI 基类的无根视图解码初始化函数，系统会终止进程。

```csharp
using var host = UIHostingController.Restore(decoder, state =>
    state.AllowsKeyedCoding ? Text.CreateVerbatim("Welcome back") : null);
```

工厂返回新建的视图后，桥接层取走副本并释放这一输入。返回 null 取消恢复。工厂抛出的异常在 Swift 返回后由 C# 重新抛出。这个入口用于应用主动传入解码器的场景。

## 按值打开窗口和沉浸空间

`WindowGroup` 和 `ImmersiveSpace` 的 C# 构造工厂使用 SwiftUI 的 View 构造器。启用 SwiftUI 应用宿主后，可在入口中创建普通主窗口、按值打开的第二组窗口和一个沉浸空间。

```csharp
using SwiftBindings.SwiftUI;

using var home = WindowGroup.CreateWithId("Home", "home", () => Text.Create("Home"));
using var documents = WindowGroup.ForValueWithId("documents",
    binding => Text.Create(binding.Value ?? "Untitled"));
using var gallery = ImmersiveSpace.ForValueWithId("gallery",
    binding => Text.Create(binding.Value ?? "Gallery"));
return VisionApplication.Main(home, gallery, documents);
```

在活动场景中调用 `await VisionApplication.OpenWindowForValueAsync("example", "documents")`。关闭时使用当前值和同一个 ID 调用 `DismissWindowForValueAsync`。不传 ID 会按值类型路由，适用于只有一个匹配的窗口组。使用 `OpenImmersiveSpaceForValueAsync` 打开带值的空间。构造器保留内容工厂，每次回调应返回一个新建的视图。

当前类型特化为 Swift String，符合 Codable 和 Hashable。C# 收到的 `SceneValueBinding` 只在构造回调中有效。需要以后读写时，请在回调中调用 `Copy()`，保存独立包装器并在窗口关闭时释放。在主线程给 `Value` 赋值会触发 SwiftUI 更新。省略默认值工厂时，无初始值的窗口收到 null，空字符串会保留。传入 `Func<string>` 默认值工厂时，绑定不接受 null。构造器和路由不接受全空白的显式 ID。

窗口标题支持普通字符串、Text、LocalizedStringKey 和 LocalizedStringResource。带 ID 的标题重载先传标题再传 ID。带值场景仍限于 String。

### CompositorServices 沉浸空间

使用 `ImmersiveSpace.CreateLayerWithId("layer", renderer => ...)` 为 ImmersiveSpaceContentBuilder 声明一个系统 CompositorLayer。visionOS 26 起可改用 `CreateCompositorWithId` 选择 CompositorContentBuilder。无 ID 的版本分别为 `CreateLayer`、`CreateCompositor`。使用 `ForLayerValue`、`ForCompositorValue` 或各自的 `WithId` 版本时，回调的参数依次是场景值绑定和渲染器。最后可传入 `Func<string>` 提供默认值。两组都使用系统默认 CompositorLayer 配置。

回调在主线程执行，收到的 `SwiftBindings.CompositorServices.LayerRenderer` 只在回调期间有效。需要异步使用时，先 `Copy()`，在工作线程监视 `State`，在失效后结束循环并释放副本。渲染器副本不持有场景绑定。可以读取 `DeviceName`、`Configuration`，或用 `WithNativeRenderer` 把系统的 `cp_layer_renderer_t` 借给一个同步的原生调用。回调返回后不可保存裸指针。布局、纹理数和视图数取自实际运行设备，不能假设模拟器与真机相同。

[测试](../SwiftScenes/LayerScenes.cs.in) 在释放初始场景后分别打开两类空间，校验可空和必填绑定的 Unicode 值，调用系统的 `cp_layer_renderer_get_state` 核对渲染器状态，关闭空间并等待失效。

## 组合 SwiftUI 应用

`WindowGroup` 和 `ImmersiveSpace` 实现 `IScene`，其 `Body` 属性读取原生 SwiftUI 的场景主体。每次访问都返回新的 `SceneBody` 包装器，由调用者释放。可用 `Configure` 应用配置，用 `Combine` 按顺序声明更多窗口或空间。公开的 C# 自定义场景同样可以实现 `IScene`，每次返回一个新的主体。

```csharp
using SwiftBindings.SwiftUI;

using var window = WindowGroup.CreateWithId("home", () => Text.Create("Home"));
using var space = ImmersiveSpace.CreateWithId("gallery", () => Text.Create("Gallery"));
using var first = window.Body;
using var second = space.Body;
using var combined = first.Combine(second);
using var app = new VisionApp(combined);
return VisionApplication.Main(app);
```

`VisionApp` 将场景主体传给 SwiftUI App 的无参数初始化器。构造时会复制主体。读取 `app.Body` 可获取独立场景值，用于另一次组合。只启动最终的应用对象。使用这些入口时 SwiftUI 负责场景生命周期，应用代码不需要定义 Swift 文件。

`LayerRenderer.TryRenderFrame` 在工作线程按系统预测的时序执行一次更新和提交。`update` 收到帧索引和预测呈现时间。`encode` 可能对同一帧的多个 drawable 依次调用。可直接调用 `LayerDrawable.Clear`，或把借用的命令缓冲区、颜色和深度纹理传给原生编码代码。回调返回前必须结束自建的编码器，不能自行提交命令缓冲区或持有裸指针。渲染器副本共享队列，重入会抛出异常。系统取消帧时方法返回 false。需要等待 GPU 实际执行完成时设置 `waitForCompletion: true`。

回调抛出异常时，桥接层丢弃未完成的编码，在获取到的每个 drawable 上呈现透明帧，结束提交后重新抛出原异常。测试分别在更新和编码阶段注入错误，并检查后续四次实际提交的 GPU 完成状态。当前 API 不自动设置设备锚点或投影矩阵。

### 在帧更新阶段裁剪场景

`TryRenderFrameWithUpdate` 的首个回调在 `startUpdate` 与 `endUpdate` 之间执行。它提供仅当次回调有效的帧对象。可以保留计算出的矩阵。更新后系统仍可取消这一帧，所以编码回调可能不会执行。

<!-- visionos-guide LayerCullingGuide -->
```csharp
using System.Numerics;
using SwiftBindings.CompositorServices;

static class Culling
{
    public static bool Render(LayerRenderer layer, Action<ulong, Matrix4x4> prepare)
    {
        return layer.TryRenderFrameWithUpdate(frame => {
            if (!OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26)) return;
            using var display = LayerRendererDrawableTarget.BuiltIn;
            using var axis = AxisDirectionConvention.RightUpBack;
            var count = frame.DrawableTargetViewCount(display);
            if (count == 0) return;
            var extra = new Vector4(0.1f);
            var range = new Vector2(float.PositiveInfinity, 0.05f);
            var matrix = count > 1
                ? frame.BinocularFrustumMatrixForDrawableTarget(display, axis, extra, range)
                : frame.MonocularFrustumMatrixForDrawableTarget(display, axis, 0, extra, range);
            prepare(frame.FrameIndex, matrix);
        }, drawable => drawable.Clear(0, 0.1, 0.3));
    }

    public static void Main() { }
}
```

`increaseTangents` 的四个分量控制视锥扩大量。反向深度按远、近排列。裁剪范围应覆盖最终绘制范围，并为预测与实际姿态的差异留出余量。实际渲染时按每个视图调用 `LayerDrawable.ComputeProjection`。

### 在创建图层时配置渲染器

visionOS 2.0 起，可在创建图层时传入配置回调。下面的独立示例构造一个场景。需要显示窗口和提交绘制命令时，使用 SDK 里的 Ocean 示例，将 `StartRenderer` 传给 `CompositorLayer.Create`。

<!-- visionos-guide LayerConfigurationGuide -->
```csharp
using SwiftBindings.CompositorServices;
using SwiftBindings.SwiftUI;

if (!OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2)) return;
using var layer = CompositorLayer.Create(
    renderer => Console.WriteLine(renderer.DeviceName),
    (caps, config) => {
        using var defaults = DefaultCompositorLayerConfiguration.Default;
        defaults.MakeConfiguration(caps, config);
        Console.WriteLine($"Foveation supported = {caps.SupportsFoveation}");
        using var options = LayerRendererCapabilitiesSupportedLayoutsOptions.CreateRawValue(0);
        var layouts = caps.SupportedLayouts(options);
        try {
            foreach (var layout in layouts) Console.WriteLine($"Layout {layout.RawValue}");
        } finally {
            foreach (var layout in layouts) layout.Dispose();
        }
        var range = config.DefaultDepthRange;
        config.DefaultDepthRange = new(range.X, Math.Max(range.Y, 0.2f));
    },
    error => Console.Error.WriteLine(error.Message));
using var space = ImmersiveSpace.CreateLayerWithId("ocean", layer);
```

配置和设备能力只在主线程回调内有效。更新配置会先修改独立副本。回调抛出异常或系统拒绝配置时，SDK 保留初始设置并调用 `onError`。场景复制了图层，构造完成后即可释放原图层。回调会一直保留到最后一个 SwiftUI 引用释放。只需要默认配置时可沿用 `CreateLayerWithId(id, StartRenderer)`。

### 为每个 drawable 注册跟踪区域

visionOS 26 起，可在配置回调里选择支持的跟踪纹理格式。给同一个物体分配跨帧稳定的非零标识。每帧在编码回调中重新注册，获取当帧的渲染值。下面两个方法供图层配置和渲染回调使用。

<!-- visionos-guide LayerTrackingGuide -->
```csharp
using Metal;
using SwiftBindings.CompositorServices;

static class Tracking
{
    public static void Configure(LayerRendererCapabilities caps, LayerRendererConfiguration config)
    {
        if (!OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26)) return;
        var supported = caps.SupportedTrackingAreasFormats;
        if (supported.Contains(MTLPixelFormat.R8Uint))
            config.TrackingAreasFormat = MTLPixelFormat.R8Uint;
    }

    public static ushort Register(scoped LayerDrawable target, ulong objectId)
    {
        if (!OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26) ||
            target.TrackingAreasTextures.Count == 0) return 0;
        using var key = LayerRendererDrawableTrackingAreaIdentifier.CreateRawValue(objectId);
        var area = target.AddTrackingArea(key);
        using var effect = LayerRendererDrawableTrackingAreaHoverEffect.Automatic;
        area.AddHoverEffect(effect);
        using var value = area.RenderValue;
        return value.RawValue;
    }

    public static void Main() { }
}
```

绘制物体时，把返回值写入对应的 `target.TrackingAreasTextures` 像素，背景写零。区域只能在当前回调中使用，每个区域只允许一个悬停效果。相同 drawable 上重复的标识会抛出 `ArgumentException`。关闭跟踪或达到 `TrackingAreasMaxValue` 指定的上限时，注册会抛出 `InvalidOperationException`。

### 读取渲染器配置与纹理布局

`layer.Configuration` 仍返回轻量汇总。`ConfigurationSnapshot` 是独立配置副本，改动它不会改变正在工作的图层。用 `LayerRendererProperties.CreateConfiguration(config)` 计算给定配置对应的属性。图层的实际纹理布局由 `layer.Properties.TextureTopologies` 给出，数组中的元素各自保留所属属性。用完后逐个释放。

```csharp
static void Inspect(LayerRenderer layer)
{
    using var device = layer.Device;
    using var config = layer.ConfigurationSnapshot;
    using var properties = layer.Properties;
    Console.WriteLine($"{device.Name} {properties.ViewCount} views {config.ColorFormat}");
    var textures = properties.TextureTopologies;
    try {
        foreach (var texture in textures)
            Console.WriteLine($"{texture.TextureType} × {texture.ArrayLength}");
    } finally {
        foreach (var texture in textures) texture.Dispose();
    }
}
```

在渲染线程上调用 `WaitUntilRunning()` 可等待暂停状态结束，返回后仍要检查渲染器是否失效。设置 `MinimumFrameRepeatCount` 时，零表示无需重复。启用注视点渲染后才可调整 `RenderQuality`，范围从零到配置指定的 `MaxRenderQuality`。未启用时模拟器可能返回 `NaN`，设置画质会抛出 `InvalidOperationException`。只有在配置了有效的 `TrackingAreasFormat` 后才能读取 `TrackingAreasMaxValue`，否则也会收到 `InvalidOperationException`。可通过 `StateValue` 获取带原始数值的状态，或继续使用 `State` 枚举。

### 读取逐视图的渲染参数

在 `TryRenderFrame` 的编码回调里，`Views[i].Transform` 给出从视图到设备的变换。`TextureMap` 给出当前视图的纹理、切片和视口。一次回调可能包含多个视图，视图索引和纹理索引不一定相同。不要把视图数写死为双眼。

```csharp
static void ReadView(scoped LayerDrawable target)
{
    var views = target.Views;
    var colors = target.ColorTextures;
    for (nint i = 0; i < views.Count; i++) {
        var view = views[i];
        var map = view.TextureMap;
        var color = colors[map.TextureIndex];
        Console.WriteLine($"slice {map.SliceIndex}, {map.Viewport.Width} × {map.Viewport.Height}");
        if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2)) {
            using var axis = AxisDirectionConvention.RightUpBack;
            var projection = target.ComputeProjection(axis, i);
            if (System.Numerics.Matrix4x4.Invert(view.Transform, out var eyeFromDevice)) {
                var clipFromDevice = eyeFromDevice * projection;
                // Use color, map.Viewport, map.SliceIndex and clipFromDevice for this view.
            }
        }
    }
}
```

矩阵使用 `System.Numerics` 的行向量约定。`DepthRange` 的 X 为远平面距离，Y 为近平面距离，单位是米。远平面可以是正无穷，调整后需重新计算投影。默认采用反向深度。颜色纹理、深度纹理、光栅化速率图与追踪区域纹理由当前 drawable 借出，使用完毕前不能离开回调。用于中间渲染的 `FlippedRasterizationRateMaps` 在配置未启用时返回空集合。

`FrameTiming` 提供最佳输入、渲染截止、预计呈现和可追踪锚点预测时间。每次读取会创建独立的 `LayerRendererClockInstant`，请用 `using` 释放。窗口内单独读取 `LayerRendererClock.Now` 时，模拟器可能始终返回时钟原点。请优先使用渲染回调中的真实时序。

在离线宿主报告中，`compositorCalls` 为这些逐帧接口记录 Swift 包装函数和对应的原生目标。对于导入自 C 的访问器，审计从 Swift 中间表示的 `asmname` 还原 C 符号。框架原生引用清单另行保留，不能用引用数量替代 C# 绑定数量。

### 从帧时序取得设备姿态

`SwiftDuration` 用有符号整数分别存储秒和阿秒，可以精确地做时间点往返。传入 ARKit 的时间戳按秒计算，只在调用前转换成 `double`。设备姿态要用 `PresentationTime` 预测。`TrackableAnchorTime` 用于其他可追踪锚点，这两个时刻的间隔会随帧变化。

下面的程序先验证时钟运算。`FramePose.Apply` 供 Ocean 等应用在 `TryRenderFrame` 编码回调内调用，调用方需持有已经运行的 `WorldTrackingProvider`。先取得姿态，再用同一姿态绘制。未取得锚点时按应用策略跳过依赖跟踪的内容。模拟器不能验证头显预测精度。

<!-- visionos-guide LayerClockGuide -->
```csharp
using SwiftBindings;
using SwiftBindings.ARKit;
using SwiftBindings.CompositorServices;

using var clock = LayerRendererClock.Create();
using var now = clock.Now;
var step = new SwiftDuration(0, 5_000_000_000_000_000);
using var next = now.Advanced(step);
Console.WriteLine($"step = {now.Duration(next).TotalSeconds} seconds");

static class FramePose
{
    public static bool Apply(scoped LayerDrawable target, WorldTrackingProvider tracking)
    {
        using var epoch = LayerRendererClockInstant.Epoch;
        using var presentation = target.FrameTiming.PresentationTime;
        double seconds = epoch.Duration(presentation).TotalSeconds;
        using var anchor = tracking.QueryDeviceAnchor(seconds);
        target.DeviceAnchor = anchor;
        return anchor != null;
    }
}
```

`DeviceAnchor` 的读取结果是独立快照，使用后请释放。写入时 Swift 复制其值，传入 `null` 可清除设备姿态。`Functions.IsARKitAvailable` 反映 SDK 的编译条件，设备是否支持世界跟踪还要查询 `WorldTrackingProvider.IsSupported`。同步 `clock.Wait(deadline, tolerance)` 只允许在工作线程调用。主线程用 `await clock.SleepAsync(deadline, tolerance)`，容差传入非负的 `SwiftDuration` 或 `null`。模拟器上 `MinimumResolution` 可以为零。

### 验证重载

运行 `python3 ports/visionos/swift/coverage.py` 时，每个目标都会用当前 Xcode 的 swiftc 从实际桥接源码生成优化前的 Swift 中间表示（SIL）。对于 WindowGroup、ImmersiveSpace、Button、TextField、NavigationStack 和 Text 构造器，检查器要求静态库导出对应包装函数，并在该函数的 SIL 中查到与公开符号 ID 一致的初始化调用。这样即使优化阶段内联了构造器，也能发现同名重载选择错误。结果在每个目标的 `coverage.json` 中，路径为 `boundDeclarations[符号 ID].constructorCall`。

对 `View.alert` 和 `View.confirmationDialog`，调用发生在 SwiftUI 计算视图内容时。检查器会沿包装函数引用的闭包查找对应重载，并将入口、闭包和调用的公开符号写入 `boundDeclarations[符号 ID].dialogCall`。

## SwiftUI 场景配置

`SceneConfiguration` 中每个修饰符返回一份新配置。Swift 在调用时复制所需的值，应用启动时按顺序将这些值应用到 WindowGroup 或 ImmersiveSpace。早先的配置和参数对象可以提前释放。需要不同窗口和空间配置时，向 `VisionApplication.Main` 分别传入 `windowConfiguration` 与 `spaceConfiguration`。

```csharp
using var defaults = new SceneConfiguration();
using var sized = defaults.DefaultSize(844, 612);
using var policy = WindowResizability.ContentMinSize;
using var windowConfiguration = sized.WindowResizability(policy);
return VisionApplication.Main(windowConfiguration, window);
```

在 visionOS 2 及以上版本，`DefaultWindowPlacement` 接收同步放置回调。回调通过 `request.Count`、`request[i].Id` 和 `request[i].Phase` 选择已有窗口，用 `request.SizeThatFits(width, height)` 测量内容，返回 `new WindowPlacement(WindowPosition.Trailing, i, Width: 654, Height: 474)` 等放置请求。相对位置也可选 Leading、Above 或 Below。没有参照窗口时可返回默认位置或 UtilityPanel。请求只能在回调中使用。回调异常会记录到标准错误并回退为系统默认放置。

从场景环境的副本可读取 `ImmersiveSpaceDisplacement`（visionOS 1.1 起）和读写 `WorldTrackingLimitations`（visionOS 2 起）。前者返回独立的 Spatial.Pose3D。后者将 Swift Set 投影到 C# 数组，忽略重复项，顺序未定义。读取方需释放数组中的各项。更改环境副本不会改变系统的传感器权限或实际追踪状态。

默认尺寸影响首次展示，实际尺寸可能因布局约束和已保存的几何信息而变化。模拟器在刚激活时可短暂返回系统初始尺寸。[测试](../SwiftScenes/Checks.cs.in) 在布局稳定后从 UIKit 独立读取窗口尺寸。测试专用的 WindowMetrics 只编进临时项目。

立体窗口可以用物理单位指定初始尺寸。把 `UnitLength.Centimeters` 赋给一个 `using var` 局部变量 `cm`，再调用 `volume.DefaultSize(45, 36, 27, cm)`。也可以向 `DefaultSize` 传入 `SwiftBindings.Spatial.Size3D` 和 `UnitLength.Meters`。每次获取单位都会创建一份可释放的包装器。`new UnitLength("dm", 0.1)` 表示一个单位为 0.1 米。

在 visionOS 2 及以上版本，可在 `ScenePhaseChanged` 回调内通过 `VisionApplication.GetSceneEnvironment()` 复制环境，从中获取独立的 `PhysicalMetrics` 换算器。回调之外无法取得报告该事件的场景环境。换算器在主线程用 `ConvertFrom` 将指定单位的值转换为布局点，用 `ConvertTo` 从布局点转回物理单位。现支持标量和 Spatial 的三维点、尺寸、矩形。用完后释放环境、换算器和返回的三维对象。比例来自当前场景，窗口环境变化后应重新读取。

`ScenePhase` 和 `OpenImmersiveSpaceResult` 可以用 `AreEqual`、`GetSwiftHashValue`、`HashInto` 调用原生 Swift 实现。场景阶段的顺序通过 `LessThan` 比较。无对应 Swift 枚举值的输入会抛出异常。Swift 哈希仅在当前进程内有效。

## SwiftUI 沉浸样式

通过 `ImmersionStyleSelection` 传入系统支持的样式，每种类型传入一个实例。Swift 持有值副本。首项为默认值，也可以在主线程通过 `SelectedIndex` 指定初始样式和运行时选择。旧版不指定样式的 `Main` 重载继续使用系统默认配置。

```csharp
using var mixed = MixedImmersionStyle.Mixed;
using var progressive = ProgressiveImmersionStyle.Progressive;
using var full = FullImmersionStyle.Full;
using var styles = new ImmersionStyleSelection(mixed, progressive, full);
return VisionApplication.Main(window, space, styles);
```

较新的渐进范围构造、宽高比和沉浸变化回调需要先检查引入版本。范围使用 `ClosedRange<double>`、`PartialRangeFrom<double>` 或 `PartialRangeThrough<double>`，分别保留两个端点、下限或上限。AnyView.OnImmersionChange 的两个上下文只在回调期间有效，需跨回调使用时应复制 Amount 的可空数值。运行 `sdk/check-scenes.py` 可验证窗口、默认空间及带样式的空间。模拟器通过回调确认初始量、超出渐进区间、回到混合模式三步，不要求全沉浸时数值精确为 1。

## 几何、样式和数组

SwiftUI 视图的点和尺寸参数直接使用 `CoreGraphics.CGPoint`、`CGSize`，不需要把宽高拼成字符串。矩形按原点和原始宽高传递。位置、缩放和辅助功能激活点都由平台程序集提供。

用 `AnyShapeStyle.Create(color)` 将颜色包装为样式，再传给 `ForegroundStyle`、`Background`、`Border` 等修饰器。颜色版 `Tint(Color?)` 使用独立方法引用，使编译器选择 SwiftUI 的非泛型入口。`TintStyle(AnyShapeStyle?)` 调用泛型样式重载。两者都能传入空值，名称分开以便直接调用 `Tint(null)`。当前生成器仅特化每个泛型参数分别对应一个样式值的签名。需要其他协议的组合约束仍单独统计。

辅助功能转子支持字符串、本地化键、资源、Text 和系统转子这五种标签。用 `view.Id("intro")` 指定跳转目标，`AccessibilityRotor` 和 `AccessibilityRotorById` 接收 `AccessibilityRotorItem[]`。需要跳转准备回调时使用 `AccessibilityRotorContent` 和 `AccessibilityRotorEntry[]`。Swift 会保留回调直到持有它的视图释放。

`AccessibilityTextRanges` 按 C# 的 UTF-16 偏移和从末尾计数的索引接收范围。传入与视图显示内容完全相同的原始字符串，Swift 校验每个范围的首尾都是完整字符的边界。下例分别选中汉字、带组合重音的字母和一个表情。

```csharp
const string sample = "文e\u0301👩‍💻!";
using var text = Text.CreateVerbatim(sample);
using var view = text.AsAnyView();
using var ranges = new AccessibilityTextRanges(sample, 0..1, 1..3, 3..^1);
using var rotor = view.AccessibilityRotor("字符", ranges);
```

在 SwiftUI 视图层级中用 `NamespaceReader.Create` 读取 `@Namespace`。构建回调接收的 `NamespaceID` 仅在回调中有效。每次返回新建的视图，桥接层会接管它的所有权。用同一个作用域内的字符串标识匹配几何、转场和无障碍元素。需要可选命名空间的拖放接口也支持传入 `null`。

<!-- visionos-guide GeometryGuide -->
```csharp
using SwiftBindings.SwiftUI;

using var reader = NamespaceReader.Create(scope =>
{
    using var label = Text.CreateVerbatim("Station");
    using var view = label.AsAnyView();
    using var frame = MatchedGeometryProperties.Frame;
    using var center = UnitPoint.Center;
    return view.MatchedGeometryEffect("station", scope, frame, center, true);
});
```

### 按内容打开页面和弹窗

`TextNavigationPath` 将字符串数组作为 SwiftUI 的导航路径。给 `Value` 赋新数组会更新页面，空数组回到根页。读取值或收到回调时得到一份独立副本。下面的单窗口应用用一张卡片打开观测站详情，在详情页点按卡片显示说明。使用系统的返回按钮可回到列表。

<!-- visionos-guide ItemNavigationGuide -->
```csharp
using SwiftBindings.SwiftUI;
using UIKit;

UIWindow? window = null;
using var path = new TextNavigationPath([], values => Console.WriteLine($"路径深度 {values.Length}"));
using var note = new OptionalStringBinding(null, value => Console.WriteLine(value ?? "说明已关闭"));

using var medium = PresentationDetent.Medium;
using var large = PresentationDetent.Large;
using var height = new PresentationDetentBinding(medium);

AnyView Card(string title, Action open)
{
    using var text = Text.CreateVerbatim(title);
    using var label = text.AsAnyView();
    using var font = Font.Title2;
    using var styled = label.Font(font);
    using var inset = styled.Padding(24);
    using var display = GlassBackgroundDisplayMode.Always;
    using var panel = inset.GlassBackgroundEffect(display);
    using var hover = HoverEffect.Highlight;
    using var highlighted = panel.HoverEffect(hover);
    return highlighted.OnTapGesture(1, open);
}

return UIApplication.Main(scene =>
{
    using var card = Card("月海观测站  →", () => path.Value = ["月海观测站"]);
    using var title = card.NavigationTitle("观测站");
    using var routes = title.NavigationDestination(station =>
    {
        using var details = Card("显示观测说明", () => note.Value = station);
        using var page = details.NavigationTitle(station);
        return page.Sheet(note, null, name =>
        {
            using var tip = Card($"{name} · 今晚可观测月面环形山，点按收起", () => note.Value = null);
            return tip.PresentationDetents([medium, large], height);
        });
    });
    using var stack = NavigationStack.CreateTextPath(path, routes);
    var host = new UIHostingController(stack);
    window = new UIWindow(scene) { RootViewController = host };
    window.MakeKeyAndVisible();
    Console.WriteLine("Navigation window ready");
});
```

`Sheet`、`FullScreenCover`、`Popover` 和 `NavigationDestination` 也可直接接收 `OptionalStringBinding`。前三个把字符串作为项目标识，导航使用字符串的哈希和相等性。空字符串是有效内容，`null` 表示关闭。系统关闭弹窗时会把状态写回绑定。弹出位置可以传 `UnitPoint` 和可选的 `Edge`，传入两个 `null` 会以整个来源视图为锚点，让系统决定箭头方向。

`PresentationDetentBinding` 保存弹窗高度选项。给 `Value` 赋值时，应使用 `PresentationDetents` 中提供的选项。读取时会获得独立的 `PresentationDetent`，用完后需要释放。可选的回调没有参数，只在高度选项变化时触发。实际显示高度由系统决定。

`ScrollPosition` 接收 `OptionalStringBinding` 和可选的 `UnitPoint` 锚点。滚动目标使用字符串 ID。`ListRowBackground` 可传入 `AnyView` 或用 `null` 清除背景。`AccessibilityScrollStatus` 的字符串重载可以传入动态文本。编译器会按照 SDK 中的可用版本提示调用方添加系统版本检查。

导航和弹窗项目的标识符使用字符串。主线程上创建和修改绑定，并在关联窗口的生命周期内保留它们。内容工厂可能多次执行，每次都应返回新的视图。桥接层在导出视图后释放临时 C# 包装对象。

### 对可比较的文本应用修饰符

`Text.Equatable()` 与 `Text.Animation(Animation?)` 要在转换成 `AnyView` 之前调用。SwiftUI 使用具体的 `Text` 值比较差异。两个方法都返回需要释放的 `AnyView`。给后者传入 `null` 可禁用隐式动画。

### 让 SwiftUI 管理文本框焦点

单个控件使用 `FocusReader.Create` 和布尔状态。要在多个目标之间选择，用 `CreateSelection` 和可空字符串标识。`Focused` 和 `DefaultFocus` 要使用同一个读取器传入的绑定。下面的代码构造一个视图，挂到 `UIHostingController` 或 SwiftUI 场景后，SwiftUI 才会创建焦点状态。

<!-- visionos-guide FocusGuide -->
```csharp
using SwiftBindings.SwiftUI;

using var text = new StringBinding("");
using var reader = FocusReader.CreateSelection(binding =>
{
    using var field = TextField.Create("Email", text);
    using var keyboard = field.KeyboardType(UIKit.UIKeyboardType.EmailAddress);
    using var email = keyboard.TextContentType(TextContentType.EmailAddress);
    using var digits = Foundation.NSCharacterSet.DecimalDigits;
    using var down = KeyPressPhases.Down;
    using var observing = email.OnKeyPress(digits, down, key =>
    {
        Console.WriteLine("Digit key received");
        return KeyPressResult.Ignored;
    });
    using var focused = observing.Focused(binding, "email");
    using var priority = DefaultFocusEvaluationPriority.Automatic;
    return focused.DefaultFocus(binding, "email", priority);
});
```

`KeyboardType` 采用 UIKit 的枚举。`TextContentType` 接收字符串，传入 `null` 清除内容提示。示例从 `SwiftBindings.SwiftUI.TextContentType` 读取系统定义的值。在较早系统上使用新常量前，按编译器提示检查系统版本。内容提示会影响系统提供的输入建议，应用仍需验证用户输入。

激活新版 SDK 后，在仓库根目录运行 `python3 ports/visionos/swift/check_inputs.py --device "$VISION_SIM"`，其中 `VISION_SIM` 是已启动的模拟器 UDID。测试会编译两个目标，并在模拟器上将每个可用的键盘枚举和文本提示与直接调用 UIKit 的 Swift 代码逐项比较。它不检查系统实际显示的键盘布局。

读取器借出的绑定在构建回调返回后失效。要在按钮操作中使用它，先在回调内调用 `binding.Copy()`，在视图移除时释放副本。请保留示例中的 `text` 直到读取器不再使用它。在主线程设置副本的 `Value` 会向 SwiftUI 请求焦点，下一次视图更新后再检查结果。字符串状态设为 `null` 可清除焦点。搜索框使用 `SearchFocused`，需要 visionOS 2 或更高版本。

辅助功能使用独立的 `AccessibilityFocusReader`，配合 `AccessibilityFocused` 和 visionOS 26 引入的 `AccessibilityDefaultFocus`。请求是否生效取决于系统和正在运行的辅助技术。模拟器已验证文本框的普通焦点读写、辅助功能接口调用和绑定释放，尚未验证 VoiceOver 实际移动焦点。

### 读取视图和场景的焦点值

`FocusedTextReader` 把当前的焦点值复制成 `FocusedTextSnapshot`。其中 `Text` 对应平台桥接定义的一个字符串键，`ObjectText` 来自 `ObservableObject` 类型的 `StringBinding`，`ModelText` 来自采用 Observation 的 `FocusedTextModel`。读取快照不需要持有 Swift 对象。下面的例子把编辑器的三种值传给读取器。

<!-- visionos-guide FocusedTextGuide -->
```csharp
using SwiftBindings.SwiftUI;

using var title = new StringBinding("Station");
using var model = new FocusedTextModel("Line 7");
using var editor = FocusedTextReader.Create(values =>
{
    Console.WriteLine(values);
    using var field = TextField.Create("Name", title);
    using var keyed = field.FocusedText("editor");
    using var observed = keyed.FocusedObject(title);
    return observed.FocusedValue(model);
});
```

`FocusedOptionalText` 和 `FocusedOptionalObject` 接受 `null`。要在场景范围传值，可使用名称以 `FocusedScene` 开头的对应方法。请在主线程更新对象，并保持构建回调捕获的输入有效。示例只实现字符串键和这里列出的两种可观察类型。其他自定义键、类型及泛型约束仍需单独适配。

### 通过环境传递可观察的文本

`AnyView` 和 `SceneConfiguration` 都提供 `EnvironmentObject` 与 `EnvironmentModel`。前者接受非空的 `StringBinding`，后者接受 `FocusedTextModel`。这些是两种泛型约束的具体实现。环境值沿 SwiftUI 层级向内传递，读取时无需获得键盘焦点。

<!-- visionos-guide EnvironmentTextGuide -->
```csharp
using SwiftBindings.SwiftUI;

using var station = new StringBinding("广场");
using var route = new FocusedTextModel("7 号线");
using var reader = EnvironmentTextReader.Create(snapshot =>
{
    var stationName = snapshot.ObjectText ?? "未选择车站";
    return Text.CreateVerbatim($"{snapshot.ModelText} · {stationName}");
});
using var named = reader.EnvironmentObject(station);
using var window = named.EnvironmentModel(route);
```

将 `window` 放入视图层级后，在主线程写入 `station.Value` 或 `route.Value` 可更新文本。读取器只提供两个字符串的快照。缺失的值为 `null`，空字符串仍是空字符串。内层用 `EnvironmentModel(null)` 可以清除外层传入的模型。若要共享给整个场景，可把这两个修饰符应用到传给 `VisionApplication.Main` 的窗口配置上。

### 在 SwiftUI 视图之间拖放文本

`DraggableText` 把 SwiftUI 的 `Transferable` 参数具体化为字符串。第二个重载接受一个 `AnyView` 作为预览。Swift 在调用返回前复制数据，拖动开始时不再访问 C# 传入的缓冲区。下面的独立程序只构造视图。放入应用时，把需要显示的视图传给 `UIHostingController` 并将控制器挂到窗口。

<!-- visionos-guide DragTextGuide -->
```csharp
using SwiftBindings.SwiftUI;

using var label = Text.CreateVerbatim("Station 7");
using var view = label.AsAnyView();
using var previewLabel = Text.CreateVerbatim("7 号站");
using var preview = previewLabel.AsAnyView();
using var type = SwiftBindings.UniformTypeIdentifiers.UTType.PlainText;
using var highlight = new BoolBinding(false, value => Console.WriteLine($"Targeted {value}"));
using var providers = view.ItemProvider(() => null);
using var receiving = providers.OnDrop([type], highlight, (items, point) =>
{
    Console.WriteLine($"Received {items.Length} providers at {point.X}, {point.Y}");
    return items.Any(item => item.HasItemConformingTo("public.plain-text"));
});
using var sending = receiving.OnDrag(() =>
{
    string path = System.IO.Path.Combine(System.IO.Path.GetTempPath(), Guid.NewGuid().ToString("N") + ".txt");
    System.IO.File.WriteAllText(path, "Station Seven");
    using var url = new Foundation.NSUrl(path, false);
    return new Foundation.NSItemProvider(url) { SuggestedName = "Station.txt" };
}, () => Text.CreateVerbatim("Station.txt"));

using var basic = view.DraggableText("Station 7");
using var withPreview = view.DraggableText("Station 7", preview);
using var target = view.DropTextDestination(
    (texts, point) => texts.Length > 0 && point.Y >= 0,
    targeted => Console.WriteLine(targeted));

if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26))
{
    using var receiver = view.DropTextDestination(true, (texts, session) =>
    {
        if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26))
            Console.WriteLine($"{texts.Length} items at {session.Location}");
    });
}

if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 27))
{
    var item = new TextDragItem("station-7", "7 号站");
    using var direct = view.DraggableTextItem(item, null);
    using var keyed = view.DraggableTextItemByText(item, null);
    using var source = new TextDragSource(() => item);
    using var deferred = view.DraggableTextSource(source, null);
    using var keyedDeferred = view.DraggableTextSourceByText(source, null);
    using var container = new TextDragContainer(ids =>
        Array.ConvertAll(ids, id => new TextDragItem(id, "Station " + id)));
    using var child = view.Draggable("7", null);
    using var single = child.DragTextContainer(container, null);
    using var multiple = child.DragTextSelection(container, null);
    string[] selected = ["7", "8"];
    using var selection = multiple.DragContainerSelection(() => selected, null);
    using var rows = ForEach.CreateReorderableGroup(selected, "stations", id =>
    {
        if (!OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 27))
            throw new PlatformNotSupportedException();
        using var text = Text.CreateVerbatim("Station " + id);
        using var row = text.AsAnyView();
        return row.DraggableTextItem(new(id, "Station " + id), null);
    });
    using var center = HorizontalAlignment.Center;
    using var stack = VStack.Create(center, 8, rows);
    using var reorder = stack.ReorderTextCollections(true, change =>
        Console.WriteLine($"{string.Join(",", change.Sources)} -> {change.CollectionId} / {change.BeforeId ?? "end"}"));
    using var menu = reorder.ContextMenuForSelection(
        ids => Text.CreateVerbatim(string.Join(", ", ids)),
        ids => Console.WriteLine($"Open {ids.Length}"));
    using var configured = menu.DropConfiguration(session =>
    {
        if (!OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 27))
            throw new PlatformNotSupportedException();
        var destination = session.ReorderTextDestination(grouped: true);
        using var move = destination == null ? DropOperation.Cancel : DropOperation.Move;
        return DropConfiguration.CreateOperation(move);
    });
    var items = container.ResolveSelection("7", "8");
    Console.WriteLine(items[1].Text);
}
```

visionOS 27.0 起，拖动项和容器支持可选的 `NamespaceID`。默认用 `TextDragItem.Id` 区分拖动项，`ByText` 变体按文本匹配，适用于文本唯一的集合。跨应用传输的是纯文本，标识符留在本地。优先使用 UTF-8。系统会跳过长度为零的表示，因此同时提供带字节序标记的 UTF-16，保留空字符串。泛型映射目前限于这些文本形式。

`TextDragSource` 的工厂在系统请求时执行。返回 `null` 表示没有项目，返回空字符串表示有项目但文本为空。SwiftUI 持有工厂直到最后一个视图副本释放。可在主线程调用 `await source.LoadTextAsync()` 让系统的 `NSItemProvider` 读取当前快照，检查内容是否能往返。这个检查不触发界面上的拖动手势。

`DragTextContainer` 请求一个标识符，`DragTextSelection` 一次请求选中的一组标识符。回调收到的数组保留顺序与重复项，并返回要传输的 `TextDragItem[]`。按文本匹配时使用 `DragTextContainerByText` 或 `DragTextSelectionByText`，让子视图提供对应的文本键。`ResolveItem` 和 `ResolveSelection` 通过同一原生回调读取结果。

`DragContainerSelection` 在 SwiftUI 请求时读取当前标识符数组。单集合将 `ForEach.CreateReorderable` 与 `ReorderTextContainer` 配对，跨集合将 `ForEach.CreateReorderableGroup` 与 `ReorderTextCollections` 配对。前者的集合标识符由 SwiftUI 提供，后者使用传入的字符串。两种容器都有按文本匹配的 `ByText` 形式。回调中的 `TextReorderChange.Sources` 保留顺序，`BeforeId` 为 `null` 表示追加到末尾，单集合的 `CollectionId` 为 `null`。空字符串仍是有效标识符。应用负责在回调中更新数据源。通过 `DropSession.ReorderTextDestination` 或 `ReorderTextDestinationByText` 查询目标，跨集合时传 `grouped: true`。没有目标时返回 `null`，与追加到末尾的有效目标不同。

`ContextMenuForSelection` 接收的是选中标识符集合，数组顺序没有保证。可传 `null` 省略主操作。菜单工厂每次返回新视图。`DropConfiguration` 回调只在调用期间借用 `DropSession`，返回的配置由桥接层接管并释放。若回调抛出异常，桥接层记录错误并取消放置。

`ItemProvider` 工厂可以返回 `null`。传入 `null` 工厂会移除提供者。`OnDrag` 工厂返回一个 `Foundation.NSItemProvider`，需要在系统读取完文件后再清理源文件。`OnDrop` 按 `UTType` 过滤，接受可选的 `BoolBinding` 来跟踪目标高亮。回调可选择是否接收落点。收到的提供者可能已由应用持有，数组中的相同原生对象对应同一个已注册的 C# 对象。

需要按阶段处理放置时，可派生 `DropDelegate` 并实现 `PerformDrop`。系统回调期间可读取 `DropInfo.Location`、`HasItemsConforming` 和 `ItemProviders`。回调返回后 `DropInfo` 失效，异步工作应先取出所需的提供者。`DropUpdated` 返回的 `DropProposal` 由桥接层接管。

`DropTextDestination` 的落点回调接收字符串数组和 `CGPoint`，返回是否接受。第二个回调报告目标高亮状态。主线程上的 `await source.TryDropAsync(point, receive)` 可通过系统的 `NSItemProvider` 和 `Transferable` 导入文本并调用同一个落点回调，缺少项目时返回 `false`。visionOS 26.0 起，还可以传入启用开关和会话回调。仅在回调内使用 `DropSession`，如需稍后读取位置，请在回调中保存 `session.Location`。会话和高亮事件由系统拖放手势触发。

Spatial 的欧拉角通过公开别名 `EulerAngles.Order` 指定旋转顺序。只有清单中明确选择且对应关系唯一的公开别名才参与解析。C# 的 `EulerAnglesOrder.Xyz` 和 `Zxy` 读取 Swift 的同名常量，每次读取都独立持有值。下面用弧度构造旋转，再按相同顺序分解。

<!-- visionos-guide EulerGuide -->
```csharp
using SwiftBindings.Simd;
using SwiftBindings.Spatial;

using var order = EulerAnglesOrder.Xyz;
using var angles = EulerAngles.CreateAnglesOrder(new Double3(0.125, 0.25, -0.5), order);
using var rotation = Rotation3D.CreateEulerAngles(angles);
using var result = rotation.EulerAngles(order);
Console.WriteLine(result.Angles);
```

单精度的 `EulerAnglesFloat` 和 `Rotation3DFloat` 使用相同的顺序类型，调用前检查系统可用性。角度分解可能有舍入误差，测试用非奇异旋转和数值误差范围核对结果。顺序常量是独立的辅助入口，未给公开符号清单额外增加条目。

Spatial 的平台结构体由同一个 Swift 模块提供。生成器先读取当前目标的 Spatial 声明，再解析 SwiftUI、RealityKit 和 ARKit 的参数、返回值及可写属性。公开成员和所需结构体的系统版本要求取较高者。Swift 类型检查也会携带版本信息，避免误选只在旧系统上出现的重载。

例如，可把 `AffineTransform3D.CreateTranslation(offset)` 的结果同时传给 SwiftUI 的 `view.Transform3DEffect(move)` 和 RealityKit 的 `Transform.Create(move)`。带名称的三元轴参数使用 `SwiftBindings.Simd.Double3`。对 `BinaryFloatingPoint` 泛型构造函数暴露相反精度的输入，例如 `Point3D.CreateXYZFromFloat(x, y, z)` 和 `Point3DFloat.CreateXYZFromDouble(x, y, z)`。构造函数的审计检查编译器调用的实际 Swift 泛型标识符。

## 从子视图读取布局值和容器值

`view.LayoutValue(12.5)` 和 visionOS 2 起的 `view.ContainerValue(12.5)` 各自写入一个独立的可选数值键。只能传有限值。将返回的视图交给 `ReadLayoutValues(reader)` 或 `ReadContainerValues(reader)`，再把读取器返回的视图挂载到界面。布局读取器使用垂直栈，容器读取器遍历 SwiftUI 提供的直接子视图。

`new SubviewValueReader()` 的 `Values` 在首次求值前为 `null`，之后返回按子视图顺序排列的独立快照。元素为 `null` 表示该子视图没有设置对应的键，零是有效值。不同的读取位置可分别创建读取器，用完后调用 `Dispose()`。

## SwiftUI 搜索文本选区

visionOS 26 起，在主线程用搜索框的同一个 `StringBinding` 创建 `SearchSelectionBinding`。将其传给搜索视图的 `SearchSelection` 修饰器。索引为 .NET 字符串的 UTF-16 偏移，必须落在 Swift 字符边界。

```csharp
using var query = new StringBinding("A🪸海");
using var selection = new SearchSelectionBinding(query);
selection.Value = [1..3];
using var placement = SearchFieldPlacement.Automatic;
using var searchable = view.Searchable(query, placement, "Search");
using var selected = searchable.SearchSelection(selection);
host.RootView = selected;
```

`Value = null` 清除选区，`Value = [^0..^0]` 将插入点移到文末。多个非空范围交给 Swift 的 `RangeSet` 排序和合并。无效写入保留原选区。文本内容或 Unicode 编码序列发生变化时会清除旧索引。读回的范围用从文本开头起算的位置表示。

## 读取二维和三维布局

`GeometryReader.Create` 和 `GeometryReader3D.Create` 会在 SwiftUI 布局时调用 C#。代理只在回调期间有效。读取尺寸、边距或保留区域后，把所需的值复制出来。回调返回的新视图交给 SwiftUI，框架会释放托管包装对象。

```csharp
using var plane = GeometryReader.Create(proxy =>
    Text.CreateVerbatim($"宽度 {proxy.Size.Width:F0}"));
using var observed = plane.OnSizeChange(size => Console.WriteLine(size.Width));
using var volume = GeometryReader3D.Create(proxy => {
    using var size = proxy.Size;
    return Text.CreateVerbatim($"深度 {size.Depth:F0}");
});
```

`OnSizeChange` 和 `OnSizeChange3D` 将通用几何变化接口限定为尺寸。单参数回调接收新尺寸，双参数回调接收前后两次尺寸。三维回调中的 Size3D 由桥接层在回调结束时释放。二维双参数和三维回调要求 visionOS 2.0。保留区域查询从 visionOS 27.1 起可用。

`CustomMirror` 返回 Swift 的原生镜像。用 `ChildCount` 和 `GetChild(index)` 读取字段，`FloatingPointValue` 只提供浮点数值，其他类型可以继续用 `Reflect()` 查看。每个镜像和子项均有独立所有权，使用后分别释放。

[编译器重载检查](constructor_audit.py) 核对每个自动生成的 SwiftUI View 和 Scene 方法。只接受当前包装函数或它可以到达的内部闭包中的唯一调用。普通修饰器用 `modifierCall` 记录实际链接入口、函数体和原生方法名，弹窗和搜索继续使用各自的证据字段。SDK 的精确符号 ID 与 ABI 名有差异时，仅允许 [已核实的别名](modifier_audit.py)，保留原始 ID。更换 Xcode 后如果名称再次改变，验证会失败。

SwiftUI 同步事件可以把一到三个具体 Swift 值传给 C# 委托。例如 `view.OnScrollPhaseChange((before, after, context) => { ... })`。回调结束时会释放这三个参数对应的包装对象，保存它们供以后使用会导致 `ObjectDisposedException`。需要保留数据时，在回调内复制需要的字段。像 `context.Geometry` 这样单独读取的对象由调用方释放。通常在 SwiftUI 销毁最后一份事件闭包时释放委托目标。系统可能在视图移除后继续持有重新定位监听器，因此 `OnWorldRecenter` 的委托由视图持有，监听器仅弱引用它。视图销毁后，系统再次调用监听器时会直接返回。

`OnScrollGeometryChange` 将 Swift 的泛型投影固定为完整的 `ScrollGeometry`，比较前后两次的几何数据。若只关心一个字段，在 C# 回调中比较该字段，例如 `if (before.ContentOffset.Y == after.ContentOffset.Y) return;`。这和 Swift 端仅在单一字段改变时跨语言调用的频率不同。示例见 [SwiftScenes](../SwiftScenes/Checks.cs.in)。

RealityKit 可以把 `SwiftBindings.SwiftUI.Path` 挤出成网格。调用 `MeshResource.CreateExtrudingExtrusionOptions` 需要主线程，异步版本会在启动任务前复制路径和选项。倒角轮廓 `ChamferProfile` 可以设为 `null`，读取的路径由调用方释放。

Swift 的可空点、矩形、向量、四元数和矩阵在 C# 中对应可空值类型。空路径的 `CurrentPoint` 为 `null`，移动到原点后它的值为 `(0, 0)`。创建网格实例时，传入 `null` 会采用默认变换。文本网格的 `ContainerFrame` 设为 `null` 可以清除手动设置的布局区域。

<!-- visionos-guide MeshGuide -->
```csharp
using System.Numerics;
using CoreGraphics;
using SwiftBindings.RealityKit;

using var original = MeshResourceInstance.CreateIdModelAt("base", "box", null);
using var copy = MeshResourceInstance.CreateIdModelAt("copy", "box", Matrix4x4.CreateTranslation(0.2f, 0, 0));

if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2))
{
    using var text = MeshResourceGenerateTextOptions.Create();
    text.ContainerFrame = new CGRect(0, 0, 0.5, 0.25);
    text.ContainerFrame = null;
    Task<MeshResource> pending;
    using (var outline = SwiftBindings.SwiftUI.Path.Create())
    using (var options = MeshResourceShapeExtrusionOptions.Create())
    using (var linear = MeshResourceShapeExtrusionOptionsExtrusionMethod.Linear(0.0625f))
    {
        outline.AddRect(new CGRect(0, 0, 0.25, 0.125), new CGAffineTransform(1, 0, 0, 1, 0, 0));
        if (outline.CurrentPoint is { } point)
            Console.WriteLine(point);
        options.ExtrusionMethod = linear;
        pending = MeshResource.CreateExtrudingExtrusionOptionsAsync(outline, options);
    }
    using var mesh = await pending;
}
```

`MeshResource.CreateFromAsync` 也支持 ARKit 的 `MeshAnchor` 和 `PlaneAnchor`。可以用 `ShapeResource.GenerateStaticMeshAsync` 从网格锚点生成静态碰撞体。编译检查分别验证这三个调用的 Swift 目标，真实锚点数据需要在有权限的设备上验证。

### 从 ARKit 和 RealityKit 读取 Metal 资源

`GeometrySource.Buffer` 和 `GeometryElement.Buffer` 分别提供顶点数据和索引数据。先检查 `Format`、`Offset`、`Stride` 和缓冲区长度，不能假设每个顶点恰好占 12 字节。下面的示例只读取 CPU 可访问、格式为 `Float3` 的第一个顶点。在锚点回调中调用 `MeshData.FirstVertex`，需要跨帧保存时复制读出的值。

<!-- visionos-guide MetalGuide -->
```csharp
using Metal;
using SwiftBindings.ARKit;
using System.Numerics;
using System.Runtime.InteropServices;

using var device = MTLDevice.SystemDefault;
using var queue = device?.CreateCommandQueue();
using var commands = queue?.CommandBuffer();
if (commands != null)
{
    commands.Commit();
    commands.WaitUntilCompleted();
    Console.WriteLine(commands.Status);
}

static class MeshData
{
    public static Vector3? FirstVertex(GeometrySource vertices)
    {
        if (vertices.Format != MTLVertexFormat.Float3 || vertices.Count <= 0 ||
            vertices.Offset < 0 || vertices.Stride < 12) return null;
        using var buffer = vertices.Buffer;
        var offset = (nuint)vertices.Offset;
        if (buffer.Length < 12 || offset > buffer.Length - 12) return null;
        var pointer = buffer.Contents;
        if (pointer == 0) return null;
        var start = pointer + vertices.Offset;
        float Read(int i) => BitConverter.Int32BitsToSingle(Marshal.ReadInt32(start, i));
        return new Vector3(Read(0), Read(4), Read(8));
    }

    public static void Describe(GeometryElement faces, EnvironmentProbeAnchor probe,
                                SwiftBindings.RealityKit.Scene scene)
    {
        using var indices = faces.Buffer;
        Console.WriteLine($"{faces.Count} primitives, {indices.Length} bytes");
        if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2))
        {
            using var texture = probe.EnvironmentTexture;
            if (texture != null) Console.WriteLine($"{texture.Width} × {texture.Height}");
        }
        if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 27))
        {
            using var queue = scene.CommandQueue;
            Console.WriteLine(queue?.Label);
        }
    }
}
```

`Contents` 是借用指针，必须在缓冲区存活期间使用。每次读取 Metal 对象都要独立释放。请在主线程访问 `Scene.CommandQueue`，场景可以没有队列。环境探针也可能没有纹理。模拟器测试使用独立的 Metal 对象验证所有权，真实几何和环境纹理仍需在获得权限的设备上验证。

RealityKit 中指向同一类型的材质别名共享 C# 包装类型。例如 `SimpleMaterial.Color` 和 `UnlitMaterial.Color` 都使用 `PhysicallyBasedMaterialBaseColor`。读取返回独立的 Swift 值，修改后要写回材质属性。其 `Tint` 使用 macios 的 `UIKit.UIColor`，同一个原生颜色可能返回已有的托管对象。模拟器上将 sRGB 颜色写入材质再读回时，RGB 分量会转换为线性 sRGB，透明度保持不变。创建模型时，`IMaterial[]` 可以传入简单材质、无光照材质和基于物理的材质。调用返回后可释放输入包装对象。

Swift 同步方法和属性的固定元组可直接解构。桥接按声明顺序逐项传递，源表达式只求值一次。命名成员保留首字母大写的 C# 名称。例如读取 `HandTrackingProvider.LatestAnchors` 时，`LeftHand` 和 `RightHand` 分别可空，每个非空对象都要独立释放。标量元组额外支持整体可空，空值与全部为零的值可以区分。嵌套元组、含闭包的元组和异步元组仍列为缺口。参见[应用端例子](../SwiftBindings/Program.cs)。

`IDataProvider<TSelf>` 继承 `IDataProvider`。在 `where T : IDataProvider<T>` 的约束下，可在创建实例前读取 `T.IsSupported` 和 `T.RequiredAuthorizations`。用实例的 `State` 获取当前状态。

Swift UUID 数组对应 `Guid[]`，按大端序逐个传递 16 字节。SIMD 数组按标量分量连续排列，忽略 Swift 的向量对齐填充。`Float3x3` 等矩阵以列为单位，`System.Numerics.Matrix4x4` 的行对应 Swift 的列。示例 [ValueArrays.swift](../SwiftBindings/ValueArrays.swift) 和 [Program.cs](../SwiftBindings/Program.cs) 检查非对称变换、排序、空数组和 UUID 字节序。

## 在 SwiftUI 中接收链接和文件

`AnyView.OnOpenURL` 接收系统送达的 URL。使用自定义 scheme 时，应用还需通过 Info.plist 注册。此回调与设置打开偏好的布尔重载分开。传入 `BoolBinding` 控制 `FileImporter` 和 `FileMover` 的呈现。单选完成回调接收 `NSUrl?` 和 `NSError?`，多选回调接收 `NSUrl[]?` 和 `NSError?`。成功时错误为空，失败时文件结果为空。支持取消回调的重载将取消作为单独事件传递。

Swift 在设置修饰器时保留文件地址和内容类型，调用结束后可以释放参数。回调交出的 URL 和错误按 Foundation 对象管理。读取文档提供者交出的安全作用域 URL 时，调用 `StartAccessingSecurityScopedResource()`，对成功的访问在 `finally` 中调用 `StopAccessingSecurityScopedResource()`，再释放 URL。窗口销毁时 SwiftUI 释放被捕获的回调。

### 准备新文档的 URL

在文档应用的启动界面中，使用 `ViewFactory.CreateNewDocumentButton` 创建按钮。用 `SwiftBindings.UniformTypeIdentifiers.UTType` 指定内容类型。传入 `DocumentUrlProvider` 时，SwiftUI 会在需要文档时异步调用 C#，回调返回 `Task<Foundation.NSUrl?>`。返回空值可让系统采用默认处理，返回文件 URL 时要确保文件在系统读取前仍然有效。可选的 `DocumentCreationSource` 参数要求 visionOS 27。

每次调用都会分配独立的取消令牌。回调可能并发执行，访问 UIKit 时请切回主线程。用 `await provider.PrepareAsync(token)` 可独立运行准备过程。取消会传回 `OperationCanceledException`，其他异常会通过 Swift 的错误路径传回 `IOException`，保留原错误消息。该方法不会打开系统文档浏览器。泛型 `ReferenceFileDocument` 的创建闭包仍未绑定。

### 文档菜单、文件过滤和消息订阅

visionOS 2.1 起，调用 `AnyView.DocumentBrowserContextMenu(menu)` 或 `SceneConfiguration.DocumentBrowserContextMenu(menu)` 可以安装 `DocumentBrowserMenu`。菜单工厂在主线程接收 `NSUrl[]?`，保留系统提供的顺序，并区分 `null` 与空数组。每次返回一个新视图，桥接层负责导出和释放。工厂抛出的异常写入标准错误并返回空视图。可用 `menu.Preview(selection)` 在应用内检查相同的回调，预览不会打开系统文件浏览器。

`FileUrlPredicate.Extensions("txt", "md")` 精确匹配路径扩展名，区分大小写，参数不带点。`FileUrlPredicate.Locations(url)` 使用 Foundation URL 相等性。可用 `Evaluate(url)` 预检，再将同一个谓词传给 `AnyView.FileDialogUrlEnabled`。当前提供这两种谓词构造方式。

在主线程用 `AnyView.OnReceive(publisher, receive)` 订阅 `TextPublisher`。它将字符串交给 Combine 的 `PassthroughSubject<String, Never>`，只接收订阅建立后的消息。`Complete()` 结束发送。视图卸载后 SwiftUI 取消订阅，并在释放视图时释放托管回调。使用 `Dispose()` 释放发送端持有的引用。

visionOS 27 起可为子视图的异步图片设置 `AnyView.AsyncImageUrlSession(session)`。`new ImageUrlSession(TimeSpan.FromSeconds(10))` 创建临时会话，传入 `ephemeral: false` 选用默认配置。请求超时时间必须大于零。模拟器回归检查会话配置和挂载，不依赖外部网络。

### 导出纯文本文档

`NavigationTextDocument` 可以只指定正文，也可以加上预览标题。用 `WithImage`、`WithIcon` 或 `WithImageAndIcon` 变体指定分享预览里的图像和图标。它们分别对应不同的 `SharePreview` 泛型签名。

`FileExporterTextItem` 和 `FileExporterTextItems` 用 Swift 的 `String` 实现 `Transferable`。visionOS 27.0 起还可以使用 `FileExporterTextDocument` 和 `FileExporterTextDocuments`。这两种形式创建只读的文本快照，交给系统的 `FileWrapperDocumentWriter` 以 UTF-8 写出。支持 `UTType.PlainText` 和 `UTType.Utf8PlainText`。这些绑定只处理纯文本。

<!-- visionos-guide DocumentGuide -->
```csharp
using Foundation;
using SwiftBindings.SwiftUI;
using SwiftBindings.UniformTypeIdentifiers;

using var label = Text.CreateVerbatim("Export notes");
using var view = label.AsAnyView();
using var icon = Image.CreateSystemName("doc.text");
using var preview = view.NavigationTextDocumentWithIcon("北站", "Station", icon);
using var presented = new BoolBinding();
using var plain = UTType.PlainText;
using var export = OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 27)
    ? preview.FileExporterTextDocument(presented, "北站", plain, "Station", Finished, Cancelled)
    : preview.FileExporterTextItem(presented, "北站", [plain], "Station", Finished, Cancelled);

static void Finished(NSUrl? file, NSError? error)
{
    using (file)
    using (error)
        Console.WriteLine(error?.LocalizedDescription ?? file?.Path);
}

static void Cancelled() => Console.WriteLine("Cancelled");
```

此代码只构造视图。在应用里将 `export` 挂到窗口，保留 `presented` 并在主线程上把 `presented.Value` 设为 `true`。取消时 SwiftUI 重置绑定，完成和取消使用不同的回调。

## 场景文件与资源类型

`Entity.WriteAsync` 保存的是 RealityKit 场景，用 `.reality` 扩展名和 `UTType.RealityFile` 读取。加载时的可选名称选择文件中已有的场景，传入 `null` 使用默认场景。URL、Bundle 和 Data 在 macios 中直接对应 Foundation 的 `NSUrl`、`NSBundle` 和 `NSData`。Swift 在返回异步任务之前取得所需的值。调用方可以在任务完成前释放输入包装对象。场景树操作要回到主线程执行。

`SwiftBindings.UniformTypeIdentifiers` 提供 `UTType` 和 `UTTagClass`。支持按文件扩展名、MIME 类型、标签类和标识符查找类型。平台签名内的类型转换只对 SDK 启用，应用自定义 Swift 类型不共享这些内部句柄。

在本机模拟器上，ARKit 加载不存在的参考对象文件会触发原生断言。桥接层在异步任务中检查文件 URL 和可读性，通过正常的任务异常返回错误。这个检查不能验证文件内容是否有效。真实参考对象加载和物体跟踪仍需硬件验证。

## RealityKit 组件

visionOS 26 起，可以从 `entity.Observable.Components` 读取或更新可观察的组件。请分别保留并释放 `Observable` 和 `Components` 的包装对象。普通泛型下标对应 `Get<T>()` 与 `Set<T>(value)`，支持隐式动画的内置组件另有 `GetAnimated<T>()` 和 `SetAnimated<T>(value)`。不满足 Swift 动画约束的组件会抛出 `ArgumentException`。值为 `null` 表示移除，已经读出的快照继续有效。

```csharp
using var observed = entity.Observable;
using var components = observed.Components;
using var opacity = OpacityComponent.CreateOpacity(0.625f);
components.SetAnimated(opacity);
using var snapshot = components.Get<OpacityComponent>();
components.SetAnimated<OpacityComponent>(null);
```

生成器读取两个 SDK 符号图中遵循 `RealityKit.Component` 的公开具体类型，给共有类型生成 `IComponent<T>` 实现和 `ComponentType` 属性。只在真机 SDK 中出现的声明仍保留在对应目标的报告里。使用组件前请检查当前系统版本。操作实体和组件集合时需在主线程执行。

```csharp
using var entity = SwiftBindings.RealityKit.Entity.Create();
using var set = entity.Components;
using var source = SwiftBindings.RealityKit.OpacityComponent.CreateOpacity(0.5f);
set.Set(source);
using var key = SwiftBindings.RealityKit.ComponentType.OpacityComponent;
using var saved = set[key];
set.Remove(key);
if (saved != null) set[key] = saved;
using var copy = set.Get<SwiftBindings.RealityKit.OpacityComponent>();
```

`Set` 接受单个组件或多个组件。`ComponentValue` 保存原生组件，即使没有对应的 C# 具体类型，也可以把它传给另一个实体。通过 `As<T>()` 获取具体类型，类型不符时返回 `null`。向不匹配的类型键写入值会抛出 `ArgumentException`，写入 `null` 会移除该组件。读取结构体得到独立的值，修改后需要写回。返回的包装对象都由调用方释放。

集合索引只适用于生成它的集合，改变集合后应重新取得索引和迭代器。`FormIndexAfter` 原地更新索引。遍历可用 `MakeIterator().Next()`，每个元素和迭代器都需要释放。构建审计分别检查下标读写和两个 `set` 重载实际调用的 Swift 符号。

### 字符串键字典

Swift 的 `[String: String]` 和 `[String: T]` 可以映射为 C# 的 `IReadOnlyDictionary<string, string>` 和 `IReadOnlyDictionary<string, T>`。这里的 `T` 必须是已有包装类型的具体 Swift 值或对象。支持可选字典、属性读写、同步方法和异步方法。其他键类型、可选元素与嵌套容器仍保留在缺口清单中。

字典在调用时复制，传入 `null` 和传入空字典有不同的含义。例如 `Entity.CreateFromConfigurationsAsync(catalog, null)` 使用配置目录中的默认选项。也可以传入按配置组 ID 指定选项 ID 的字典。调用返回任务后即可释放传入的包装对象。读取 `catalog.ConfigurationSets` 或 `group.Configurations` 返回的每个值都有独立句柄，使用完后逐个调用 `Dispose()`。

传入的字符串使用严格 UTF-8 编码。Swift 会把某些 Unicode 表示不同的键视为同一个键，例如预组合的 é 和 e 加组合重音。遇到重复键会抛出 `ArgumentException`。返回的 C# 字典按 `StringComparer.Ordinal` 查找，保留 Swift 返回的键拼写。参见 [Swift 示例](../SwiftBindings/Dictionaries.swift) 和 [C# 所有权测试](../SwiftBindings/Program.cs)。

## SwiftUI 视图的 body

在主线程调用 `view.GetBody()` 可以取得具体 Swift 视图的内容快照。`Text` 和 `AnyView` 的关联类型是 `Never`，调用原生 getter 会触发运行时错误，所以这两种视图及没有原生来源的视图返回 `null`。需要读取内容时，请先读取再调用 `AsAnyView()`。

```csharp
using var view = new RealityView(content => { });
using var body = view.Body;
using var nested = body.Body;
using var snapshot = body.GetBody();
```

`RealityView.Body` 保留原生内容，可独立托管或导出。无附件时，第二层调用 `RealityViewContent.Body.body`。有附件时由附件构建器的实际类型提供内容。`WithAnimation` 设置显示事务，读取的仍是源视图的内容。每个结果都需要单独释放，视图副本可能继续持有创建时传入的回调。

运行 `python3 ports/visionos/swift/check_view_bodies.py --device "$VISION_SIM"` 可以验证两种目标的 Swift 编译，以及模拟器上四种构造方式、动画、导出和回调释放。省略 `--device` 只检查编译。加入 `--optimized` 可用与工作负载相同的 Swift 优化参数复查引用计数和释放时机。macios 的 `EventProbe` 还会从 C# 检查已释放对象、附件和弱引用回收。

## 真机专属的 ARKit 锚点构造器

在 visionOS 2 或更新版本上，先检查 `AnchorEntity.SupportsTrackedAnchors`。真机 SDK 的 `AnchorEntity.CreateTracked` 接收 `SwiftBindings.ARKit.IAnchor`。这个接口根据本机 ARKit 符号图的协议实现关系生成。世界、手部、图像、平面、网格等锚点使用同一个入口。以下代码在主线程运行。

```csharp
if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2) && AnchorEntity.SupportsTrackedAnchors) {
    using var anchor = WorldAnchor.CreateOriginFromAnchorTransform(System.Numerics.Matrix4x4.Identity);
    using var tracked = AnchorEntity.CreateTracked(anchor);
    using var entity = tracked.AsEntity();
    Console.WriteLine(entity.Id);
}
```

模拟器未提供这个 Swift 构造器，能力查询返回 `false`。直接调用会抛出 `PlatformNotSupportedException`。模拟器上的兼容入口不计入公开符号覆盖。部署版本来自同版本的真机 SDK。两个平台共用一个托管程序集，打包检查还会核对两个示例可执行文件对真实构造器的导入。真机的跟踪行为仍需硬件验证。

## RealityKit 音频播放

visionOS 2 起可以在已加入场景的实体上预备或播放 PCM 流。以下代码在主线程运行，示例数据为静音。控制器和流在播放期间应保持可用，结束时调用 `Stop()` 并分别释放。

```csharp
using var config = AudioGeneratorConfiguration.Create();
using var source = new AudioSampleStream(channels: 1, capacityFrames: 8192);
var accepted = source.Write(new float[4096]);
using var player = entity.PrepareAudio(config, source);
player.Play();
// 继续向 source 写入采样，完成后停止。
player.Stop();
```

`AudioSampleStream.Write` 接收交错排列的 32 位浮点 PCM，返回已接收的帧数。缓冲区满时由调用者保留未写入的部分。每帧包含各声道的一个样本。默认配置是单声道，立体声使用 `AudioGeneratorConfiguration.Stereo`。生成器的声道数必须与配置标签相符。每个流只连接一个控制器。可在后台线程补充样本，不会在音频渲染线程上调用托管委托。原生回调读取预分配的环形缓冲区，遇到欠载时补零。`ConsumedFrames` 仅统计已读取的输入帧。此封装不向 C# 暴露音频线程的原始时间戳和输出指针。

visionOS 27 起可用 `entity.PlayAudio(resource, at)` 定时播放。用 `AudioTime.FromNow(TimeSpan.FromMilliseconds(150))` 创建相对于当前主机时钟的时刻，也可直接传主机时间或采样时间和采样率。`AudioResource.LoadFile(path)` 在主线程按默认配置同步加载本地文件，适合小文件。定时播放返回的控制器、音频资源和时间对象均需释放。

`python3 ports/visionos/swift/check_audio.py --device "$VISION_SIM"` 会检查原生渲染回调的声道顺序、容量、循环写入、补零和释放。macios 的 `EventProbe` 在实际场景预备并播放静音流，检查两条流的消费进度、重复连接拒绝、停止和静音 WAV 文件定时播放完成。

## 按名称写入 Reality 文件组件

从 visionOS 27 起，`EntityComponentSet.SetRepresentation` 接受带模块名的组件名称和 JSON 字符串。Swift 桥接会按 JSON 的结构编码这些数据，支持布尔值、带符号和无符号的 64 位整数、双精度浮点数、字符串、空值、数组和对象。使用标准 JSON 值，避免依赖自定义 Swift 编码策略。无效 JSON 和 RealityKit 拒绝的组件名会导致 `InvalidOperationException`。

```csharp
using var components = entity.Components;
components.SetRepresentation("MyApp.Cargo", """{"label":"火星🚀","sizes":[2,-5,4]}""");
await entity.WriteAsync(fileUrl);
```

[Apple 的组件写入说明](https://developer.apple.com/documentation/realitykit/entity/componentset/set%28qualifiedcomponentname%3Arepresentation%3A%29)要求名称和字段对应加载端的组件类型。写入不会向当前实体添加运行时组件。先在加载端注册同名的 Swift 组件，再读取文件。运行 `python3 ports/visionos/swift/check_component_data.py --device "$VISION_SIM"` 会为两个目标编译桥接代码，在模拟器里检查文件重新加载后的字段值和两类错误输入。macios 的独立 C# 窗口测试还会检查写出文件里的 UTF-8 数据。

## RealityKit 实体参数和角色移动

`Entity.Parameters` 的类型参数对应 Swift 的 `BindableData`。当前 SDK 声明的 10 种类型可用 `float`、`double`、`System.Numerics` 下的 `Vector2`、`Vector3`、`Vector4`、`Quaternion`、RealityKit 的 `Transform`、`bool`、`nint` 和 `string` 读写。请在主线程使用。下面的示例假设已有 `entity`。

```csharp
using var parameters = entity.Parameters;
parameters.Set("速度", 0.5f);
parameters.Set("heading", 0.25f, 0.875f);
using var heading = parameters.Get<float>("heading");
if (heading is { HasAnimatedValue: true })
    Console.WriteLine(heading.AnimatedValue);
parameters.Set<float>("heading");
```

每次读取返回独立的快照，参数不存在时返回 `null`。快照拥有读取到的 `Transform`，释放快照后不能继续使用这些变换。只传参数名会向 Swift 下标写入 `nil`。在本机模拟器里，RealityKit 仍可能保留旧值。空字符会令原生接口截断名称和文本，所以托管端遇到嵌入的 NUL 会拒绝写入。传给 `Set` 的两个值分别用于构造基础值和动画值，读回时以 RealityKit 当前状态为准。

在已加入场景且带有 `CharacterControllerComponent` 的实体上调用 `MoveCharacter`。位移用 `Vector3`，时间用秒，参考实体可传 `null`。返回的碰撞标志由调用者释放。碰撞回调中的 `CharacterControllerComponentCollision` 仅在回调期间有效。读取 `CharacterEntity` 或 `HitEntity` 会产生独立持有的实体，需要分别释放。模拟器用角色撞击静态障碍物，检查两个实体的标识、法线、侧面碰撞标志和回调释放。

## RealityKit 场景服务和写出选项

在主线程读取 `Scene.SynchronizationService`，可以将已有的服务赋回场景或用 `null` 清除。服务可按标识查找实体、查询所有者并向已知对等端转交所有权。模拟器可能没有同步服务。visionOS SDK 不提供可用的 `MultipeerConnectivityService` 构造路径。读写空服务的测试不能证明已完成跨设备同步。

从 visionOS 26 起，`Scene.AncestorSpace` 返回可空的上级坐标空间。通过 `AncestorSpace` 继续向上查找，或调用 `AncestorFromSpaceTransformFloat()` 和 `AncestorFromSpaceTransform()` 取得单精度和双精度变换。原生变换失败时抛出 `InvalidOperationException`。分别释放取得的服务、对等端、坐标空间和变换。

`EntityWriteOptions.Combine` 从 visionOS 26 起接受任意数量的写出选项，保留传参顺序。以下两个具体选项从 visionOS 27 起可用。结果拥有独立的 Swift 值，可以在输入释放后继续使用。

```csharp
if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 27)) {
    using var fast = EntityWriteOptions.PreferFastExport;
    using var quality = EntityWriteOptionsTextureQuality.Medium;
    using var compact = EntityWriteOptions.PreferSmallTextureFiles(quality);
    using var options = EntityWriteOptions.Combine(fast, compact);
}
```

## RealityKit 动画时钟

`AnimationClock.HostTimeClock`、`Scene.Timebase` 和 `Entity.DefaultAnimationClock` 都返回独立持有的 Core Media 时间源。用 `Seconds` 读取秒数，用 `RateRelativeToHost` 读取相对主机时钟的速率。释放读取结果不会停止原生场景。在模拟器中，两次读取场景时间基准的起算点可能不同。保留同一个对象来测量经过的时间。场景可按帧更新时间，即使瞬时速率为零也可能在下一帧读到更大的时间值。需要控制时间时，创建 `AnimationTimebase(seconds: 0, rate: 0)`，再用 `SetTime` 和 `SetRate` 调整它。

`Entity.PlayAnimation` 可以传入时钟，也可省略。带交接策略的重载将 `AnimationHandoffType` 放在动画资源之后。以下代码在主线程运行，`entity` 为已有实体。

```csharp
using var start = Transform.Identity;
using var end = Transform.CreateMatrix(System.Numerics.Matrix4x4.CreateTranslation(0.1f, 0, 0));
using var resource = AnimationResource.CreateTransform(start, end, 2);
using var timebase = new AnimationTimebase();
using var handoff = AnimationHandoffType.Default;
using var playback = entity.PlayAnimation(resource, handoff, startsPaused: true, clock: timebase);
timebase.SetRate(1);
playback.Resume();
```

`CreateTransform` 通过 RealityKit 生成线性变换动画。时间参数以秒计。模拟器里尚未加入场景的实体可能返回暂停的时钟。读回的时间不一定等于刚设置的时间源，也不能假设时间从零开始。默认时钟的读取直接反映 RealityKit 的返回值。需要明确指定某次播放的时钟时，可传入 `clock`。

## RealityKit 事件和视图附件

可用 `RealityView.CreateWithPlaceholderAndAttachments` 同时提供占位视图和多个 `Attachment.Create(id, view)`。视图创建时会复制附件值，ID 以 Swift 字符串的相等规则去重。只在同步的 make 和 update 中使用传入的 `RealityViewContent`、`RealityViewAttachments`。按 ID 调用 `attachments.Entity(id)`，未找到时返回 null。可用 `AsEntity()` 取得独立句柄，并通过 `content.Add(entity)` 挂到场景。读取 `ViewAttachmentEntity.Attachment` 不需要新版系统，写入时检查生成的可用性标注。

`content.Subscribe(SceneEvents.Update, callback)`、`scene.Subscribe(...)` 和 `scene.Publisher(...).Receive(callback)` 都返回托管订阅。保留订阅至观察结束，调用 `Cancel()` 或 `Dispose()` 停止接收。事件参数由 SDK 在同步回调返回时释放。需要长期持有实体或场景时，在回调内读取相应属性并单独管理返回的对象。可通过 `ComponentType` 和来源实体筛选组件事件。

在 `RealityView` 的 make 或 update 回调里，`content.Transform(from, to)` 可在 SwiftUI 布局空间与 RealityKit 场景或实体之间双向转换。下面的示例把一个以米为单位的场景坐标转到视图局部空间，再读回场景坐标。

```csharp
using var scene = SceneRealityCoordinateSpace.Scene;
using var local = LocalCoordinateSpace.Create();
using var point = content.ConvertPoint(new System.Numerics.Vector3(0.02f, 0, 0), scene, local);
var restored = content.Convert(point, local, scene);
```

从 RealityKit 出发时，可分别调用 `ConvertPoint`、`ConvertVector`、`ConvertSize`、`ConvertRotation`、`ConvertTransform` 和 `ConvertBoundingBox`。反向调用 `Convert` 时，C# 根据 Spatial 参数类型选择重载。点会受到原点平移的影响，方向向量不受平移影响。按轴对齐的包围盒经过旋转后可能扩大。请在主线程使用这些方法，及时释放返回的 Swift 对象。

主线程可通过 `content.Entities` 或 `IRealityViewContent.RootEntities` 操作实时集合。插入前会先枚举输入并检查当前范围，索引越界时抛出 `ArgumentOutOfRangeException`。读取的每个实体或迭代器需单独释放。

`RealityView.WithAnimation(animation)` 为 SwiftUI 的更新事务指定动画。在 update 中使用 `content.Animate` 应用该事务。未设置动画的事务可能跳过动画体。也可以对已加入场景的实体使用 `Entity.Animate(animation, body, completion)` 指定动画。动画体内抛出的异常会回到调用方。动画完成回调依赖原生场景中的实际播放，不能依靠完成回调释放所有资源。

## 宿主重点清单

[host-api.json](../host-api.json) 选择要优先检查的类型。范围随宿主依赖增加，不能用缩小清单来消除缺口。构建完成后运行 `python3 ports/visionos/host_coverage.py`。这会重新检查两类绑定，并在 `artifacts/obj/apple/visionos-host/` 生成 `coverage.md`、逐符号数据 `coverage.json` 和按类型归类的待绑定声明 `pending.md`。使用 `--reuse` 可在同一构建内复用刚生成的语言报告。使用 `--require-complete` 可拒绝存在缺口或未索引类型的结果。

按模块和符号标识符合并两个 Swift SDK。Objective-C 按真机头文件声明统计，包含高于最低部署版本的成员。手工接通的代理按 `lifecycle.json` 记录，单独的生命周期报告只统计方法。其他手工接口如果没有可核对的映射，仍留在待办。类型本身存在但没有可统计成员时，在 `typeOnly` 单独列出。新绑定仍需检查接口语义、版本保护和运行结果。

宿主检查默认对照 [host-baseline.json](../host-baseline.json)，也会独立核对[完整 Objective-C 导入基线](../bindings/baseline.json)。两份基线通过同一个 `--record` 命令推进。它按类型、适用目标和精确标识符保留已接通和待绑定的符号。删除重点类型、丢失未完成的声明、丢失目标或已接通成员退回待绑定都会报错。升级 Xcode 时需要检查被移除、重命名或弃用的声明，保留可复核的基线变更。每批验证通过后执行以下命令。

```sh
python3 ports/visionos/test_host_coverage.py
python3 ports/visionos/host_coverage.py --record
```

## 使用和检查 Spatial 构造器

### 区分射线方向、原始存储和恒等变换

Swift 构造器和底层结构体可能具有相同的名称和参数，却产生不同的结果。下面通过同一方向向量构造两条射线。常用的 `CreateOriginDirection` 继续返回归一化的方向，而 `CreateStored` 保存输入分量。

<!-- visionos-guide SpatialStorageGuide -->
```csharp
using SwiftBindings.Simd;
using SwiftBindings.Spatial;

using var origin = Point3D.CreateXYZ(5, -7, -1);
using var vector = Vector3D.CreateXYZ(2, 3, -5);
using var ray = Ray3D.CreateOriginDirection(origin, vector);
using var stored = Ray3D.CreateStored(origin, vector);
using var unit = ray.Direction;
using var original = stored.Direction;
Console.WriteLine($"归一化长度 {unit.Length}，原始坐标 {original.X}, {original.Y}, {original.Z}");

using var identity = AffineTransform3D.Create();
using var zero = AffineTransform3D.CreateZeroed();
Console.WriteLine($"默认值是恒等变换 {identity.IsIdentity}，零值是恒等变换 {zero.IsIdentity}");

using var rotation = Rotation3D.CreateQuaternion(new QuaternionD(2, -3, 5, -7));
Console.WriteLine($"存储的四元数 {rotation.Quaternion}");
```

`Angle2D`、`Rect3D`、`Pose3D`、`ScaledPose3D` 和 `Ray3D` 提供 `CreateStored`。要填充一块全零的变换或旋转存储，可在 `AffineTransform3D`、`ProjectiveTransform3D` 和 `Rotation3D` 上调用 `CreateZeroed`。零四元数不能表示有效旋转，通常应使用 `Rotation3D.Create()`。单精度版本的类名带 `Float` 后缀。请依照生成程序集中的平台可用性标注调用这些方法。

`Rotation3D.CreateQuaternion` 原样保存四个双精度分量，包括负零和 NaN 的位模式。它对应公开的结构体初始化器。同名的 Swift 扩展已弃用，编译器会优先选择该扩展。构建时通过独立的 Clang 辅助函数写入字段，并核对公开符号和存储过程。报告把这个单独的入口标为 `storage-binding`。示例采用非单位值测试存储，实际用于空间旋转时应传入单位四元数。

### 核对 Swift 调用与 Clang 存储

生成平台库后，在仓库根目录运行 `python3 ports/visionos/swift/check_collisions.py`。脚本分别读取两个目标的 Spatial 符号图、生成报告、静态库导出和编译器 SIL，写出 `artifacts/obj/apple/visionos-swift/spatial-initializers.json`。

当两个入口均通过编译和调用检查时，报告用 `separate-bindings` 标明两个独立的 C# 入口。每对记录会同时核查编译器实际调用的 Swift 函数或 Clang 辅助函数，以及底层初始化器的参数顺序或零值写入。对仍发生冲突的同名同参数构造器，`mapped-symbol` 表示编译器调用了已登记的 Swift 符号，`pending-symbol` 表示调用了仍在缺口清单中的符号。`unresolved` 表示没有找到唯一的匹配。报告只标明调用目标，不会把同名声明合并，也不会改变覆盖率。将另一个声明计作等价封装前，还需要单独验证其行为。

另一个仅供审计的编译步骤使用公开的 Spatial 头文件，在临时目录生成 Swift SIL，检查同名的底层构造器。它不会产生可链接的对象文件或替换 SDK 模块。报告中的 `storageProbe.symbol` 指明被检查的精确符号。只有编译器直接按参数顺序构造并返回结构体时，结果才记作 `memberwise`。只有能追踪到零值写入同一块存储并原样返回时，结果才记作 `zero-initialized`。无法证实的情形保留为 `unresolved`。零初始化不能直接当作恒等变换。

在与当前 Xcode 匹配的 visionOS 模拟器上运行 `python3 ports/visionos/swift/check_storage.py --device "$VISION_SIM"`，可比较单精度和双精度构造结果。这个独立测试只使用当前 SDK 的公开头文件和 Swift 模块。省略 `--device` 可只编译两个平台的探针。

`Ray3D` 的 Swift 构造器会把非单位方向向量归一化，底层结构体初始化保留原向量。例如 `(2, 3, -5)` 经过 Swift 构造后约为 `(0.324, 0.487, -0.811)`。`Rotation3D`、`AffineTransform3D` 和 `ProjectiveTransform3D` 的 Swift 默认值为恒等变换，底层零值不等价。检查器也会比较角度的符号位、矩形的有符号尺寸和位姿各分量。探针不会增加 SDK 覆盖率。

### SwiftUI AppStorage

[生成器](app_storage.py) 根据实际签名实例化 Bool、Int、Double、String、Data、URL、Date 以及以 Int 或 String 为原始值的 RawRepresentable。
对应的 C# 入口是 `StoredBool.Open`、`StoredInt.Open` 等，允许指定 `Foundation.NSUserDefaults`。Int 使用 64 位 long，Date 对应毫秒精度的 DateTimeOffset，URL 使用绝对 Uri。
`StoredOptionalString.Open` 等可选入口没有初始值。给它们的 Value 写入 null 会移除键。RawInt 和 RawString 对应生成器提供的 Swift RawRepresentable 类型。
请在主线程上使用这些对象，分别释放存储包装和它的 ProjectedValue。投影持有自己的 SwiftUI.Binding 引用。
每个初始化重载都由 SIL 核对调用的函数，两个通用属性按原始符号 ID 各计一次。

```csharp
using var name = SwiftBindings.SwiftUI.StoredString.Open ("displayName", "访客");
using var edit = name.ProjectedValue;
edit.Value = "来宾";
```

### SwiftUI SceneStorage

`SceneStoredBool.Create` 等工厂将同一组 18 种值和可选值放入 SwiftUI 场景。使用场景自己的键，不接受 UserDefaults。
在主线程运行回调。参数仅在回调期间有效，跨回调使用时调用 `Copy ()`，或取独立持有的 `ProjectedValue`，用完分别释放。
在回调返回后更改值，避免在生成视图的过程中写回状态。

```csharp
using var content = SwiftBindings.SwiftUI.SceneStoredBool.Create ("isOpen", false,
    flag => SwiftBindings.SwiftUI.Text.CreateVerbatim (flag.Value ? "展开" : "收起"));
return SwiftBindings.SwiftUI.VisionApplication.Main (content);
```

项目设置 `<VisionOSAppHost>SwiftUI</VisionOSAppHost>` 后可使用此入口。
StorageProbe 在 SwiftUI 原生场景验证副本与 Binding 双向写入和两次重绘。
WindowProbe 在 UIKit 嵌入的 UIHostingController 验证初值和回调释放，该环境下未观察到写入后的重绘。
没有验证跨进程重启后的场景恢复。

### RealityKit Model3D

[Model3D 工厂](model_views.py) 接收文件 URL、资源名与 Bundle、EntityConfigurationCatalog 与可选配置字典，或已加载的 Model3DAsset。
工厂在主线程上返回 SwiftUI.AnyView。FromUrlPhase 等重载接收事务及加载阶段回调，可读取 Model 和 Error。
FromUrlContent 等重载将模型内容和占位内容分别交给 C# 构建。已加载的资源不需要占位视图。
每个闭包的结果都在 Swift 端具体化为 AnyView，使用 Swift 编译产物核对初始化重载。

```csharp
using var url = Foundation.NSUrl.FromFilePath (path);
using var content = SwiftBindings.RealityKit.Model3D.FromUrlContent (
    url, model => model.Resizable (true),
    () => SwiftBindings.SwiftUI.Text.CreateVerbatim ("正在加载"));
```

回调参数仅在调用期间有效。模型回调可以直接返回收到的模型，桥接层会在释放参数前复制视图。
从阶段读取的 Model 是独立对象，使用后应释放。Error 以 Foundation.NSError 形式提供。
回调可在工厂返回后重复执行，避免捕获长期持有视图的宿主对象。

### 数值输入

[numeric_fields.py](numeric_fields.py) 按照 SDK 的 TextField 初始化签名生成 18 个重载。
CreateNumber 和 CreateOptionalNumber 将 ParseableFormatStyle 具体化为 Double 的系统数字样式，分别接收 NumberBinding 和 OptionalNumberBinding。
CreateFormattedNumber 使用 Double 和调用方提供的 NSNumberFormatter。标题可使用字符串、本地化键、本地化资源或标签构建闭包。
编辑状态和提交回调对应带有这些参数的 NSNumberFormatter 重载。使用没有提示文本的四参数 string 重载时，请用命名参数 `prompt: null` 区分不同闭包。

```csharp
using var number = new SwiftBindings.SwiftUI.OptionalNumberBinding (null,
    value => Console.WriteLine (value));
using var field = SwiftBindings.SwiftUI.TextField.CreateOptionalNumber ("高度", number, null);
number.Value = 1.75;
```

请在主线程上使用并释放绑定。视图会持有原生可观察状态，托管侧读写通过 Double 的位模式传值，空值与零分开处理。
这些重载只覆盖上述具体类型。其他 ParseableFormatStyle 实现和任意 V 类型仍须额外的泛型实例化。

### 纯文本编辑器与选区

`SearchSelectionBinding` 持有一个 StringBinding 和对应的 SwiftUI.TextSelection。
`ViewFactory.CreateTextField` 与 `ViewFactory.CreateTextEditor` 共用这个对象。选区编辑器的版本由 SDK 中 TextSelection 的实际可用性决定。
`AnyView.SearchSelection` 仍需单独满足搜索修饰器的版本要求。带属性文本和 AttributedTextSelection 属于独立重载。

```csharp
using var input = new SwiftBindings.SwiftUI.StringBinding ("风🌏雨");
using var selection = new SwiftBindings.SwiftUI.SearchSelectionBinding (input);
selection.Value = [1..3];
using var editor = SwiftBindings.SwiftUI.ViewFactory.CreateTextEditor (selection);
```

用 System.Index 和 System.Range 表示 UTF-16 偏移，由 Swift 验证完整字符边界。文本编码变化时原选区失效。
TextSelection.CreateInsertionPoint、CreateRange 和 CreateRanges 可单独构造值。TextSelectionIndices.Selection 和 MultiSelection 构造相应的枚举关联值。只对创建时的同一份文本使用索引。

### SwiftUI Stepper

[steppers.py](steppers.py) 按签名生成 Stepper 初始化方法。标题可用普通字符串、本地化键、
本地化资源或托管标签构造器。Create 接受可空的加减回调，CreateNumber 使用 Double 的 NumberBinding，
CreateFormattedNumber 固定使用 FloatingPointFormatStyle<Double>.number。后两者可选闭区间，
调用前检查有限数值和上下界。格式、数值类型和标签采用这些具体特化。
模拟器逐一挂载控件、核对自定义标签、状态更新和取消挂载后的释放。未模拟点按加减按钮。

### RealityKit 实体集合

[实体集合生成器](entity_lists.py) 把 Entity.ChildCollection 包装为 EntityCollection，
修改会同步反映在实体层级。独立的 EntityList 实现 Swift 集合下标、插入序列和按下标移除两个修改原语，
其余七个操作直接调用 RealityKit 的默认实现。双端 SIL 审计分别核对协议分派的参数类型和扩展实现的原生符号。
AppendRange、InsertRange 和 ReplaceAll 在进入 Swift 前枚举一次 IEnumerable<Entity>。
RemoveWhere 的参数只在回调内有效，回调中禁止修改同一层级。异常在返回托管端后重新抛出，
实时子实体集合遵循原生操作的修改语义。ToArray 返回的每个实体包装都由调用方释放。

### 其他框架提供的 SwiftUI 修饰符

在主线程调用 `SwiftBindings.SwiftUI.AnyView` 的实例方法。每次调用都会返回一个独立持有的视图。
例如 `using var input = content.HandlesGameControllerEvents(gamepad);` 接受
`SwiftBindings.GameController.GCUIEventTypes.Gamepad`。创建并用完该参数后也要释放它。
`ChartLegend(position, alignment, spacing)` 的后两个参数允许传入 `null`。
`PhotosPickerSearchTextString(null)` 清除搜索条件，空字符串仍按实际字符串传递。

`platform.json` 中的 `frameworkModifiers` 决定扫描哪些扩展模块。
只投射双目标声明一致且已有参数封送方式的重载。逐符号清单保留扩展定义所在的框架，
用编译器 SIL 复核目标重载。示例的调用记录只验证修饰器构造和托管，不代表实际连接手柄、
启动相机、访问照片库或完成商店交易。

### SwiftUI 标签页修饰符

[TabContent 生成器](tab_modifiers.py) 为 Tab、StringTab、OptionalStringTab 保留各自的选择类型。
三组公开成员使用同一条 Swift 包装函数。DLL 审计检查三条调用路径和版本保护，SIL 审计检查具体重载。
DefaultVisibility 与 CustomizationBehavior 接受零至三个布局位置。标签、提示、输入别名、帮助、徽标支持
对应的文本和本地化重载。ContextMenu、SectionActions 和 SwipeActions 是同步内容构造器。
模拟器检查构造器调用和异常、标签页挂载、切换及释放。未模拟 VoiceOver 播报和用户手势。

### Spatial 与 SIMD 转换

[转换生成器](spatial_simd.py) 根据 SIMD3、SIMD4 扩展的精确符号选择单精度或双精度，
对每个入口检查 Swift 编译器实际选择的转换。SpatialConversions 的扩展方法输出
System.Numerics 或 SwiftBindings.Simd 值。跨 ABI 只传标量分量，三分量向量没有额外填充字段。
矩阵的 C0 到 C3 表示 Swift 的列，System.Numerics.Matrix4x4 按 .NET 的行向量约定写入。
FromPackedVector 调用原生四分量初始化方法。RotationAxis3DFloat 的可变轴分量公开为
ComponentX、ComponentY、ComponentZ，静态 X、Y、Z 保留原意。

### StoreKit

SwiftBindings.StoreKit 从两端 SDK 的公开类型发现可映射的成员，保留各版本的可用性检查。
同步属性、枚举、原始值和可表示的异步函数使用同一套 Swift 生成器。模拟器只读取支付能力、
取当前 Storefront 和更新序列，检查产品、订阅、所有权、平台和环境的原始值与周期排序。
未登录时允许 Storefront 为空。测试不发起交易、请求登录、修改订阅或打开支付链接。
需要验证交易签名或处理异步序列的成员按各自实际的映射状态列在完整报告中。

### 共享活动、桌面游戏与计算图

GroupActivities、CoreTransferable、GameKit、MusicKit、TabletopKit、ComputeGraph 和 USDKit 使用按框架发现的公开类型。
TabletopKit 中的 TableState、EquipmentCollection、EquipmentStateCollection 和 CounterCollection 不可复制。
[检查程序](move_only.py) 在每套 SDK 的公开 Swift 接口中验证这些声明。它们不能放入现有的可复制值容器，
相关成员以 noncopyable-type 记录为缺口。升级 SDK 后若所有权约束发生变化，需要重新检查这些排除项。
模拟器使用本地元数据、标识符、类型和枚举值，不启动共享活动、媒体授权、多玩家会话或网络请求。

### Metal 与应用服务

Metal 的 Swift 接口在两个目标上的可用性有差异。[签名比较](paired_swift.py) 以稳定的符号 ID
配对，逐组比较声明、类型、参数和系统版本。同一个 Objective-C 选择器可同时导入回调和异步重载。
仅在一侧可用或有差异的声明继续留在原目标的缺口清单中。生成器仍需通过两端的实际编译和托管接口比较。

AVKit、MetalKit、Metal、GameController、AudioToolbox、Network、WeatherKit、CoreLocation 和 CoreSpotlight
使用公开类型发现。模拟器检查值转换、位置更新配置、手柄按键、音频通道、网络地址及天气枚举等本地操作。
测试不会申请定位权限、发起网络请求、写入搜索索引或连接外设。
原生 GroupActivityMetadata 的 JSON 保留 supportsContinuationOnTV，省略本地显示的标题、副标题与活动类型。测试将内存读写和编码检查分开。
模拟器的 USDKit 原生对照程序报告 Sdf 类型注册失败，float 和 double 均为空且相等。这两个类型常量和相等比较仍为未验证。维度测试使用独立的 TupleDimensions，检查标量、向量和矩阵的分量数及比较结果。

每个目标的 coverage.json 中，targetComparison 单列两端独有声明、同 ID 签名变化及同 ID 多重载。
以 SDK 27.2 为例，Metal 的 moveTextureMappings 首个参数标签有差异，textureID 仅在模拟器出现。
MTLDevice 的 newComputePipelineStateWithDescriptor:options:completionHandler: 同时有 async 和回调形式，
两端一致。协议接收者和反射结果仍需支持，比较通过本身不计作绑定或实测。
当同一 Objective-C 选择器导出回调和异步属性时，按模块、标识和实际生成的名称匹配 Swift 声明。GameKit 的 hasPendingGameActivities 属于这种情况。同一个选择器只计一次，异步属性成功不表示回调形式已支持。

### 其他系统框架与命名

从 TipKit、Charts、SwiftData、BackgroundAssets、FoundationModels、CreateMLComponents、CoreText、Combine、CoreGraphics、CoreMIDI、TabularData、ImageIO、Contacts、VideoToolbox、MediaPlayer、QuartzCore、PaperKit、MetricKit、WidgetKit、VisionKit、CoreMotion、NowPlaying、DataDetection、LocalAuthentication、LiveCommunicationKit、ShazamKit、PermissionKit、ImagePlayground、MatterSupport、SharedWithYou、ExternalAccessory、MessageUI、CoreAudio 的公开 Swift 类型发现成员。
LiveCommunicationKit.Handle 使用托管名称 HandleValue，以免覆盖包装器持有的 Handle。
跨模块的 Attachment 使用 RealityKit 限定，避免与 FoundationModels.Attachment 混淆。
VideoToolbox 也按两套 SDK 配对。模拟器使用本地时间线、通信标识、帧率、运动向量和枚举，
不发起通话、申请硬件权限或运行模型推理。

### Objective-C 导入名称与 Swift 重载

WebKit、NaturalLanguage、SceneKit、SpriteKit、Vision、MapKit、AuthenticationServices、Speech、HealthKit、HomeKit、PassKit、MetalPerformanceShadersGraph、NetworkExtension、CoreML、ModelIO、Photos、PDFKit、FileProvider、GameplayKit、EventKit、CallKit、QuickLook 使用公开 Swift 图中的当前拼写。
当同一接收者和选择器同时给出合成旧名及现行名称时，仅让后者进入生成器。
如果一个类工厂只给出合成初始化器，且同一接收者仅有一个参数类型完全匹配的实例初始化器，
将其作为排查线索。被排除的拼写仍以 alternate-selector-spelling 记录在 notGenerated，
canonicalCandidate 指向可核对的候选 ID。不会因此算作已绑定。模拟器只在本地检查页面属性、
坐标变换、向量构造和类型值，不加载网页、请求健康或相册访问、启动语音识别或建立网络隧道。

### 媒体框架中的所有权与访问器

AVFAudio、AVFoundation、CoreImage、CoreVideo、CoreMedia 和 Observation 使用按目标检查的公开类型。
音频的 ChannelData 和 MutableChannelData 不能逃逸借用范围，不能把它们放入普通的托管包装器。
CVMutablePixelBuffer、CMMutableDataBlockBuffer 与 ObservationTracking.Event 不可复制。
[类型检查](move_only.py) 从每侧 SDK 的 Swift 接口验证这些限制。只读像素缓冲区复用 ARKit 的现有包装器。

[属性检查](overlay_getters.py) 保留 AVError.device 与 mediaType 的旧字符串形式为缺口，
当前 Swift 导入已废弃这两种签名。AVSampleBufferVideoRenderer.presentationTimeExpectation
仅能写入，生成只写属性。若 SDK 的这些约束有变化，构建会要求复核。
本地检查语音文本、空间音频参数、媒体时间和图像区域，不播放音频、不采集麦克风或相机数据。

宿主清单以框架和符号 ID 合并 Swift 与 Clang 的同一选择器。原有原生证据不变，
swiftImport 保留 Swift 拼写、绑定或缺口。两份语言索引继续分开统计。
比较首次新增的 Swift 框架时，只有目标、声明、状态及实际导出均与独立 Swift 报告相同的新增宿主成员
才能随同框架加入。既有成员、目标和可用性仍受回退检查。

### UIKit 和其他 Swift 覆盖层

UIKit、CoreData、CloudKit、Accessibility、PhotosUI 和 Intents 按框架发现公开声明。
例如 UIWindowScene.ResizingRestrictions 和 UIWindowSceneResizingRestrictions 的原生类型及 ID 不同。
遇到这些重名类型时，用下划线区分嵌套类型，保留原有的扁平名称。
AXCustomContent.Importance 的 Swift 包装器与 SwiftUI 修饰符使用的枚举分别处理。

[只写属性](write_only.py) 仅用于两侧 SDK 均确认无 getter 的 UIScrollView.scrollIndicatorInsets 和
AVSampleBufferVideoRenderer.presentationTimeExpectation。检查公开头文件或 Swift 接口、原生赋值、
公开属性元数据、托管方法体和 Swift 入口点。额外的模拟器原生验证不算作 C# 调用实测。
WindowProbe 另行检查 UITextView 的内边距、按钮和列表配置、窗口尺寸限制及重名类型。

### Foundation 的值类型与目标差异

在 SwiftBindings.Foundation 中，Date、Data、URL 等值由 Swift 持有。为保证原地操作写回原值，
Foundation 自身的参数保留 Swift 类型，跨框架的现有 Objective-C 参数约定保持不变。
WindowProbe 对 Date 和 IndexPath 的赋值运算、DateInterval 交集、非整小时时区、
Data 的插入和编码以及带转义的 URL 路径做行为检查。

两端 SDK 的 NSPort.h 将 NSSocketPort 放在条件编译区中。共享程序集只投影两端声明一致的成员，
差异随 targetComparison.Foundation 输出。NSMutableArray 和 NSMutableDictionary 的旧
init(contentsOfURL:) 仍列在缺口中，升级 SDK 时重新核对。

### 系统框架和服务

WindowProbe 覆盖 FilePath 的 Unicode 路径规范化和编码、DispatchTime 计算、
XPC 空容器、ObjCBool、WordPair、原子加载顺序及压缩算法标识往返。
系统服务的账户、权限、扩展宿主、跨进程通信和实际压缩任务需要另行验证。

Swift 的 System 模块投影为 SwiftBindings.AppleSystem，以免遮蔽 .NET 的 System 命名空间。
符号图仍以原名读取，桥接编译和 SIL 检查使用同一个模块别名，区分 RealityKit.System 协议。

### 字符串数组

平台 API 的 [String] 和 [String]? 分别投影为 string[] 和 string[]?，逐元素按显式长度传递 UTF-8。
可选数组在过桥时保留 nil 和空集合的区别，各框架仍有自己的归一化行为。
在 27.2 模拟器上 PDFActionResetForm.fields 读回空数组，CSSearchableItemAttributeSet.keywords
在写入空数组后读回 nil。异步调用在启动任务之前捕获 Swift 值，返回的数组由托管端读取后释放。
运行记录区分 Swift 导入与同一 Objective-C 符号的直接 bgen 调用。
