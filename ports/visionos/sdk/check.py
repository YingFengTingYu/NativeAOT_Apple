#!/usr/bin/env python3
"""Validate the workload against external, unmodified Microsoft.NET.Sdk projects."""
import argparse
from pathlib import Path
import os
import json
import plistlib
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'apple'))
sys.path.insert(1, str(HERE.parent))
from check_ipa import verify_default_package
from config import FRAMEWORK, MINIMUM, ROOT, TARGETS
from publish import verify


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


def check_publish(folder, device):
    tfm = FRAMEWORK + '-visionos'
    library = folder / 'PlatformLib'
    library.mkdir()
    (library / 'PlatformLib.csproj').write_text(f'''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>{tfm}</TargetFramework>
  </PropertyGroup>
</Project>''')
    (library / 'Probe.cs').write_text('''public static class Probe
{
    [System.Runtime.InteropServices.UnmanagedCallersOnly(EntryPoint = "TestPlatformCallback")]
    static int Callback(int value) => checked(value * 2);

    public static bool IsSimulator => VisionOS.Platform.IsSimulator;
}
''')
    app = project(folder / 'publisher test', tfm,
                  """using Foundation;
using var process = NSProcessInfo.ProcessInfo ?? throw new System.Exception("No process info");
if (string.IsNullOrEmpty(process.OperatingSystemVersionString))
    throw new System.Exception("Foundation string marshaling failed");
using var angle = SwiftBindings.SwiftUI.Angle.CreateDegrees(90);
if (System.Math.Abs(angle.Radians - System.Math.PI / 2) > 1e-10)
    throw new System.Exception("Implicit Swift bindings failed");
[System.Runtime.InteropServices.DllImport("__Internal")]
static extern int TestCallManaged(int value);
if (TestCallManaged(21) != 42) throw new System.Exception("Missing static callback");
System.Console.WriteLine("Managed app on simulator: " + Probe.IsSimulator);
""")
    app.write_text(app.read_text().replace('</Project>', """  <ItemGroup>
    <ProjectReference Include="../PlatformLib/PlatformLib.csproj" />
    <VisionOSUnmanagedEntryPointAssembly Include="PlatformLib" />
    <VisionOSNativeSource Include="Callback.m" />
    <BundleResource Include="message.txt" LogicalName="Assets/sub dir/message.txt" />
    <Content Include="data.txt" CopyToPublishDirectory="PreserveNewest" />
  </ItemGroup>
</Project>"""))
    (app.parent / 'Callback.m').write_text('''extern int TestPlatformCallback(int);
int TestCallManaged(int value) { return TestPlatformCallback(value); }
''')
    (app.parent / 'message.txt').write_text("你好")
    (app.parent / 'data.txt').write_text('Resource')
    (app.parent / 'Info.plist').write_bytes(plistlib.dumps({'CustomKey': 'Sample'}))
    for rid in TARGETS:
        output = folder / ('publish ' + rid)
        target = [] if rid == 'visionos-arm64' else ['-r', rid]
        subprocess.run(['dotnet', 'publish', app, '-c', 'Release', *target, '-o', output,
                        '-p:ApplicationId=org.nativeaot.publishprobe'], check=True, cwd=folder)
        bundle = output / 'Sample.app'
        verify(bundle / 'Sample', rid.split('-')[0])
        subprocess.run(['codesign', '--verify', '--strict', bundle], check=True)
        verify_default_package(bundle, rid)
        info = plistlib.loads((bundle / 'Info.plist').read_bytes())
        expected = {bundle, output / 'Sample.ipa'} if rid == 'visionos-arm64' else {bundle}
        if (set(output.iterdir()) != expected or info['CustomKey'] != 'Sample' or
                info['MinimumOSVersion'] != MINIMUM or info['CFBundleIdentifier'] != 'org.nativeaot.publishprobe' or
                (bundle / 'Assets/sub dir/message.txt').read_text() != '你好' or
                (bundle / 'data.txt').read_text() != 'Resource' or list(bundle.rglob('*.dll'))):
            raise RuntimeError(f'Invalid application bundle {bundle}')
        if device and rid == 'visionossimulator-arm64':
            result = subprocess.check_output(['xcrun', 'simctl', 'spawn', device, bundle / 'Sample'],
                                             stderr=subprocess.STDOUT, timeout=60, text=True)
            if 'Managed app on simulator: True' not in result:
                raise RuntimeError(result)
    print('PASS project reference, unmanaged callback, standalone publish, Mach-O targets, resources, Info.plist and signing')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, default=ROOT / 'artifacts/visionos-sdk')
    parser.add_argument('--device', help='Booted simulator UDID')
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    root = args.sdk.resolve()
    bound = json.loads(next(root.glob('packs/*/*/bound.json')).read_text())
    if 'UIWindow.screen' in bound.values() or 'UILabel.text' not in bound.values():
        sys.exit('Unexpected UIKit availability')
    print(f'Checked {len(bound)} generated members')
    if not (root / '.nativeaot-visionos-cli').is_file():
        os.environ['DOTNETSDK_WORKLOAD_MANIFEST_ROOTS'] = str(root / 'manifests')
        os.environ['DOTNETSDK_WORKLOAD_PACK_ROOTS'] = str(root)
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
        if args.publish:
            check_publish(Path(tmp), args.device)
