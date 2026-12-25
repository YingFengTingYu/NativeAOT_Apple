#!/usr/bin/env python3
"""Stage a private workload, leaving the system .NET SDK and other shells unchanged."""
import argparse
import ast
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'apple'))
from config import BIN, FRAMEWORK, MINIMUM, ROOT, TARGETS, VERSIONS, require_dotnet, sdk_version, up_to_date
from publish import run


def write_json(path, document):
    path.write_text(json.dumps(document, indent=2) + '\n')


def stage_swift_project(source, destination):
    """Stage the project generator and its module-level Python dependencies."""
    # The application entry point doesn't import platform-only build steps.
    # Follow local modules from project.py, leaving tests and SDK audits out.
    pending, copied = ['project'], set()
    while pending:
        name = pending.pop()
        script = source / (name + '.py')
        if name in copied or not script.is_file():
            continue
        copied.add(name)
        shutil.copy2(script, destination)
        for statement in ast.parse(script.read_text(), filename=str(script)).body:
            if isinstance(statement, ast.Import):
                pending.extend(part.name.split('.')[0] for part in statement.names)
            elif isinstance(statement, ast.ImportFrom) and statement.module:
                pending.append(statement.module.split('.')[0])
    for asset in ('runtime.cs.in', 'runtime.swift'):
        shutil.copy2(source / asset, destination)
    # Load the installed copy without a development PYTHONPATH or site packages.
    run(sys.executable, '-E', '-S', '-B', '-c', 'from project import build', cwd=destination)


def install(root, *, macios=False):
    if not all((BIN / rid / 'System.Private.CoreLib.dll').exists() and up_to_date(rid) for rid in TARGETS):
        run(sys.executable, ROOT / 'ports/apple/build.py')
    sdk = require_dotnet()
    band = sdk.rsplit('.', 1)[0] + '.' + str(int(sdk.split('.')[2].split('-')[0]) // 100 * 100)
    platform = sdk_version('xros')
    if platform != sdk_version('xrsimulator'):
        sys.exit('Select matching device and simulator SDKs in Xcode.')
    version = platform + '.' + VERSIONS['VisionOSPackRevision']
    name = 'NativeAOT.visionOS.Sdk.' + FRAMEWORK
    print(f'Staging {name} {version} for .NET SDK {sdk}')
    if macios:
        # The full Swift surface references Objective-C peers supplied by
        # Microsoft.visionOS.dll. The macios overlay builds that assembly
        # after consuming the two Swift archives and the shared C# source.
        run(sys.executable, HERE.parent / 'bindings/generate.py', cwd=ROOT)
        run(sys.executable, HERE.parent / 'swift/build_platform.py', cwd=ROOT)
    else:
        run('dotnet', 'build', HERE.parent / 'Platform', '-c', 'Release', '--source', 'https://api.nuget.org/v3/index.json', cwd=ROOT)
    manifest = root / 'manifests' / band / 'nativeaot.visionos' / version
    manifest.mkdir(parents=True)
    write_json(manifest / 'WorkloadManifest.json', {
        'version': version,
        'workloads': {'visionos': {'description': 'NativeAOT for visionOS', 'packs': [name]}},
        'packs': {name: {'kind': 'sdk', 'version': version}},
    })
    (manifest / 'WorkloadManifest.targets').write_text(f"""<Project>
  <ItemGroup Condition="'$(TargetFrameworkIdentifier)' == '.NETCoreApp'">
    <SdkSupportedTargetPlatformIdentifier Include="visionos" DisplayName="visionOS" />
  </ItemGroup>
  <Import Project="Sdk.props" Sdk="{name}"
          Condition="'$(TargetPlatformIdentifier)' == 'visionos' and '$(TargetFrameworkVersion)' == 'v{FRAMEWORK[3:]}'" />
</Project>
""")
    pack = root / 'packs' / name / version
    targets = pack / 'Sdk'
    targets.mkdir(parents=True)
    for source in [*HERE.glob('*.props'), *HERE.glob('*.targets')]:
        shutil.copy2(source, targets)
    props = ET.Element('Project')
    group = ET.SubElement(props, 'PropertyGroup')
    ET.SubElement(group, 'NativeAOTVisionOSTargetFramework').text = FRAMEWORK + '-visionos'
    ET.ElementTree(props).write(targets / 'AutoImport.props', encoding='utf-8')
    doc = ET.Element('Project')
    group = ET.SubElement(doc, 'PropertyGroup')
    ET.SubElement(group, 'VisionOSBaseFramework').text = FRAMEWORK
    ET.SubElement(group, 'VisionOSSdkVersion').text = platform
    ET.SubElement(group, 'VisionOSMinimumVersion').text = MINIMUM
    modules = json.loads((HERE.parent / 'bindings/types.json').read_text())['frameworks']
    frameworks = ['CoreGraphics', *(name for name in modules if name != 'Foundation')]
    ET.SubElement(ET.SubElement(doc, 'ItemGroup'), 'VisionOSFramework', Include=';'.join(frameworks))
    ET.ElementTree(doc).write(targets / 'Platform.generated.props', encoding='utf-8')
    graph = json.loads((dotnet_root(sdk) / 'PortableRuntimeIdentifierGraph.json').read_text())
    for rid in TARGETS:
        graph['runtimes'][rid] = {'#import': ['unix-arm64']}
    write_json(targets / 'RuntimeIdentifierGraph.json', graph)
    if not macios:
        (pack / 'lib' / FRAMEWORK).mkdir(parents=True)
        for extension in ['dll', 'xml']:
            shutil.copy2(BIN / f'Platform/NativeAOT.visionOS.{extension}', pack / 'lib' / FRAMEWORK)
    tools = pack / 'tools'
    runtime = tools / 'runtime'
    (tools / 'notices').mkdir(parents=True)
    for notice in ['LICENSE.TXT', 'THIRD-PARTY-NOTICES.TXT']:
        shutil.copy2(ROOT / notice, tools / 'notices')
    for file in ['publish.py', 'config.py', 'Versions.props']:
        shutil.copy2(ROOT / 'ports/apple' / file, tools)
    for script in ('bundle.py', 'run.py'):
        shutil.copy2(HERE / script, tools)
    swift_tools = tools / 'swift'
    swift_tools.mkdir()
    stage_swift_project(HERE.parent / 'swift', swift_tools)
    if (HERE / 'native').is_dir():
        shutil.copytree(HERE / 'native', tools / 'native')
    api = ROOT / 'artifacts/obj/apple/visionos-api'
    uikit = json.loads((api / 'UIKit.json').read_text())['symbols']
    style, = (row['introduced'] for row in uikit if row['name'] == 'UISceneWindowingControlStyle.automaticStyle')
    (tools / 'native/VisionAvailability.h').write_text(f'#define NA_WINDOW_STYLE {style}\n')
    for sdk, triple in TARGETS.values():
        sysroot = subprocess.check_output(['xcrun', '--sdk', sdk, '--show-sdk-path'], text=True).strip()
        run('xcrun', 'clang', '-target', triple, '-isysroot', sysroot, '-fsyntax-only', '-fobjc-arc',
            '-fblocks', '-Werror=unguarded-availability', '-Werror=deprecated-declarations', api / 'bindings.m',
            *sorted((tools / 'native').glob('*.m')))
    shutil.copy2(api / 'bindings.m', tools / 'native')
    shutil.copy2(api / 'bound.json', pack)
    swift = api.parent / 'visionos-swift'
    for folder in ['ilc', 'framework']:
        shutil.copytree(BIN / folder, runtime / folder, ignore=shutil.ignore_patterns('ilc', '*.pdb'))
    for rid in TARGETS:
        (runtime / rid).mkdir()
        shutil.copy2(swift / rid / 'libSwiftBindings.a', runtime / rid)
        shutil.copy2(swift / rid / 'swift-bound.json', runtime / rid)
        shutil.copy2(BIN / rid / 'toolchain.json', runtime / rid)
        for file in [*sorted((BIN / rid).glob('lib*.a')), BIN / rid / 'libbootstrapper.o',
                     BIN / rid / 'System.Private.CoreLib.dll']:
            shutil.copy2(file, runtime / rid)
    template = root / 'templates' / 'visionos'
    (template / '.template.config').mkdir(parents=True)
    shutil.copy2(HERE / 'template.json', template / '.template.config/template.json')
    sample = HERE.parent / 'Sample'
    for path in (sample / 'Welcome.txt', sample / 'Program.cs'):
        shutil.copy2(path, template)
    project = (sample / 'VisionSample.csproj').read_text()
    (template / 'VisionSample.csproj').write_text(project.replace('$(VisionOSTargetFramework)', FRAMEWORK + '-visionos'))
    scenes = root / 'templates/visionos-swiftui'
    (scenes / '.template.config').mkdir(parents=True)
    settings = json.loads((HERE / 'template.json').read_text())
    settings.update(identity='NativeAOT.Apple.visionOS.SwiftUI', name='visionOS SwiftUI immersive app (NativeAOT)',
                    shortName='visionos-swiftui', sourceName='SwiftScenes',
                    classifications=['Apple', 'visionOS', 'SwiftUI', 'RealityKit'])
    settings.pop('symbols')
    write_json(scenes / '.template.config/template.json', settings)
    sample = HERE.parent / 'SwiftScenes'
    for path in ('Program.cs', 'Scenes.swift'):
        shutil.copy2(sample / path, scenes)
    project = (sample / 'SwiftScenes.csproj').read_text()
    (scenes / 'SwiftScenes.csproj').write_text(project.replace('$(NativeAOTVisionOSTargetFramework)', FRAMEWORK + '-visionos'))
    if not macios:
        shutil.copy2(HERE / 'activate.sh', root)
    return pack


def dotnet_root(sdk):
    for line in subprocess.check_output(['dotnet', '--list-sdks'], text=True).splitlines():
        if line.startswith(sdk + ' ['):
            return Path(line[len(sdk) + 2:-1]) / sdk
    raise SystemExit('Cannot locate .NET SDK ' + sdk)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/visionos-sdk')
    parser.add_argument('--macios', action='store_true',
                        help='Stage inputs for the macios overlay without building the standalone platform DLL.')
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and not (output / '.nativeaot-visionos').is_file():
        sys.exit('Choose an unused output directory for the local workload.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder) / 'staging'
        install(stage, macios=args.macios)
        (stage / '.nativeaot-visionos').touch()
        if output.exists():
            output.rename(Path(folder) / 'previous')
        stage.rename(output)
    if args.macios:
        print('Staged macios build inputs in', output)
    else:
        print('Activate with: source ' + shlex.quote(str(output / 'activate.sh')))


if __name__ == '__main__':
    main()
