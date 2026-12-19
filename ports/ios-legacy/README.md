# .NET 11 NativeAOT for iOS Legacy devices

This experimental workload targets iPhoneOS 9.3 with a deployment target of iOS 7.0. It uses current Apple Clang with an older device sysroot. The deployment target only controls compilation and Mach-O metadata. Hardware testing is still required, including on iOS 7.

## Build the workload once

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
dotnet publish -r ioslegacy-arm -o ../armv7
dotnet publish -r ioslegacy-arm64 -o ../arm64
dotnet publish -r ioslegacy-universal -o ../universal
```

Use `net11.0-ioslegacy` with `Microsoft.NET.Sdk`. The workload drives NativeAOT directly. Leave PublishAot, PublishTrimmed and SelfContained unset. The template supplies an ARM64 device RID when none is requested, explicitly disables signing and calls `UIKit.UIApplication.Run` from C#. App developers do not need an Objective-C entry point or a Python command.

| Setting | Result |
| --- | --- |
| `dotnet build` on the template | ARM64 .app, no IPA by default |
| `dotnet publish` on the template | ARM64 .app and .ipa |
| `-p:BuildIpa=true` or `false` | Force or suppress the IPA for either command |
| `-p:ArchiveOnBuild=true` | Also create a local .xcarchive containing Products/Applications and Info.plist. Default is false |
| `-p:IpaPackagePath=...` | Override IpaPackageDir and IpaPackageName |
| `-p:EnableCodeSigning=false` | Skip signing for all selected outputs |
| `-r ioslegacy-universal` | Compile the same managed entry for ARMv7 and ARM64 separately and combine with lipo |

The two-device list `-p:RuntimeIdentifiers=ioslegacy-arm%3Bioslegacy-arm64` also selects a universal binary. For code that needs a different managed layout in each build, publish the two single RIDs separately. A bare project without RID settings follows the Apple Silicon defaults of a simulator for build and a device for publish. This port rejects simulators explicitly at build and publish time. Use the official `net11.0-ios` platform for current Apple simulators.

The defaults follow [macios publish targets](https://github.com/dotnet/macios/blob/main/dotnet/targets/Xamarin.Shared.Sdk.Publish.targets), [SDK RID rules](https://github.com/dotnet/macios/blob/main/dotnet/targets/Xamarin.Shared.Sdk.props), [shared properties](https://github.com/dotnet/macios/blob/main/msbuild/Xamarin.Shared/Xamarin.Shared.props) and [IPA creation](https://github.com/dotnet/macios/blob/main/msbuild/Xamarin.Shared/Xamarin.iOS.Common.targets). See the [Microsoft build property reference](https://learn.microsoft.com/en-us/dotnet/ios/building-apps/build-properties).

The SDK defaults EnableCodeSigning to true. The unsigned template overrides it to simplify external signing. A .ipa has the layout `Payload/<Name>.app`. An unsigned IPA requires compatible provisioning and signing before device installation. The local signer requires an explicit CodesignKey and a CodesignProvision **file path**. Supply CodesignEntitlements as appropriate. It does no automatic identity or profile selection. The special key `-` only exercises local ad hoc signing. The local archive has no dSYM generation or verified Organizer export support.

## Runtime and bindings

The port starts from the visionOS baseline `23c58eb9e` and adapts the legacy iOS work in NativeAOT_libnx_old `95a842d2303b9dc768d97a455b90c23558c7d330`. Prior .NET 10 runs on an iPad mini 4 with iOS 10.0.2 only establish the earlier baseline. This workload uses pthread TLS, Mach clock fallbacks, ARMv7 Darwin argument placement, Thumb Mach-O, DWARF and native struct packing. It uses invariant globalization and a limited set of native services including random bytes and digests. Full Apple runtime APIs and Swift bindings are outside this surface.

The checked-in host uses UIKit exports from macios bgen output and lifecycle definitions from src/uikit.cs. To regenerate, run `python3 ports/ios-legacy/bindings.py "$MACIOS"` with the macios checkout at `c39e45eecea5ea3344630582428a77babe00b4be` and its generated visionOS UIKit sources. Clang compiles the resulting calls against 9.3 for each device ABI. C# receives lifecycle events, bounds and text updates via a small native bridge. Use BundleResource with LogicalName for app data.

## Verification

Run the following from the repository root with the workload active. The host checks exercise the Apple Silicon TLS assembly, Mach fallback and managed probes. The packaging matrix inspects actual CLI output with ditto, codesign, lipo, otool and the static import audit.

```sh
python3 ports/ios-legacy/test-native.py
dotnet publish ports/ios-legacy/tests/managed -r osx-arm64 -c Release -p:PublishAot=true --source https://api.nuget.org/v3/index.json -o artifacts/legacy-host
artifacts/legacy-host/Probe
python3 ports/ios-legacy/tests/check.py
for cpu in arm arm64; do
    dotnet publish ports/ios-legacy/tests/Device -r ioslegacy-$cpu -c Release -p:EnableCodeSigning=false -o artifacts/device-$cpu
    python3 ports/ios-legacy/audit.py --arch "$cpu" --binary "artifacts/device-$cpu/LegacyProbe.app/LegacyProbe"
done
```

The raw callback test uses explicit four-byte packing on ARMv7. Sign each probe separately with compatible device credentials. Check its on-screen architecture, window bounds and lifecycle. Expect `PASS ALL (8 suites)` after clock, GC, exceptions, threads, callbacks, interop, tasks and files. Exercise background and foreground transitions separately. The host result and static audit cannot establish device compatibility.

For WindEngine, point WIND at a clean dedicated checkout of `b58832d15aaf332ad641a414ef65e52750275458`. Apply the fixture only once. The integration reuses the engine's C ABI, Objective-C host, optional iOS 8 document picker and managed declarations.

```sh
git -C "$WIND" apply "$PWD/ports/ios-legacy/tests/WindEngine-Hello.patch"
dotnet publish "$WIND/samples/Hello/platforms/Hello.iOS.Legacy" -c Release -r ioslegacy-universal -p:EnableCodeSigning=false -o "$PWD/artifacts/wind-hello"
python3 ports/ios-legacy/tests/wind.py "$WIND" artifacts/wind-hello/Hello.iOS.Legacy.ipa
```

The test checks both architectures, engine assets, icons, 59 C bridge exports, five AudioToolbox imports and weak references for the picker and notification settings. It also verifies that the GLKit host actually calls the generated screen bounds, window and launch functions. UI behavior and individual bridge calls still need a device.

For the NuGet consumer test, run `ports/ios-legacy/tests/wind-package.sh "$WIND"` on the same patched checkout. It packs the platform, OpenGL, core and build tools into a private feed, copies Hello into a separate project with PackageReference, then publishes and audits ARMv7, ARM64 and universal IPAs. The build uses cached dependencies from the local NuGet cache. Set WIND_LEGACY_TEST_DIR to a writable directory outside both repositories to keep the output. The printed test directory contains the feed and per-RID outputs.
