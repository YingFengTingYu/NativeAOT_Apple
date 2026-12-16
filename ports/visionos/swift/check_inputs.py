"""Compare the installed C# input values to an independent UIKit app Swift module."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from symbols import MINIMUM, TARGETS, Target, identifier, version

PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>$(NativeAOTVisionOSTargetFramework)</TargetFramework>
    <OutputType>Exe</OutputType>
    <VisionOSSwiftModule>InputReference</VisionOSSwiftModule>
    <TreatWarningsAsErrors>true</TreatWarningsAsErrors>
  </PropertyGroup>
  <ItemGroup><VisionOSSwiftSource Include="Reference.swift" /></ItemGroup>
</Project>"""


def references(rows):
    native = ['import UIKit', 'public func systemValue(_ name: String) -> String {', 'switch name {']
    managed = ['using System;', 'using SwiftBindings.SwiftUI;', 'using SwiftBindings.InputReference;',
               'int hints = 0, keyboards = 0;']
    for row in rows:
        owner = row['path'][0]
        if (owner, row['kind']) not in (('UIKeyboardType', 'enum.case'), ('UITextContentType', 'type.property')):
            continue
        if row['status'] not in ('available', 'introduced-later'):
            continue
        field = identifier(row['path'][1])
        label = owner + '.' + field
        member = field[0].upper() + field[1:]
        if owner == 'UIKeyboardType':
            member = {'asciiCapable': 'ASCIICapable', 'URL': 'Url'}.get(field, member)
            actual = f'((long)UIKit.UIKeyboardType.{member}).ToString(System.Globalization.CultureInfo.InvariantCulture)'
            count = 'keyboards'
        else:
            actual = 'TextContentType.' + member
            count = 'hints'
        swift = f'return String(UIKit.{owner}.`{field}`.rawValue)'
        cs = f'if ({actual} != Functions.SystemValue("{label}")) throw new Exception("{label}"); {count}++;'
        if row['status'] == 'introduced-later':
            major, minor, patch = version(row['introduced'])
            swift = f'if #available(visionOS {major}.{minor}.{patch}, *) {{ {swift} }}; return ""'
            cs = f'if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", {major}, {minor}, {patch})) {{ {cs} }}'
        native.append(f'case "{label}": {swift}')
        managed.append(cs)
    native.extend(['default: fatalError("Unknown system input")', '}', '}'])
    managed.extend(['if (hints == 0 || keyboards == 0) throw new Exception("Missing keyboard or hint checks");',
                    'Console.WriteLine($"UIKit input values PASS hints={hints} keyboards={keyboards}");'])
    return '\n'.join(native), '\n'.join(managed)


def check(device):
    for rid in TARGETS:
        swift, cs = references(Target(rid, MINIMUM).inspect('UIKit'))
        with tempfile.TemporaryDirectory(prefix='UIKit inputs ') as tmp:
            project = Path(tmp)
            (project / 'Inputs.csproj').write_text(PROJECT)
            (project / 'Program.cs').write_text(cs)
            (project / 'Reference.swift').write_text(swift)
            subprocess.run(['dotnet', 'publish', '-r', rid, '-c', 'Release', '-o', 'out', '--disable-build-servers',
                            '-p:NuGetAudit=false'], cwd=project, check=True)
            app = project / 'out/Inputs.app'
            subprocess.run(['codesign', '--verify', '--strict', app], check=True)
            if device and rid == 'visionossimulator-arm64':
                run = subprocess.run(['xcrun', 'simctl', 'spawn', device, app / 'Inputs'],
                                     text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
                if run.returncode or 'UIKit input values PASS' not in run.stdout:
                    raise RuntimeError(f'Input probe failed ({run.returncode}): {run.stdout}')
                print(run.stdout)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', help='Run the comparison in a booted simulator')
    check(parser.parse_args().device)
