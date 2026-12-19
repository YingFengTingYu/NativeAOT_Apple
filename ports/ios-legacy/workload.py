"""Pack the local workload and install it in an isolated, APFS-cloned .NET CLI."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STAGE = ROOT / 'artifacts/ioslegacy-sdk'
sys.path.insert(0, str(HERE.parent / 'visionos/sdk'))
from feed import tree
from bootstrap import clone, find_sdk


def pack(feed, work, package, version, kind, files, guide):
    # Keep the package metadata independent of the visionOS release feed.
    root = ET.Element('package')
    meta = ET.SubElement(root, 'metadata')
    for key, value in {'id': package, 'version': version, 'authors': 'NativeAOT_Apple',
                       'description': 'NativeAOT iOS Legacy ' + kind, 'readme': 'README.md'}.items():
        ET.SubElement(meta, key).text = value
    ET.SubElement(ET.SubElement(meta, 'packageTypes'), 'packageType', name=kind)
    if any(name.startswith('lib/net11.0/') for name in files):
        ET.SubElement(ET.SubElement(meta, 'dependencies'), 'group', targetFramework='net11.0')
    contents = ET.SubElement(root, 'files')
    files = {**files, 'README.md': guide}
    for name, source in sorted(files.items()):
        ET.SubElement(contents, 'file', src=str(source), target=name)
    spec = work / (package + '.nuspec')
    ET.ElementTree(root).write(spec, encoding='utf-8', xml_declaration=True)
    subprocess.run(['dotnet', 'pack', spec, '-o', feed], cwd=work, check=True)
    with ZipFile(feed / f'{package}.{version}.nupkg') as archive:
        missing = set(files) - set(archive.namelist())
        if missing:
            raise ValueError(f'{package} is missing {sorted(missing)}')
        if any('.sdk/' in name.lower() or name.endswith(('.mobileprovision', '.p12')) for name in archive.namelist()):
            raise ValueError('Unexpected SDK or signing input in pack')


def create(cli, work):
    version = subprocess.check_output(['dotnet', '--version'], text=True).strip()
    system = find_sdk(version)
    if cli == system or system in cli.parents:
        sys.exit('Choose a separate output directory for the private CLI.')
    manifest = max((STAGE / 'manifests').glob('*/*/*/WorkloadManifest.json'),
                   key=lambda path: tuple(map(int, path.parent.name.split('.'))))
    spec = json.loads(manifest.read_text())
    band = manifest.parents[2].name
    sdk, = spec['packs']
    template = sdk.replace('.Sdk.', '.Templates.')
    spec['workloads']['ioslegacy']['packs'].append(template)
    revision = spec['version']
    spec['packs'][template] = {'kind': 'template', 'version': revision}
    source = STAGE / 'packs' / sdk / revision
    feed = cli / 'feed'
    feed.mkdir(parents=True)
    files = {}
    for name in ['lib/net11.0', 'tools', 'Sdk', 'runtime']:
        files.update(tree(source / name, name + '/'))
    files = {name: path for name, path in files.items() if path.suffix != '.pdb'}
    for name in ['LICENSE.TXT', 'THIRD-PARTY-NOTICES.TXT']:
        files['notices/' + name] = ROOT / name
    guide = HERE / 'README.md'
    pack(feed, work, sdk, revision, 'DotnetPlatform', files, guide)
    pack(feed, work, template, revision, 'Template', tree(HERE / 'template', 'content/ioslegacy/'), guide)
    for name in ['dotnet', 'host', 'shared', 'templates', 'sdk/' + version,
                 'LICENSE.txt', 'ThirdPartyNotices.txt']:
        clone(system / name, cli / name)
    for path in (system / 'packs').iterdir():
        if path.name.startswith(('Microsoft.NETCore.App.Ref', 'Microsoft.NETCore.App.Host.osx-arm64',
                                 'Microsoft.AspNetCore.App.Ref', 'Microsoft.iOS.', 'Microsoft.NET.Runtime.',
                                 'Microsoft.NETCore.App.Runtime.')):
            clone(path, cli / 'packs' / path.name)
    manifests = Path('sdk-manifests') / band
    for path in (system / manifests).iterdir():
        if path.is_dir() and path.name.startswith('microsoft.'):
            clone(path, cli / manifests / path.name)
    target = cli / 'sdk-manifests' / manifest.parent.relative_to(STAGE / 'manifests')
    shutil.copytree(manifest.parent, target)
    (target / manifest.name).write_text(json.dumps(spec, indent=2))
    pack(feed, work, 'nativeaot.ioslegacy.Manifest-' + band, revision,
         'DotnetPlatform', tree(target, 'data/'), guide)
    shutil.copy2(HERE / 'activate.sh', cli)
    (cli / '.ioslegacy-cli').touch()


if __name__ == '__main__':
    output = ROOT / 'artifacts/ioslegacy-cli'
    if output.exists() and not (output / '.ioslegacy-cli').is_file():
        sys.exit('Existing output is not a private iOS Legacy CLI.')
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        create(work / 'cli', work)
        if output.exists():
            output.rename(work / 'previous')
        (work / 'cli').rename(output)
        try:
            subprocess.run(['bash', '-ec', 'source ./activate.sh; dotnet workload install ioslegacy --source "$PWD/feed" --skip-manifest-update; dotnet new list ioslegacy'],
                           cwd=output, check=True)
        except BaseException:
            output.rename(work / 'failed')
            if (work / 'previous').exists():
                (work / 'previous').rename(output)
            raise
    print(f'source "{output}/activate.sh"')
