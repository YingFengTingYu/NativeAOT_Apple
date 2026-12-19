#!/bin/bash
# Exercise the NuGet buildTransitive path without using a ProjectReference.
set -eo pipefail
engine=$(cd "${1:?Specify the isolated patched WindEngine checkout}" && pwd)
here=$(cd "$(dirname "$0")" && pwd)
out=$(mktemp -d "${WIND_LEGACY_TEST_DIR:-${TMPDIR:-/tmp}}/wind-legacy.XXXXXX")
cd "$engine"
echo "WindEngine package test directory: $out"
mkdir -p "$out/feed" "$out/Hello"
for project in src/WindEngine src/graphics/WindEngine.Graphics.OpenGL tools/WindEngine.Build src/platforms/WindEngine.Platforms.iOS.Legacy; do
    # Keep ILCompiler independent of PDB files in the source worktree.
    dotnet pack "$engine/$project" -c Release -p:Version=0.1.0-dev.99.ioslegacy.1 \
        -p:DebugType=none -p:DebugSymbols=false -o "$out/feed"
done
cp "$engine/samples/Hello/platforms/Hello.iOS.Legacy/"{Program.cs,Info.plist} "$out/Hello/"
cp "$engine/samples/artwork/"{Hello,Foreground}.png "$out/Hello/"
cp "$here/PackageHello.csproj.in" "$out/Hello/Hello.iOS.Legacy.csproj"
# Do not publish the rebuilt engine packages to a shared NuGet cache.
export NUGET_PACKAGES="$out/packages"
cd "$out/Hello"
for cpu in arm arm64 universal; do
    dotnet publish -c Release -r "ioslegacy-$cpu" -p:EnableCodeSigning=false --source "$out/feed" \
        -p:RestoreFallbackFolders="$HOME/.nuget/packages" -o "$out/$cpu"
    python3 "$here/wind.py" "$engine" "$out/$cpu/Hello.iOS.Legacy.ipa" "$PWD" "$cpu"
done
