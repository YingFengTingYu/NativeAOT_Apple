#!/bin/bash
set -eo pipefail
sysroot=${1:?Pass the path to iPhoneOS9.3.sdk}
if [[ "$sysroot" != --stage-only && "$sysroot" != /* ]]; then
    sysroot="$PWD/$sysroot"
fi
cd "$(dirname "$0")"
here=$PWD
root=$(cd ../.. && pwd)
out="$root/artifacts/ioslegacy-sdk"
version=9.3.5
name=NativeAOT.iOSLegacy.Sdk.net11.0
sdk=$(dotnet --version)
[[ $sdk == 11.0.1* ]] || { echo "Select .NET SDK 11.0.1xx"; exit 1; }
if [ "${1:-}" != --stage-only ]; then
    python3 build.py "$sysroot"
fi
for project in Platform Tool; do
    dotnet build "$project" -c Release "-p:PathMap=$root=/_/runtime" --source https://api.nuget.org/v3/index.json
done
manifest="$out/manifests/11.0.100/nativeaot.ioslegacy/$version"
pack="$out/packs/$name/$version"
mkdir -p "$manifest" "$pack/lib/net11.0" "$pack/tools" "$pack/Sdk" "$out/cli-home"
cat > "$manifest/WorkloadManifest.json" <<JSON
{"version":"$version","workloads":{"ioslegacy":{"description":"NativeAOT iOS Legacy devices","packs":["$name"]}},"packs":{"$name":{"kind":"sdk","version":"$version"}}}
JSON
cat > "$manifest/WorkloadManifest.targets" <<XML
<Project>
  <ItemGroup Condition="'\$(TargetFrameworkIdentifier)' == '.NETCoreApp'">
    <SdkSupportedTargetPlatformIdentifier Include="ioslegacy" DisplayName="iOS Legacy" />
  </ItemGroup>
  <Import Project="Sdk.props" Sdk="$name" Condition="'\$(TargetPlatformIdentifier)' == 'ioslegacy' and '\$(TargetFrameworkVersion)' == 'v11.0'" />
</Project>
XML
cp Sdk/* "$pack/Sdk/"
base=$(dotnet --list-sdks | sed -n "s/^$sdk \\[\\(.*\\)\\]$/\\1/p")
python3 - "$base/$sdk/PortableRuntimeIdentifierGraph.json" "$pack/Sdk/RuntimeIdentifierGraph.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
for rid, fallback in [('ioslegacy-arm', 'unix-arm'), ('ioslegacy-arm64', 'unix-arm64'), ('ioslegacy-universal', 'unix')]:
    data['runtimes'][rid] = {'#import': [fallback]}
with open(sys.argv[2], 'w') as stream:
    json.dump(data, stream)
PY
bin="$root/artifacts/bin/apple/Release/net11.0"
cp "$bin/NativeAOT.iOSLegacy.dll" Platform/Host.m Platform/Messaging.g.m Platform/Blocks.m Platform/LegacyUIKit.{h,m} "$pack/lib/net11.0/"
cp "$bin"/LegacyBuilder.{dll,deps.json,runtimeconfig.json} "$pack/tools/"
ln -sfn "$root/artifacts/bin/legacy" "$pack/runtime"
ln -sfn "$root/artifacts/obj/iPhoneOS9.3.sdk" "$pack/iPhoneOS9.3.sdk"
cp activate.sh "$out/"
if [ "${1:-}" = --stage-only ]; then
    source "$out/activate.sh"
    dotnet new install "$here/template" --force
    echo "source $out/activate.sh"
else
    python3 workload.py
fi
