#!/usr/bin/env python3
"""Validate the workload against external, unmodified Microsoft.NET.Sdk projects."""
import argparse
from pathlib import Path
import os
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'apple'))
from config import FRAMEWORK, ROOT


def project(folder, tfm, body):
    folder.mkdir()
    path = folder / 'Sample.csproj'
    path.write_text(f"""<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>{tfm}</TargetFramework>
    <OutputType>Exe</OutputType>
    <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
  </PropertyGroup>
</Project>
""")
    (folder / 'Program.cs').write_text(body)
    return path


def check(folder):
    normal = project(folder / 'normal', FRAMEWORK, '''#if VISIONOS
#error Unexpected visionOS platform
#endif
System.Console.WriteLine("ordinary project");
''')
    app = project(folder / 'vision app', FRAMEWORK + '-visionos', '''#if !VISIONOS
#error Missing VISIONOS platform
#endif
System.Console.WriteLine(VisionOS.Platform.IsSimulator);
''')
    for csproj in (normal, app):
        subprocess.run(['dotnet', 'build', csproj, '-c', 'Release'], cwd=folder, check=True)
        copies = list((csproj.parent / 'bin').rglob('NativeAOT.visionOS.dll'))
        if len(copies) != int(csproj == app):
            raise RuntimeError(f'Unexpected platform references for {csproj}: {copies}')
    result = subprocess.run(['dotnet', 'build', app, '-r', 'osx-arm64'], cwd=folder, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.returncode == 0 or 'Set RuntimeIdentifier' not in result.stdout:
        raise RuntimeError('A non-visionOS RID must fail with a diagnostic.\n' + result.stdout)
    print('PASS platform selection, implicit reference, isolation and RID validation')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, default=ROOT / 'artifacts/visionos-sdk')
    args = parser.parse_args()
    root = args.sdk.resolve()
    os.environ['DOTNETSDK_WORKLOAD_MANIFEST_ROOTS'] = str(root / 'manifests')
    os.environ['DOTNETSDK_WORKLOAD_PACK_ROOTS'] = str(root)
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
