# NativeAOT for visionOS

This branch starts at [dotnet/runtime v11.0.0](https://github.com/dotnet/runtime/tree/v11.0.0). It builds arm64 executables for the Apple Vision Pro simulator and device. Use the [macios SDK guide](macios/README.md) to build the application workload, platform assembly, static registrar and independent C# tests. The [earlier SDK](sdk/README.md) provides the comparison baseline. The following steps build and test the runtime independently of the workload.

## Build on Apple silicon

The 27.3.295 build uses .NET SDK 11.0.101 with the 11.0.0 reference pack, Xcode 27.3 with the XROS and XRSimulator SDKs (24N308), Python 3.9, CMake 3.31 and Ninja. Select the full Xcode installation before building. The [macios overlay](macios/README.md) uses the 27.3.11109 host tools from workload set 11.0.101.2. The runtime source is still based on v11.0.0. The first restore requires access to NuGet.org.

```sh
xcrun --sdk xros --show-sdk-path
xcrun --sdk xrsimulator --show-sdk-path
python3 ports/apple/build.py
python3 ports/visionos/smoke.py
```

To build only one SDK, pass `visionos-arm64` or `visionossimulator-arm64` to `build.py`. The smoke script links **both** SDKs. All outputs stay in `artifacts/`. Rebuild from clean `artifacts/obj` and `artifacts/bin/apple` directories when switching Xcode versions.

## Test on a simulator

Install the runtime in Xcode if needed. Select an Apple Vision Pro device from the list. Skip the boot command if it is already running.

```sh
xcrun simctl list devices available
export VISION_SIM='<UDID>'
xcrun simctl bootstatus "$VISION_SIM" -b
python3 ports/visionos/smoke.py --device "$VISION_SIM"
```

The smoke executable checks the OS and architecture, absence of dynamic code, background work, GC, exception unwinding, file I/O, Brotli, AES, SHA-256 and zh-CN culture. A successful run prints `NativeAOT visionOS PASS zh-CN`. This exercises the simulator binary. The device binary receives a link and platform check only.

## Compile a standalone executable

Build an ordinary `net11.0` executable with its managed dependencies in the same directory. Choose the target in the publishing script. For example, after running the smoke build, the following command compiles its IL again.

```sh
python3 ports/apple/publish.py artifacts/bin/apple/Release/net11.0/Smoke.dll \
  --rid visionossimulator-arm64 --output artifacts/bin/apple/SmokeSimulator
xcrun vtool -show-build artifacts/bin/apple/SmokeSimulator
```

For an app with an Objective-C host, repeat `--source`, `--framework`, `--library` and `--direct-pinvoke` as needed. The host can export C functions for `DllImport("__Internal")`. Use AOT-safe code and source-generated serializers. The script links a Mach-O executable. The app project supplies resources, bundle metadata, signing and deployment.

## What is built

- The in-tree ILCompiler accepts `--targetos:visionos` and `--targetos:visionossimulator` with `--targetarch:arm64`. Its Mach-O writer emits platform IDs 11 and 12 respectively, using the minimum OS from [Versions.props](../apple/Versions.props) by default. The final link uses Xcode's selected SDK. The publisher checks the object and executable using `vtool` and treats linker warnings as errors.
- CMake builds the NativeAOT bootstrap, workstation GC, runtime and native shims separately for each SDK. Swift crypto code also uses the XROS target triple. The port shares mobile Darwin PAL paths with iOS.
- The port builds System.Private.CoreLib from this checkout with hybrid globalization and `TARGET_VISIONOS`. Use `OperatingSystem.IsOSPlatform("visionOS")` or `RuntimeInformation.RuntimeIdentifier`. The standard .NET 11 reference assemblies do not define an `IsVisionOS()` helper.
- The other managed framework assemblies come from the 11.0.0 iOS ARM64 NativeAOT pack. Its CoreLib and native libraries are excluded. Host-side JIT libraries come from the macOS ARM64 ILCompiler package. See [Dependencies.csproj](../apple/Dependencies.csproj).
- EventPipe, dynamic code and QUIC are disabled. This build path supports NativeAOT only. It does not cover CoreCLR, Mono, ReadyToRun or the full runtime test matrix. The deployment target is a linker setting. Only the 27.2 simulator has been exercised.

## Inventory the installed SDK independently of the binding manifests

Run `python3 ports/visionos/sdk_index.py` on the selected Xcode toolchain.
Both arm64 targets use the configured deployment floor. The inventory covers
framework and subframework public headers, Swift framework modules (including
cross-import overlays) and named public Swift modules under usr/lib/swift.
It excludes synthesized Swift members, underscored paths and private modules.
This measures the graphs the tools can extract. It does not imply that every
declaration can be imported by an app, or that every system C header is indexed.

`artifacts/obj/apple/visionos-index/modules.json` records every job, including
empty inputs and failures. Failures make the command exit nonzero. Per-module
files retain precise identifiers, availability, signatures and alternate
projections. Counts are per language, module and target. Re-exports and Swift
imports of Objective-C declarations overlap. Never sum these as unique APIs.
The cache includes the compiler, SDK build, target and extractor hash. Pass
`--refresh` to force re-extraction. Keep the SDK-derived graphs local.

After running the pinned macios `visionos/check.py` against the same SDK,
run `python3 ports/visionos/sdk_report.py --obj ../macios-visionos/visionos/obj`.
The local `visionos-index/coverage` directory contains a per-target JSONL
file, a machine-readable `summary.json` and a per-framework `summary.md`.
Each report separates simulator evidence, generated bindings, restrictions
and unmapped declarations. The JSON data also groups gaps by reason.
Use the precise ID and module to look up the original declaration. The
eligible subtotal includes later introductions. The full count retains
unavailable and deprecated entries. A module entry is counted once per graph.

* `generated` requires a macios DLL export or verified Swift projection.
  The enum audit compares public names, storage types, raw constants and
  deployment versions against both SDKs. `enum-storage-mismatch` identifies
  existing types with different signedness. Those declarations remain
  outside the verified projection, including the cases of affected enums.
* `simulator-tested` is a conservative subset with explicit checks in the
  registrar and window probes. Receipts tie the log to the tested DLL and
  the generated thunks or published app binaries. A pass does not indicate
  testing on hardware or exercise of every overload. The optional
  `otherTarget` field records a missing or excluded peer declaration.
  For string fields the probe reads each constant from a real framework
  and emits a fingerprint of the exact native symbol to C# property map.
  This verifies string access only. It cannot verify system notification delivery.
* `specialization` records the concrete type argument of a closed RealityKit
  animation projection. A Float projection gives no evidence for other types.
* `restricted` preserves known limits from the host access audit.
* `unmapped` includes generator gaps, missing projections and candidates.
  `review` flags projected symbols with availability exclusions.

The checked-in index fingerprints cover IDs and availability, including
unmapped APIs. Review changes after an Xcode upgrade before running with
`--record-index`. The macios export and Swift baselines separately protect
existing bindings. Run both `test_sdk_index.py` and `test_sdk_report.py` here
to test the inventory rules without invoking the compiler.
