# 在 Apple Silicon Mac 上使用 visionOS .NET SDK

从已解压的离线 SDK 根目录打开新的 bash 或 zsh 会话，运行以下命令。首次安装需要与包内说明匹配的 .NET SDK 和带 visionOS 的 Xcode。每次更换终端后，在同一目录重新执行 `source` 即可使用已安装的工作负载。

```sh
python3 visionos-macios/bootstrap.py --output "$PWD/cli"
source "$PWD/cli/activate.sh"
dotnet workload install visionos --source "$VISIONOS_WORKLOAD_FEED" --skip-manifest-update
dotnet workload list
dotnet new visionos -n HelloVision
dotnet build HelloVision -c Release -r visionossimulator-arm64 -o out/sim
dotnet publish HelloVision -c Release -r visionos-arm64 -p:EnableCodeSigning=false -o out/device
```

`net11.0-visionos` 项目自动引用 `Microsoft.visionOS.dll`。可在离线包内打开 `api/visionos-api.html` 查看宿主成员、适用版本和调用限制。

## 27.3.295 的构建环境

这版使用 Xcode 27.3、visionOS 真机和模拟器 SDK 27.3（24N308）以及 arm64 .NET SDK 11.0.101。绑定生成器使用 [macios 27.3.11109](https://github.com/dotnet/macios/releases/tag/dotnet-11.0.1xx-xcode27.3-11109) 的宿主工具。运行时源码仍基于 .NET 11.0.0。构建源码时还需要 11.0.0 引用包和工作负载集 11.0.101.2 中的 macOS 或 iOS 工作负载。

安装离线包前，在应用项目目录核对 `dotnet --version`、`xcrun --sdk xros --show-sdk-build-version` 和 `xcrun --sdk xrsimulator --show-sdk-build-version`。应用使用的模拟器运行时可以与编译 SDK 版本不同。切换 Xcode 或 .NET SDK 后，应选用对应版本的工作负载，或用新环境重新构建两个 RID。旧版包保留的工具链记录不会随宿主升级自动改变。

StoreKit 在 visionOS 27.3 中弃用了 `Product.SubscriptionInfo.PricingTerms` 的 `billingPrice`、`billingDisplayPrice` 和 `commitmentInfo`。工作负载保留这三个属性及其 26.4 最低版本限制，为 27.3 添加弃用提示。新代码可使用 `pricingModel`。

## 从源码构建的工作负载如何发布 IPA

以下行为适用于包含 IPA 导出改动的工作负载。此前的 Preview 1 仅生成 `.app`。

| 在新建项目目录中执行 | 结果 |
| --- | --- |
| `dotnet build` | 在模拟器构建目录生成 `.app` |
| `dotnet run` | 构建并启动模拟器应用 |
| `dotnet publish` | 默认选真机，签名成功后发布 `.ipa` 和 `.app.dSYM` |
| `dotnet publish -p:EnableCodeSigning=false` | 发布未签名的真机 IPA 和调试符号 |
| `dotnet publish -p:EnableCodeSigning=false -p:BuildIpa=false` | 仅发布调试符号，未签名的 `.app` 留在构建目录 |

以上面的 HelloVision 为例，真机应用位于 `bin/Release/net11.0-visionos/visionos-arm64/HelloVision.app`。发布目录默认是同级的 `publish/`，可用 `dotnet publish -o` 单独指定。发布时不会把 `.app` 复制到该目录。模拟器需用 `dotnet build -r visionossimulator-arm64`，模拟器 RID 不能用于 `publish`。

真机发布默认打开 `BuildIpa`。可用 `IpaPackageDir` 和 `IpaPackageName` 设置文件位置和名称，或用优先级更高的 `IpaPackagePath` 指定完整路径。真机 `build` 显式指定 `-p:BuildIpa=true` 时，IPA 默认与 `.app` 同目录。

IPA 内的 `Payload/<应用名>.app` 和构建目录中的应用签名状态一致。调试符号默认保留在构建目录，并复制到发布目录。用 `CopyDSYMToPublishDirectory=false` 关闭复制，`IpaIncludeSymbols=false` 排除 IPA 内的 `Symbols/*.symbols`，`NoDSymUtil=true` 跳过符号生成。

默认要求签名。当前 visionOS 工具链需要显式提供签名身份及文件路径，无法自动选择描述文件。**未签名 IPA 不能直接安装到设备。** `CodesignKey=-` 仅用于测试临时签名。

为应用准备匹配 `ApplicationId` 的签名身份、描述文件和权限文件后，可用以下命令签名。签名失败会终止发布。

```sh
dotnet publish -p:EnableCodeSigning=true \
  -p:CodesignKey="$SIGNING_IDENTITY" \
  -p:CodesignProvision="$PROFILE_PATH" \
  -p:CodesignEntitlements="$ENTITLEMENTS_PATH"
```

创建应用时请选用运行时源码树以外的目录。`NativeAOT_Apple/Directory.Build.props` 为编译运行时关闭了 `MSBuildEnableWorkloadResolver`。如果把应用建在这个目录或其 `artifacts` 子目录下，即使已安装工作负载，发布时也可能收到 `NETSDK1139`。

## 从源码构建应用 SDK

这里保存相对 dotnet/macios 的完整源码差异，包含 bgen 修改、静态注册器、平台绑定、模板、覆盖率基线和测试。NativeAOT 的运行时仍由本仓库提供。上游许可证见 [LICENSE.macios](LICENSE.macios)。

在 NativeAOT_Apple 根目录运行下列命令。目标目录必须尚不存在。脚本从官方上游获取固定的 .NET 11 提交，在新目录中创建本地 `codex/visionos` 分支，应用补丁并校验完整 Git 文件树。变更保留在暂存区，脚本不会改动其他仓库，也不会推送。

```sh
python3 ports/visionos/macios/source.py restore ../macios-visionos
```

建议像上例一样把两个仓库放在同一父目录下，避免外层仓库的 MSBuild 文件影响项目。探针项目带有独立的 `Directory.Build.targets`，用于隔离外层运行时仓库的构建目标。

已有包含上游基线的本地 macios 克隆时，可以用下面的命令代替联网还原。脚本只从指定克隆获取清单记录的提交，忽略工作区的未提交改动。获取、应用补丁和校验均在临时目录完成，失败后可使用同一目标目录重试。

```sh
python3 ports/visionos/macios/source.py restore ../macios-visionos --from-local ../macios
```

在安装了匹配的 .NET SDK、Apple 主机构建工具和两套 visionOS SDK 的 Apple Silicon Mac 上运行以下命令。将 `VISION_SIM` 设为已启动的 visionOS 模拟器 UDID。[Versions.props](../../apple/Versions.props) 设定运行时版本、最低系统版本和原版工作负载修订号。还原的 `visionos/manifest.json` 固定 macios 基线和独立的应用工作负载修订号。两个包都从 Xcode 读取 SDK 版本，修订号可以不同。

```sh
export VISIONOS_RUNTIME_ROOT="$PWD"
python3 ports/apple/build.py
python3 ports/visionos/sdk/install.py --macios
cd ../macios-visionos
python3 visionos/check.py "$VISION_SIM" --standalone
python3 visionos/workload.py
```

`--macios` 只准备给 macios 构建使用的运行时、Swift 静态库和绑定源码。扩展的 Swift 接口引用了 macios 提供的 Objective-C 类型，后续由 macios 将它们一起编译到 `Microsoft.visionOS.dll`。此时还不能直接激活暂存目录。

在还原的 `visionos/README.md` 中可以找到私有 CLI 的安装命令、独立项目的双目标发布和 WindEngine 回归步骤。构建产物和测试截图留在本地。

## 独立 C# 示例

[Text Transfer](TextTransfer) 在一个 UIKit 窗口里展示可拖动的 SwiftUI 卡片和文本输入框。可使用原生按钮验证异步文本传输，也可手动检查拖动预览和输入框接收。

[Component Wave](ComponentWave) 在体积窗口中每帧写回 RealityKit 组件，并从实体读回变换进行验证。[Material Gallery](MaterialGallery) 在相同网格和颜色上展示三种材质。两者都使用 SwiftUI 附件，可以在仓库外直接发布。

安装并激活私有 CLI 后，在 NativeAOT_Apple 根目录运行以下命令，检查 [Swift 绑定指南](../swift/README.md) 中的独立示例。脚本用已安装的模板逐个创建临时项目。先运行不指定 RID 的 `dotnet build`，检查回调中的平台可用性，再构建模拟器应用并发布真机 IPA，检查签名、平台标识和自动引用的程序集。

```sh
python3 ports/visionos/macios/check_guides.py ../macios-visionos --archive
```

加上 `--archive` 后，所有示例通过发布检查时才会在 macios 的 `visionos/obj` 下生成 `SwiftExamples-<工作负载版本>.zip`。包内仅含说明、项目文件、示例源码和模板资源。省略该选项可以只执行验证。

如需单独回归 RealityKit 三叶结和立体文字，下面的命令会在两个发布目标核对立体窗口角色，用临时标识安装模拟器应用并检查网格生成日志，最后卸载示例。截图和日志保存在 macios 的 `visionos/obj/volumes-<工作负载版本>`，不会覆盖完整示例归档。

```sh
python3 ports/visionos/macios/check_guides.py ../macios-visionos --volumes "$VISION_SIM"
```

要验证 SwiftUI 工具栏的交互，选择一台已启动的 visionOS 模拟器，确保测试时没有其他应用抢占前台。在激活私有 CLI 后执行以下命令。脚本使用独立标识安装临时 C# 示例，使用 XCUITest 点按 Archive，检查样式从未按下切换到按下再恢复，并确认 C# 操作只触发一次，最后卸载示例与测试运行器。

```sh
python3 ports/visionos/macios/check_toolbar.py ../macios-visionos --device "$VISION_SIM" --screenshot ToolbarGuide.png
```

用 `--uikit` 检查 `dotnet new visionos` 生成的原始 C# 模板。测试只在发布命令中指定临时应用标识。XCUITest 连续点按原生按钮，确认按钮文字从 `Tap to count` 依次变为 `Count 1` 和 `Count 2`。

```sh
python3 ports/visionos/macios/check_toolbar.py ../macios-visionos --device "$VISION_SIM" --uikit --screenshot HelloVision.png
```

验证 `BoolBinding` 时，XCUITest 连续点击两次开关，同时检查原生值是否从 0 变为 1 再回到 0，以及应用是否按顺序收到且仅收到两次 C# 回调。

```sh
python3 ports/visionos/macios/check_toolbar.py ../macios-visionos --device "$VISION_SIM" --toggle
```

如需验证滚动列表，在同一台模拟器上单独运行色谱示例。XCUITest 向上滑动后，脚本检查 C# 收到的可见 ID 范围是否从顶部移向尾部。

```sh
python3 ports/visionos/macios/check_toolbar.py ../macios-visionos --device "$VISION_SIM" --scroll --screenshot ScrollGuide.png
```

检查排序和选择回调时，在 NativeAOT_Apple 中运行下面的命令。需要先构建平台桥接库、激活对应的私有 CLI，并启动 visionOS 模拟器。测试在临时应用中链接一份带弱引用观察点的 Swift 桥接代码，使用 SwiftUI 公开的排序目标构造器验证移动、追加、跨集合、空标识符和回调释放。它不会更改安装的 SDK。此检查没有注入系统拖放手势，也没有创建系统专用的 `DropSession`。

```sh
python3 ports/visionos/swift/check_reorder.py --device "$VISION_SIM"
```

在可独立编译的 C# 代码块上方紧接一行 `<!-- visionos-guide ReadingGuide -->` 就可以添加示例。每段示例使用不同的项目名。立体窗口使用 `<!-- visionos-guide MeshKnotGuide Volumetric -->`，生成的项目会把 `VisionOSAppHost` 设为 `SwiftUI`，把 `VisionOSDefaultSceneRole` 设为 `Volumetric`。

## 组装离线 SDK

在 macios 目录完成上面的 `visionos/check.py` 和 `visionos/workload.py` 后，将 `ARCHIVE` 设为后者输出的工作负载 ZIP 路径。运行以下命令，验证独立安装、两个目标的发布和模拟器行为。全部通过后会生成应用示例源码包。

```sh
python3 visionos/check_workload.py "$ARCHIVE" --device "$VISION_SIM"
```

回到 NativeAOT_Apple 根目录，使用同一版本的私有 CLI 完成 `check_guides.py --archive`。随后运行以下命令。

```sh
python3 ports/visionos/macios/assemble.py ../macios-visionos
```

默认输出为 macios 目录下的 `visionos/obj/visionOS-<版本>-osx-arm64.zip`，可以用 `--output` 指定其他目录。脚本核对工作负载、平台 DLL、两个目标的运行时文件和示例源码。它还会生成可离线搜索的宿主、Swift 和头文件索引。传入 `--previous <上一版解压目录>/api` 可在同一 SDK 和部署目标下检查导出回退并标记新增映射。

加上 `--verify`，脚本会把新包解压到路径含空格的临时目录，校验文件并安装独立的 CLI。它会构建 Text Transfer、Component Wave、Hosted 和 EnvironmentTextGuide，向两个目标发布并检查签名、平台和实际引用的程序集。任一步失败都会保留原有压缩包。

在解压后的版本目录运行 `shasum -a 256 -c SHA256SUMS` 校验文件。按照根目录的 `README.md` 安装并发布示例。整个组装过程只写本地文件。

## 维护

[source.json](source.json) 由脚本读取 macios 已提交的构建配置生成，记录上游基线、实验源码提交、完整 Git 文件树和补丁校验值。源仓库的增量提交历史仍保存在本地分支。只要已有仓库包含基线对象，即可用独立的临时索引检查还原结果，无需切换分支。

```sh
python3 ports/visionos/macios/source.py verify ../macios
```

在 macios 分支完成修改、提交和验证后，执行 `python3 ports/visionos/macios/source.py export ../macios` 更新源码差异、校验值和许可证。导出只读取指定仓库的 HEAD。提交更新前应核对改动范围。

## 离线检索应用宿主 API

在 NativeAOT_Apple 根目录执行以下命令，以 macios 宿主检查生成的清单构建一个可在浏览器本地打开的 HTML 文件。

```sh
python3 ports/visionos/macios/catalog.py ../macios-visionos/visionos/obj/host/coverage.json ./visionos-api.html
```

用原生名称、精确标识符或 C# 方法名搜索。展开一项可查看适用目标的原始声明、绑定要求和缺口原因。页首的比例始终针对清单中所有宿主成员。任何适用目标尚未映射时，该成员仍计入缺口。平台中未选入宿主范围的 API 不计入分母。

加上 `--previous 旧版清单路径` 可以筛选新增映射。两份清单需要来自同一版 Apple SDK，并使用相同的部署下限、成员标识符和适用目标。对比工具会拒绝范围不同的清单。泛型特化按清单记录的声明显示，具体支持范围请查阅 [Swift 绑定说明](../swift/README.md)。

## 离线检索 Swift 框架成员

使用 `--swift` 时，输入目录为 macios 的 `visionos/obj`。它必须包含两个目标的 `swift-inventory.json` 审计结果。也可使用保存了两份 `<rid>.swift.json` 的验证归档目录。同一命令的 `--previous` 参数也接受这两种目录。

```sh
python3 ports/visionos/macios/catalog.py --swift ../macios-visionos/visionos/obj ./visionos-swift.html
```

这份索引列出 SwiftUI、RealityKit、ARKit、Spatial 和 UniformTypeIdentifiers 的符号图中可用且未弃用的公开成员，包括未进入宿主清单的类型及成员。精确符号按两个目标的并集去重。只在真机或模拟器出现的成员可以用目标筛选。选择待绑定后，还可以搜索 `generic`、`unselected` 等具体原因。两种索引有重叠，不能把统计结果相加。

## 离线检索 C 和 Objective-C 头文件

在 macios 审计完成后使用 `--headers`。输入目录中的 `inventory.json` 记录 Clang 声明和平台 DLL 的导出证据。

```sh
python3 ports/visionos/macios/catalog.py --headers ../macios-visionos/visionos/obj ./visionos-headers.html
```

这个视图按框架与 Clang 符号 ID 合并两个目标。它按产物审计 bgen 导出、原生函数和常量的调用点，以及枚举类型、字段、原始值和可用版本。分母包括选定头文件的公开声明。列在 `visionos/enum-frameworks.json` 的额外框架加入枚举及其成员。`visionos/field-frameworks.json` 进一步指定其中哪些框架还要扫描全局变量。不可用和已弃用的声明单独保留。兼容旧签名所需的已弃用类型也不计入。可按声明种类筛选。遇到没有直接导出的成员，请同时查看宿主索引中的专用封装和 Swift 索引中的映射。

枚举值由两套 SDK 的 Clang 分别求值，同时验证底层位宽和符号。生成器优先使用 macios 的同名枚举和成员名，保留已发布的托管名称。基础类型有冲突的旧成员会标注 `enum-storage-mismatch`。对于 NSString、CFStringRef 和数值常量，两个目标须就类型和版本达成一致。模拟器会遍历字符串常量，并抽查部分数值与枚举。编译验证不能证明这些框架的运行时行为。

全量对照请使用主目录说明中的 `sdk_index.py` 和 `sdk_report.py`。它们单独列出各模块的公开符号，包含尚未进入平台生成器的框架。重导出的同一 Clang ID 可能在几个模块出现。请分别读取各语言和目标的统计。

### 在窗口内使用文本、音频与纹理

`UITextView` 支持 `UITextInput` 的富文本范围操作。文本偏移量使用 UTF-16 单元，调用 `GetTextRange` 时使用同一编辑器提供的起止位置。委托类型需标记 `[Register]` 并在使用期间保持强引用。`RegistrarProbe/DeviceDelegates.cs` 还演示了如何从书写工具回调返回 `NSValue[]` 和空数组。

`AVAudioFormat` 和 `AVAudioPcmBuffer` 可以在不请求麦克风权限的情况下创建和检查 PCM 缓冲区。`UNUserNotificationCenter.GetNotificationCategories` 读取应用的通知分类，测试不会修改分类，也不会申请授权或推送消息。

在 `MTKViewDelegate.Draw` 内读取 `CurrentRenderPassDescriptor`，无可用 drawable 时它可以为空。同步调用 `MTKTextureLoader.FromData` 时检查返回的纹理和错误。异步重载会在原生回调中提供纹理，持有到使用结束后再释放。模拟器测试核对两种路径返回的像素尺寸。

### 使用 CoreMIDI 属性键

CoreMIDI 在创建客户端后才填充部分 `kMIDIProperty` 键。应用需要这些键时，应先创建 `CoreMIDI.MidiClient`，并将它保留到应用退出。SDK 不会自动启动 MIDI 服务。以下客户端不接收设备变更通知。

```csharp
using var midi = new CoreMIDI.MidiClient("Controller monitor");
using var key = CoreMIDI.CoreMIDIConstants.kMIDIPropertyUniqueID;
Console.WriteLine(key);
```

Apple 在 `MIDIServices.h` 中指出，过早释放应用持有的最后一个客户端可能导致后续连接失败。不要在每次读取属性键时重新创建客户端。

## 对比两次构建的覆盖率

把旧版 API 报告解压到一个独立目录，再传入新版的审计目录。也可以直接对比两个解压后的报告。

```sh
python3 ports/visionos/macios/check_coverage.py ./previous-api ../macios-visionos/visionos/obj
```

脚本依次检查宿主、Swift 和头文件清单。每个已绑定符号都按目标单独检查，即使它在另一个目标仍有缺口。丢失映射、删除已记录的 C# 导出、移除 Swift 属性访问器或提高可用版本下限都会返回非零退出码。只有所有适用目标都已经绑定的符号才计入新增映射。两份报告必须来自同版 Xcode SDK，并具有相同的部署下限、符号集合和适用目标。升级 SDK 时先审查增删的公开声明，再按新清单建立基线。

在宿主 API 索引中选择“有调用限制”，可按目标查看缺少公开接收对象、写入参数受限和平台禁止调用的声明。

同一 SDK 的两次报告若出现调用限制新增、消失或类别改变，比较脚本会要求重新核对，防止绑定名不变时漏掉调用限制。新绑定可以同时说明其参数限制。机器可读的分类计数位于 `host/coverage.json` 的 `accessSummary`，遇到任一目标仍有普通缺口时，该成员归入 `unmapped`。宿主报告 `host/coverage.md` 也保留这些成员的精确标识符。映射数量按原始声明计算，不能据此推断每个成员都已在应用中调用过。

`visionos/host.py` 会对真机和模拟器分别用最低部署版本与本机 SDK 版本编译锚点集合的访问示例，同时检查生成的 C# 是否出现新的集合获取入口。只有预期的 Swift 诊断才会被接受。Foundation 对无参通知初始化器的限制来自本机 SDK 的 `NSNotification.h`。当 SDK 改变这些约束时，应重新核对来源。开启 `--require-complete` 后，待绑定声明或仍未解决的调用限制都会使检查失败。

首次把 Swift 框架纳入符号清单时，给 `check_coverage.py`、`catalog.py --swift` 和 `assemble.py --previous …` 加上 `--allow-new-swift-framework Symbols` 可与上一版报告对比。参数可以重复，每次只指定一个新增框架。已有框架的符号集合和适用目标必须一致，原有映射和最低版本仍会逐项核验。宿主和头文件清单不受此选项影响。

如果同时将一个全新的 Swift 框架纳入宿主清单，例如首次加入 CompositorServices，在比较两份报告时同时指定 `--allow-new-host-framework CompositorServices --allow-new-swift-framework CompositorServices`。两个选项分别控制宿主与 Swift 符号清单。它们不会允许已有框架更改符号集合、目标或最低版本。后续版本比较时无需这两个选项。

首次把一个只收录枚举的框架扩展到全局变量时，可给两个对比工具增加 `--allow-new-header-fields AVFoundation` 等逐框架参数。只允许该框架第一次新增 `var` 类别。它不会允许删除、改名或改变原有目标集合。全 SDK 的独立符号清单保持不变。

首次把仅收录枚举或全局变量的框架扩展到类、协议与成员时，可给两个对比工具逐个指定 `--allow-new-header-members AVKit` 等参数。新增的未绑定成员也纳入统计。该选项只用于首次扩展，不能增加枚举、删除旧符号或更改旧符号的可用目标。

首次把新框架纳入头文件审计时，可以给 `check_coverage.py` 和 `catalog.py --headers --previous …` 加上 `--allow-new-header-frameworks`。此选项只允许增加旧清单中完全没有的框架。对比脚本会分框架列出新增的公开符号总数。原有框架的符号、适用目标和已绑定能力仍按原规则检查，宿主和 Swift 的对比条件保持不变。
