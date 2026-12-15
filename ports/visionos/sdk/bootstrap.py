#!/usr/bin/env python3
"""Provision a private dotnet CLI with the manifest from this local workload feed."""
import argparse
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

FEED = Path(__file__).resolve().parent
DEFAULT = Path.home() / '.local/share/NativeAOT_Apple/visionos-cli'


def find_sdk(version):
    for line in subprocess.check_output(['dotnet', '--list-sdks'], text=True).splitlines():
        if line.startswith(version + ' ['):
            return Path(line[len(version) + 2:-1]).resolve().parent
    raise SystemExit(f'Install the matching .NET SDK {version} before preparing this workload.')


def clone(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.is_file():
        shutil.copy2(source, destination)
    elif source.stat().st_dev == destination.parent.stat().st_dev:
        # Apple File System can share the SDK's blocks without linking installer writes.
        subprocess.run(['cp', '-cR', source, destination], check=True)
    else:
        shutil.copytree(source, destination, symlinks=True)


def prepare(root):
    manifest, = (FEED / 'sdk-manifests').glob('*/*/*/WorkloadManifest.json')
    spec = json.loads(manifest.read_text())
    sdk, = (name for name, pack in spec['packs'].items() if pack['kind'] == 'sdk')
    package = FEED / f"{sdk}.{spec['packs'][sdk]['version']}.nupkg"
    with ZipFile(package) as archive:
        stamp = next(name for name in archive.namelist() if name.endswith('/toolchain.json'))
        version = json.loads(archive.read(stamp))['dotnet']
    system = find_sdk(version)
    if system == root or system in root.parents:
        raise SystemExit('Choose a destination outside the source SDK.')
    band = manifest.parents[2].name
    for item in ['dotnet', 'host', 'shared', 'templates', 'LICENSE.txt', 'ThirdPartyNotices.txt',
                 'sdk/' + version, 'packs/Microsoft.NETCore.App.Ref', 'packs/Microsoft.NETCore.App.Host.osx-arm64',
                 'packs/Microsoft.AspNetCore.App.Ref']:
        clone(system / item, root / item)
    manifests = Path('sdk-manifests') / band
    for directory in (system / manifests).iterdir():
        if directory.is_dir() and directory.name != manifest.parents[1].name:
            clone(directory, root / manifests / directory.name)
    shutil.copytree(manifest.parent, root / manifest.parent.relative_to(FEED))
    for package in FEED.glob('*.nupkg'):
        clone(package, root / 'feed' / package.name)
    shutil.copy2(FEED / 'activate.sh', root)
    (root / '.nativeaot-visionos-cli').touch()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=DEFAULT)
    args = parser.parse_args()
    output = args.output.expanduser().resolve()
    if output.exists():
        parser.error('Use a new directory. An existing SDK will never be overwritten.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        root = Path(folder) / 'dotnet-root'
        prepare(root)
        root.rename(output)
    print('source ' + shlex.quote(str(output / 'activate.sh')))
    print('dotnet workload install visionos --source "$VISIONOS_WORKLOAD_FEED" --skip-manifest-update')


if __name__ == '__main__':
    main()
