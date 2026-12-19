#!/usr/bin/env python3
"""Install the binary workload into a new private .NET CLI on Apple Silicon."""
import argparse
import json
from pathlib import Path
import platform
import plistlib
import re
import shlex
import shutil
import subprocess
import tempfile

from _cli import clone, find_sdk

HERE = Path(__file__).resolve().parent


def prepare_linker(dest):
    # Generate text interfaces locally from the reference programs' own dyld
    # dependencies. No headers or Apple SDK files are needed for this operation.
    shutil.copytree(HERE / 'link-only', dest)
    for cpu, images in json.loads((dest / 'imports.json').read_text()).items():
        for name, image in images.items():
            if cpu not in ('armv7', 'arm64') or not re.fullmatch(r'[a-zA-Z0-9_+]+', name):
                raise ValueError('Invalid link-only input')
            folder = dest / cpu
            if image['path'].startswith('/System/Library/Frameworks/'):
                folder /= name + '.framework'
                folder.mkdir()
            interface = ['--- !tapi-tbd', 'tbd-version: 4', f'targets: [ {cpu}-ios ]',
                         'install-name: ' + json.dumps(image['path']),
                         'current-version: ' + image['current'], 'compatibility-version: ' + image['compat']]
            if image['symbols']:
                interface.extend(['exports:', f'  - targets: [ {cpu}-ios ]',
                                  '    symbols: ' + json.dumps(image['symbols'])])
            (folder / (name + '.tbd')).write_text('\n'.join([*interface, '...', '']))


def prepare(root, system, source):
    for item in ['dotnet', 'host', 'shared', 'templates', 'LICENSE.txt', 'ThirdPartyNotices.txt',
                 'sdk/11.0.100', 'packs/Microsoft.NETCore.App.Ref', 'packs/Microsoft.NETCore.App.Host.osx-arm64',
                 'packs/Microsoft.AspNetCore.App.Ref']:
        clone(system / item, root / item)
    manifests = Path('sdk-manifests/11.0.100')
    for directory in (system / manifests).iterdir():
        if directory.is_dir() and directory.name.startswith('microsoft.'):
            clone(directory, root / manifests / directory.name)
    shutil.copytree(HERE / manifests / 'nativeaot.ioslegacy', root / manifests / 'nativeaot.ioslegacy')
    shutil.copytree(HERE / 'feed', root / 'feed')
    for file in ['activate.sh', 'audit.py']:
        shutil.copy2(HERE / file, root)
    (root / '.ioslegacy-cli').touch()
    if source:
        settings = plistlib.loads((source / 'SDKSettings.plist').read_bytes())
        if settings['CanonicalName'] != 'iphoneos9.3':
            raise ValueError('Use the iPhoneOS9.3.sdk device SDK from Xcode 7.3.1.')
        sdk = root / 'iPhoneOS9.3.sdk'
        clone(source.resolve(), sdk)
        (sdk / 'SDKSettings.json').write_text(json.dumps(settings))
    else:
        prepare_linker(root / 'link-only')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--sysroot', type=Path, help='Path to an Apple iPhoneOS9.3.sdk')
    inputs.add_argument('--link-only', action='store_true', help='Use precompiled native sources and limited imports')
    args = parser.parse_args()
    if (platform.system(), platform.machine()) != ('Darwin', 'arm64'):
        parser.error('Use an Apple Silicon Mac.')
    output = args.output.expanduser().resolve()
    system = find_sdk('11.0.100')
    if output.exists() or system in output.parents:
        parser.error('Choose a fresh directory outside the installed .NET SDK.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp) / 'dotnet-root'
        prepare(root, system, args.sysroot)
        subprocess.run(['bash', '-ec', 'source ./activate.sh; dotnet workload install ioslegacy '
                        '--source "$PWD/feed" --skip-manifest-update; dotnet new list ioslegacy'],
                       cwd=root, check=True)
        root.rename(output)
    print('source ' + shlex.quote(str(output / 'activate.sh')))


if __name__ == '__main__':
    main()
