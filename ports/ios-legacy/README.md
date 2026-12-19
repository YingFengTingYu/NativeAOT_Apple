# .NET 11 NativeAOT for iOS Legacy devices

This experimental workload targets iPhoneOS 9.3 with a deployment target of iOS 7.0. It uses current Apple Clang with an older device sysroot. The deployment target only controls compilation and Mach-O metadata. Hardware testing is still required, including on iOS 7.

## Install the binary preview

Use an Apple Silicon Mac with Xcode 27.2, the arm64 .NET 11.0.100 SDK and Python 3.9+ for installation. Place the 9.3.7 ZIP and SHA256SUMS in an empty folder. To build the kit locally, see [Rebuild the binary distribution](#rebuild-the-binary-distribution). The archive includes the managed compiler, runtime, SDK, template and an offline NuGet feed. Supply your own iPhoneOS9.3.sdk from Xcode 7.3.1 to build native sources.

```sh
shasum -a 256 -c SHA256SUMS
unzip -q NativeAOT.iOSLegacy.Sdk.net11.0-9.3.7-osx-arm64.zip
bash ioslegacy/install-sdk.sh --output "$PWD/legacy-cli" --sysroot /path/to/iPhoneOS9.3.sdk
source "$PWD/legacy-cli/activate.sh"
dotnet workload list
```

For a C# template or WindEngine CI build on a Mac without the historical SDK, replace `--sysroot /path/to/iPhoneOS9.3.sdk` with `--link-only`. Choose a new output directory for each install. The installer keeps the system CLI and official iOS workload separate. Activate the private CLI in each new shell.

Link-only mode compiles managed code normally. It uses Clang objects prebuilt with iPhoneOS 9.3 and matches each C or Objective-C input by SHA-256 and ARC mode. It generates linker interfaces locally from the system library imports of reference executables. The available surface covers the C# template and the tested WindEngine revision [45e02e98](https://github.com/YingFengTingYu/WindEngine/commit/45e02e984e9778ae070001c243eb94336306a7ba). Additional native sources or system imports require a full install. The ZIP excludes Apple SDK files and signing materials.

## Build the workload from source

Use a fresh shell on an Apple Silicon Mac with a .NET 11.0.1xx SDK, modern Xcode, CMake, Ninja, Python 3 and NuGet access. The tested combination is .NET SDK 11.0.100 and Xcode 27.2. Supply your own Apple iPhoneOS9.3.sdk from Xcode 7.3.1. Run from the root of this checkout.

```sh
ports/ios-legacy/install.sh /path/to/iPhoneOS9.3.sdk
source artifacts/ioslegacy-cli/activate.sh
dotnet workload list
dotnet new list ioslegacy
```

The installer prepares a local copy of the sysroot in ignored build artifacts. It builds the cross compiler, ARM JIT, runtime libraries, CoreLib and architecture-specific companions. Other framework IL comes from the .NET 11 iOS runtime pack. It stages a local NuGet feed and runs `dotnet workload install ioslegacy` in a private CLI. The packages exclude the Apple SDK and signing inputs. Keep the checkout and artifacts in place. Source the activation script in each bash or zsh session. A fresh shell uses the original system CLI.

## Create and publish a C# application

From an activated shell, in an application directory outside this repository, run

```sh
dotnet new ioslegacy -n HelloLegacy
cd HelloLegacy
dotnet build
dotnet publish
dotnet publish -r ioslegacy-arm -o ../armv7
dotnet publish -r ioslegacy-arm64 -o ../arm64
dotnet publish -r ioslegacy-universal -o ../universal
```

Use `net11.0-ioslegacy` with `Microsoft.NET.Sdk`. The workload drives NativeAOT directly. Leave PublishAot, PublishTrimmed and SelfContained unset. The template builds for ARM64 and publishes a universal binary by default. It explicitly disables signing and calls `UIKit.UIApplication.Run` from C#. App developers do not need an Objective-C entry point or a Python command.

| Setting | Result |
| --- | --- |
| `dotnet build` on the template | ARM64 .app, no IPA by default |
| `dotnet publish` on the template | ARMv7 + ARM64 .app in the build directory, .ipa and .app.dSYM in the publish directory |
| `-r ioslegacy-arm` or `-r ioslegacy-arm64` | Publish one device architecture |
| `-p:CopyDSYMToPublishDirectory=false` | Keep the .app.dSYM only beside the .app and in any requested archive |
| `-p:NoDSymUtil=true` | Skip dSYM generation |
| `-p:BuildIpa=true` or `false` | Force or suppress the IPA for either command |
| `-p:ArchiveOnBuild=true` | Also create an .xcarchive in the Xcode archives folder, or use ArchiveDir for the exact archive path. Default is false |
| `-p:IpaPackagePath=...` | Override IpaPackageDir and IpaPackageName |
| `-p:EnableCodeSigning=false` | Skip signing for all selected outputs |
| `-r ioslegacy-universal` | Compile the same managed entry for ARMv7 and ARM64 separately and combine with lipo |

Since 9.3.7 the default publish RID is `ioslegacy-universal`. The build folder for the example is `bin/Release/net11.0-ioslegacy/ioslegacy-universal/`. The app and its dSYM stay there. The `publish/` subfolder gets the IPA and a copy of the dSYM. With `dotnet publish -o dist`, those files go to `dist/` instead. With `BuildIpa=false`, the app stays in the build folder and only the symbols are copied by default. `ArchiveOnBuild` is independent of IPA creation. An archive contains `Products/Applications`, `Info.plist` and any generated `dSYMs`.

For automation, `dotnet publish -getTargetResult:Publish` returns the application artifacts as JSON. Use each item's `PackageFormat` and `Identity` for the format and absolute path. The list includes the app and any requested IPA and xcarchive. Debug symbols are separate files.

Existing projects with an explicit RuntimeIdentifier keep their selection. To migrate a project from the earlier template, add `'$(_IsPublishing)' != 'true' and` at the start of the ARM64 RuntimeIdentifier condition. This preserves the ARM64 build default and lets the SDK select the publish RID.

The two-device list `-p:RuntimeIdentifiers=ioslegacy-arm%3Bioslegacy-arm64` also selects a universal binary. For code that needs a different managed layout in each build, publish the two single RIDs separately. A bare project without RID settings follows the Apple Silicon defaults of a simulator for build and a device for publish. This port rejects simulators explicitly at build and publish time. Use the official `net11.0-ios` platform for current Apple simulators.

The publish layout follows [macios publish targets](https://github.com/dotnet/macios/blob/main/dotnet/targets/Xamarin.Shared.Sdk.Publish.targets), [SDK RID rules](https://github.com/dotnet/macios/blob/main/dotnet/targets/Xamarin.Shared.Sdk.props), [shared properties](https://github.com/dotnet/macios/blob/main/msbuild/Xamarin.Shared/Xamarin.Shared.props) and [IPA creation](https://github.com/dotnet/macios/blob/main/msbuild/Xamarin.Shared/Xamarin.iOS.Common.targets). See the [Microsoft build property reference](https://learn.microsoft.com/en-us/dotnet/ios/building-apps/build-properties).

The SDK defaults EnableCodeSigning to true. The unsigned template overrides it to simplify external signing. A .ipa has the layout `Payload/<Name>.app`. An unsigned IPA requires compatible provisioning and signing before device installation. The local signer requires an explicit CodesignKey and a CodesignProvision **file path**. Supply CodesignEntitlements as appropriate. It does no automatic identity or profile selection. The special key `-` only exercises local ad hoc signing. The local archive has not been verified for Organizer export.

## Device verification

An iPad mini 4 running iOS 10.0.2 ran the .NET 11 single-architecture probes using the iPhoneOS 9.3 SDK and a 7.0 deployment target. The device had a modified installation environment and ran ad hoc signed test copies. Provisioning on a stock device remains unverified.

| Device test | ARMv7 | ARM64 |
| --- | --- | --- |
| WindEngine Hello with the C# platform bindings | Rendered text and resumed after Home, build 2 | Rendered multilingual text, build 2 |
| Binding checks and eight runtime suites | Passed on build 3 after the delegate fix in workload 9.3.4 | Passed on build 2 with workload 9.3.3 |

With the 9.3.4 workload and the C# WindEngine platform, both single-architecture UiGallery apps launched. The tester completed one Flipside level on each architecture with working input and audio. The 9.3.5 binary distribution adds a restricted link-only installation for CI. Those earlier device runs used full SDK builds.

MoleWorld exercised the long-distance interface dispatch fix on ARMv7 with a 9.3.6 full-SDK build. Its ARM64 build used the 9.3.5 link-only installation. On the same iPad, both versions entered the manor, handled touch and audio, and resumed after Home. The universal package passed static checks only.

Use workload 9.3.4 or later for ARMv7 callbacks. The earlier ARMv7 Hello smoke test did not exercise the failing delegate transition. The rebuilt ARMv7 Hello and the universal IPA passed packaging and binary checks. Device coverage excludes those two rebuilt packages, iOS 7 and the full range of engine services.

## Runtime and bindings

The port starts from the visionOS baseline `23c58eb9e` and adapts the legacy iOS work in NativeAOT_libnx_old `95a842d2303b9dc768d97a455b90c23558c7d330`. Prior .NET 10 runs on an iPad mini 4 with iOS 10.0.2 only establish the earlier baseline. This workload uses pthread TLS, Mach clock fallbacks, ARMv7 Darwin argument placement, Thumb Mach-O, DWARF and native struct packing. It uses invariant globalization and a limited set of native services including random bytes and digests. Full Apple runtime APIs and Swift bindings are outside this surface.

The template calls the small UIKit bootstrap under Platform. WindEngine supplies its own C# app delegate and GLKit view hierarchy. The low-level `Legacy` namespace provides generated static methods with native handles and ABI-specific scalar and struct types. Follow Cocoa ownership rules for handles. Use `ObjC.Register` with static UnmanagedCallersOnly callbacks for delegates, `ObjC.Responds` for optional selectors and `ObjC.Class` before instantiating optional classes. Use BundleResource with LogicalName for data.

Binding regeneration is a maintainer step. The checked-in projection comes from macios at `c39e45eecea5ea3344630582428a77babe00b4be` with the visionOS host tools, core metadata assembly and generated UIKit sources built in that checkout. Use the prepared 9.3 SDK under artifacts/obj. Run from the root of this checkout.

```sh
python3 ports/ios-legacy/bindings.py "$MACIOS"
python3 ports/ios-legacy/bindings/generate.py "$MACIOS"
```

The first generator maintains the template bootstrap. The second selects the engine surface in bindings/selectors.txt, matches macios exports and getters/setters, and reads device declarations with Clang for both ABIs. Three later GameController selectors in Headers.m have explicit guarded declarations. The macios bgen tool emits the messaging signatures and receiver choices used for Bindings.g.cs. The local runtime implements dispatch via Messaging.g.m, including ARMv7 structure returns and exception translation. Blocks.m handles Objective-C block copying and invocation. No upstream visionOS framework binaries are needed on iOS.

### Legacy startup

The ARM64 runtime accepts the iOS NEON baseline when both AdvSIMD sysctl names are absent. A reported zero still fails the check. Optional instruction sets require their own positive results.

On ARMv7, some current linkers drop the low Thumb bit even when the input and final symbol are marked as Thumb. The builder uses the linked symbol table and dyld pointer rebases to restore missing tags on the unsigned image before signing or combining slices. This covers the entry point, C++ constructors, method tables and callback addresses. Keep symbols until this step has finished. The audit independently checks the packaged binary.

## Verification

Run the following from the repository root with the workload active. The host checks exercise the Apple Silicon TLS assembly, Mach fallback and managed probes. The packaging matrix inspects actual CLI output with ditto, codesign, lipo, otool and the static import audit.

```sh
python3 ports/ios-legacy/test-native.py
dotnet publish ports/ios-legacy/tests/managed -r osx-arm64 -c Release -p:PublishAot=true --source https://api.nuget.org/v3/index.json -o artifacts/legacy-host
artifacts/legacy-host/Probe
dotnet publish ports/ios-legacy/tests/Bindings -r osx-arm64 -c Release --source https://api.nuget.org/v3/index.json -o artifacts/binding-host
artifacts/binding-host/BindingProbe
python3 ports/ios-legacy/tests/check.py
for cpu in arm arm64; do
    dotnet publish ports/ios-legacy/tests/Device -r ioslegacy-$cpu -c Release -p:EnableCodeSigning=false -o artifacts/device-$cpu
    ditto -x -k "artifacts/device-$cpu/LegacyProbe.ipa" "artifacts/device-$cpu/unpacked"
    python3 ports/ios-legacy/audit.py --arch "$cpu" --binary "artifacts/device-$cpu/unpacked/Payload/LegacyProbe.app/LegacyProbe"
done
```

For an optional ARMv7 regression check, run `python3 ports/ios-legacy/tests/arm-thunks.py artifacts/device-arm/unpacked/Payload/LegacyProbe.app/LegacyProbe` with the Unicorn 2 Python package in a test environment. It emulates all 1,024 entries of the linked delegate template up to RhCommonStub. The original argument registers, LR and SP must survive the tail call, and r12 must point to that slot's context and target. Building and publishing apps do not depend on Unicorn.

The ARMv7 interface dispatch cache miss now loads the managed resolver through its Thumb pointer. Large programs can place the resolver in `__AOT` beyond the ±16 MiB reach of a Thumb branch from `__TEXT`. Use workload 9.3.6 or later for affected programs. The 9.3.5 preview predates this change.

Run `python3 ports/ios-legacy/tests/arm-dispatch.py --require-far "$ARMV7_EXECUTABLE"` with Unicorn 2 on a large unstripped ARMv7 binary. It executes the cache hit and miss paths up to the caller or managed resolver and checks Thumb state, arguments, stack and link register. Omit `--require-far` to test a smaller executable.

The raw callback test uses explicit four-byte packing on ARMv7. Sign each probe separately with compatible device credentials. Check its on-screen architecture, Bindings PASS, window bounds and lifecycle. The probe covers delegate drawing and editing callbacks, CGPoint, CGRect, NSRange, CMAcceleration, blocks and native exceptions. Expect `PASS ALL (8 suites)` after clock, GC, exceptions, threads, callbacks, interop, tasks and files. Exercise background and foreground transitions separately. The host result and static audit cannot establish device compatibility.

For WindEngine, point WIND at a clean dedicated checkout of `b58832d15aaf332ad641a414ef65e52750275458`. Apply the fixture only once. The platform targets net11.0-ioslegacy and the core and OpenGL dependencies still target net10.0. The fixture replaces the platform's seven Objective-C sources with C# services and retains the RNG compatibility function in C. The platform package includes two public HTTPS trust anchors. The .NET workload provides the binding assembly and the two generic ABI sources.

```sh
git -C "$WIND" apply "$PWD/ports/ios-legacy/tests/WindEngine-Hello.patch"
dotnet publish ports/ios-legacy/tests/Network -p:WindEngineRoot="$WIND" -c Release -r osx-arm64 --source https://api.nuget.org/v3/index.json -o artifacts/network-host
artifacts/network-host/Network
dotnet publish "$WIND/samples/Hello/platforms/Hello.iOS.Legacy" -c Release -r ioslegacy-universal -p:EnableCodeSigning=false -o "$PWD/artifacts/wind-hello"
python3 ports/ios-legacy/tests/wind.py "$WIND" artifacts/wind-hello/Hello.iOS.Legacy.ipa
```

The network test runs the actual platform NSURLSession delegate against a host loopback server. It covers HTTP redirects, headers, data, size limits and cancellation. It does not exercise a live TLS handshake. The package tests compare the extracted executable slices with the audited link outputs. They check all 47 dispatch signatures before dead stripping, the Objective-C registrar and blocks, 31 distinct C imports, resource bundles, HTTPS roots, icons and the absence of the old host. A Hello build can trim unused platform features. Use a device for interactive coverage.

The iOS 8+ picker is selected at runtime. Earlier systems use the in-app file dialog. If the picker alone fails on iOS 10, compare the signed app entitlements and provisioning profile for CloudDocuments in com.apple.developer.icloud-services. The workload does not provision iCloud automatically.

For the NuGet consumer test, run `ports/ios-legacy/tests/wind-package.sh "$WIND"` on the same patched checkout. It packs the platform, OpenGL, core and build tools into a private feed, copies Hello into a separate project with PackageReference, then publishes and audits ARMv7, ARM64 and universal IPAs. The build uses cached dependencies from the local NuGet cache. Set WIND_LEGACY_TEST_DIR to a writable directory outside both repositories to keep the output. The printed test directory contains the feed and per-RID outputs.

## Rebuild the binary distribution

After the source install, publish the C# template, UiGallery, Flipside and MoleWorld using the full SDK and `-r ioslegacy-universal`. Pass the four unsigned Mach-O executables inside the app bundles to the packager. Use the same WindEngine checkout as the reference builds.

```sh
python3 ports/ios-legacy/release.py --windengine "$WIND" "$TEMPLATE_BIN" "$GALLERY_BIN" "$FLIPSIDE_BIN" "$MOLEWORLD_BIN"
```

The archive is written to artifacts. Only the import names and library versions are collected from the apps. Extract it into a clean directory and run the CLI matrix with both installation modes. Compare per-slice imports, dependencies and resources from the resulting IPAs.
