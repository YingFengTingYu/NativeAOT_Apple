"""Publish marked Swift projection examples from the installed visionOS workload."""
import argparse
from pathlib import Path
import plistlib
import re
import uuid
import subprocess
import sys
import tempfile
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
README = HERE.parent / 'swift/README.md'
MARKER = '<!-- visionos-guide '


def guide_projects(text):
    # Only standalone programs have a marker. Other snippets can rely on
    # earlier declarations or describe one part of an application.
    snippets = {}
    for section in text.split(MARKER)[1:]:
        match = re.match(r'([A-Z][a-zA-Z0-9]*)(?: (Volumetric))? -->\n```csharp\n(.+?\n)```(?:\n|$)', section, re.S)
        if not match or '\n```' in match[3]:
            raise ValueError('Expected a named, fenced C# program after ' + MARKER)
        name, role, code = match.groups()
        if name.casefold() in {n.casefold() for n in snippets}:
            raise ValueError('Duplicate guide name: ' + name)
        snippets[name] = (code, role)
    if not snippets:
        raise ValueError('No standalone Swift projection guides found')
    return snippets


def examples(text):
    return {name: code for name, (code, _) in guide_projects(text).items()}


def configure_project(path, role):
    if not role:
        return
    tree = ElementTree.parse(path)
    group = tree.getroot().find('PropertyGroup')
    if role != 'Volumetric' or group is None:
        raise ValueError(f'Unexpected guide project or role: {path} ({role})')
    for key, value in [('VisionOSAppHost', 'SwiftUI'), ('VisionOSDefaultSceneRole', role)]:
        if tree.find('.//' + key) is not None:
            raise ValueError(f'Conflicting template property: {key}')
        ElementTree.SubElement(group, key).text = value
    ElementTree.indent(tree, space='  ')
    tree.write(path, encoding='utf-8')


def example_command(project, rid):
    if 'simulator' in rid:
        return f'dotnet build {project} -c Release -r {rid}'
    return f'dotnet publish {project} -c Release -r {rid} -p:EnableCodeSigning=false'


def archive_guides(root, snippets, destination, tfm, targets):
    """Package only the exact template sources that passed both publishing checks."""
    commands = '\n'.join(example_command(next(iter(snippets)), rid) for rid in targets)
    guide = f"""# Swift 平台绑定的 C# 示例

这些是独立的 `{tfm}` 项目。一些示例只构造视图或定义回调，运行后不会显示窗口。需要完整应用生命周期时可参考 SDK 的应用模板。

按 SDK 包内的说明安装 visionos workload 并激活私有 CLI。在本目录运行下面的命令，可以把示例名换成其他子目录名。

```sh
{commands}
```

相机、追踪和部分辅助功能依赖设备和系统授权。真机应用安装前需配置开发签名和描述文件。
"""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        temp = Path(work) / destination.name
        with ZipFile(temp, 'w') as archive:
            # Fixed timestamps keep identical source snapshots byte-for-byte reproducible.
            def add(path, data):
                archive.writestr(ZipInfo(path), data, compress_type=ZIP_DEFLATED)

            add('README.md', guide.encode())
            for name, code in snippets.items():
                project = root / name
                for file in ('Program.cs', name + '.csproj', 'Welcome.txt'):
                    data = (project / file).read_bytes()
                    if file == 'Program.cs' and data != code.encode():
                        raise ValueError(f'Guide changed during verification: {name}')
                    if file.endswith('.csproj') and tfm.encode() not in data:
                        raise ValueError(f'Unexpected target framework in {file}')
                    add(name + '/' + file, data)
        temp.replace(destination)


VOLUMES = {
    'MeshKnotGuide': 'Trefoil mesh ready, 4608 vertices, 9216 triangles',
    'MeshTextGuide': 'Text mesh ready, width ',
}


def verify_volume(app, identifier=None):
    info = plistlib.loads((app / 'Info.plist').read_bytes())
    role = info.get('UIApplicationSceneManifest', {}).get('UIApplicationPreferredDefaultSceneSessionRole')
    if role != 'UIWindowSceneSessionRoleVolumetricApplication':
        raise ValueError(f'Unexpected launch role for {app}: {role}')
    if identifier is not None and info.get('CFBundleIdentifier') != identifier:
        raise ValueError('Refusing to install a guide without its unique temporary identifier')


def run_volume(device, name, identifier, app, output):
    sys.path.insert(0, str(HERE.parent))
    try:
        from simulator_console import run_console
    finally:
        sys.path.pop(0)
    output.mkdir(parents=True, exist_ok=True)
    simctl = ['xcrun', 'simctl']
    subprocess.run([*simctl, 'install', device, app], check=True)
    try:
        run_console(device, identifier, output / (name + '.log'), [VOLUMES[name]],
                    screenshot=output / (name + '.png'), screenshot_delay=3)
    finally:
        subprocess.run([*simctl, 'uninstall', device, identifier], check=True)


def check(macios, archive=False, volumes=None):
    sys.path.insert(0, str(macios.resolve() / 'visionos'))
    from build import FRAMEWORK, OBJ, PACK_VERSION, TARGETS
    from probe import probe_command, verify_bundle

    with tempfile.TemporaryDirectory(prefix='Swift guides ') as work:
        root = Path(work)
        projects = guide_projects(README.read_text())
        if volumes:
            if any(projects.get(name, (None, None))[1] != 'Volumetric' for name in VOLUMES):
                raise ValueError('A required volumetric sample or its launch role is missing')
            projects = {name: projects[name] for name in VOLUMES}
        for name, (code, role) in projects.items():
            project = root / name
            subprocess.run(['dotnet', 'new', 'visionos', '-n', name], cwd=root, check=True)
            configure_project(project / (name + '.csproj'), role)
            (project / 'Program.cs').write_text(code)
            # An unqualified build also runs platform compatibility checks on
            # escaping callbacks that may be skipped in RID-specific publishing.
            subprocess.run(['dotnet', 'build', name + '.csproj', '-c', 'Release',
                            '--disable-build-servers', '-p:NuGetAudit=false'], cwd=project, check=True)
            print(name, 'README build PASS', flush=True)
            for rid in TARGETS:
                output = project / 'published' / rid
                launch = volumes and 'simulator' in rid
                identifier = 'org.nativeaot.volume.p' + uuid.uuid4().hex if launch else None
                extra = ['-p:ApplicationId=' + identifier] if launch else []
                subprocess.run(['dotnet', *probe_command(rid, output, name), name + '.csproj', '-c', 'Release',
                                '--disable-build-servers', '-p:NuGetAudit=false', *extra],
                               cwd=project, check=True)
                app = verify_bundle(project, output, name, FRAMEWORK + '-visionos', rid)
                if role == 'Volumetric':
                    verify_volume(app, identifier)
                if launch:
                    run_volume(volumes, name, identifier, app, OBJ / ('volumes-' + PACK_VERSION))
                print(name, rid, 'README compile PASS', flush=True)
        if archive:
            destination = OBJ / f'SwiftExamples-{PACK_VERSION}.zip'
            snippets = {name: code for name, (code, _) in projects.items()}
            archive_guides(root, snippets, destination, FRAMEWORK + '-visionos', TARGETS)
            print('Swift guide sources', destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('macios', type=Path, help='Path to the restored macios checkout')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--volumes', metavar='UDID', help='Publish both mesh guides and run them on a booted simulator')
    mode.add_argument('--archive', action='store_true', help='Save verified source projects to the macios obj folder')
    args = parser.parse_args()
    check(args.macios, args.archive, args.volumes)
