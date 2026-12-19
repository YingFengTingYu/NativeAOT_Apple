#!/usr/bin/env python3
"""Assemble an offline iOS Legacy feed using a local build and universal reference applications."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ARTIFACTS = HERE.parents[1] / 'artifacts'
CLI = ARTIFACTS / 'ioslegacy-cli'
SDK = ARTIFACTS / 'obj/iPhoneOS9.3.sdk'


def imports(cpu, programs):
    images = {}
    for program in programs:
        def inspect(tool, option):
            return subprocess.check_output(['xcrun', tool, '-arch', cpu, option, program], text=True)
        if not re.search(r'LC_VERSION_MIN_IPHONEOS\s+cmdsize \d+\s+version 7\.0\s+sdk 9\.3\b', inspect('otool', '-l')):
            raise ValueError(f'Expected a 9.3 device reference build for {cpu}')
        for line in inspect('otool', '-L').splitlines()[1:]:
            match = re.fullmatch(r'\s*(/\S+) \(compatibility version ([0-9.]+), current version ([0-9.]+)\)', line)
            if not match or not line.strip().startswith(('/usr/lib/', '/System/Library/Frameworks/')):
                raise ValueError(line)
            path, compat, current = match.groups()
            name = Path(path).name.split('.')[0]
            info = images.setdefault(name, dict(path=path, compat=compat, current=current, symbols=set()))
            if (info['path'], info['compat'], info['current']) != match.groups():
                raise ValueError('Inconsistent system library versions for ' + name)
        for line in inspect('nm', '-um').splitlines():
            match = re.search(r'external (\S+) \(from (\S+)\)$', line)
            if not match:
                raise ValueError(line)
            symbol, library = match.groups()
            images[library]['symbols'].add(symbol)
    for info in images.values():
        info['symbols'] = sorted(info['symbols'])
    return images


def native(dest, programs, wind):
    tables = {}
    for cpu in ['armv7', 'arm64']:
        tables[cpu] = imports(cpu, programs)
        target = dest / cpu
        target.mkdir(parents=True)
        for path in [HERE / 'Platform' / name for name in ['Host.m', 'LegacyUIKit.m', 'Blocks.m', 'Messaging.g.m']] + [wind]:
            arc = path.name in ('Host.m', 'LegacyUIKit.m')
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            obj = target / (digest + ('.arc.o' if arc else '.o'))
            subprocess.run(['xcrun', 'clang', '-target', cpu + '-apple-ios7.0', '-isysroot', SDK,
                            '-O2', '-fPIC', '-fblocks', '-Werror=unguarded-availability', '-DNATIVEAOT_IOSLEGACY=1',
                            *(['-fobjc-arc'] if arc else []), '-c', path.name, '-o', obj], cwd=path.parent, check=True)
    (dest / 'imports.json').write_text(json.dumps(tables, indent=2, sort_keys=True) + '\n')


def check(name, data):
    if (any(part.lower().endswith('.sdk') for part in Path(name).parts)
            or name.lower().endswith(('.tbd', '.p12', '.key', '.mobileprovision', '.provisionprofile', '.pdb'))
            or any(path in data for path in [str(Path.home()).encode(), b'/private/var/folders/', b'BEGIN PRIVATE KEY'])):
        raise ValueError('Unexpected local or restricted input in ' + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--windengine', required=True, type=Path)
    parser.add_argument('programs', nargs='+', type=Path, help='Universal executables linked against the 9.3 SDK')
    args = parser.parse_args()
    wind = args.windengine.resolve() / 'src/platforms/WindEngine.Platforms.iOS.Legacy/Native/legacy_random.c'
    with tempfile.TemporaryDirectory(dir=ARTIFACTS) as tmp:
        kit = Path(tmp) / 'ioslegacy'
        feed = kit / 'feed'
        feed.mkdir(parents=True)
        manifest, = CLI.glob('sdk-manifests/*/nativeaot.ioslegacy/*/WorkloadManifest.json')
        version = manifest.parent.name
        shutil.copytree(manifest.parent, kit / manifest.parent.relative_to(CLI))
        packages = list((CLI / 'feed').glob(f'*.{version}.nupkg'))
        if len(packages) != 3:
            raise ValueError('Expected the manifest, template and SDK packages')
        for package in packages:
            with ZipFile(package) as archive:
                for name in archive.namelist():
                    check(name, archive.read(name))
            shutil.copy2(package, feed)
        for name in ['README.md', 'activate.sh', 'install-sdk.sh', 'install-sdk.py', 'audit.py']:
            shutil.copy2(HERE / name, kit)
        shutil.copy2(HERE.parent / 'visionos/sdk/bootstrap.py', kit / '_cli.py')
        native(kit / 'link-only', args.programs, wind)
        output = ARTIFACTS / f'NativeAOT.iOSLegacy.Sdk.net11.0-{version}-osx-arm64.zip'
        with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
            for item in sorted(kit.rglob('*')):
                if item.is_file():
                    name = item.relative_to(tmp).as_posix()
                    check(name, item.read_bytes())
                    archive.write(item, name)
        print(hashlib.sha256(output.read_bytes()).hexdigest(), output)


if __name__ == '__main__':
    main()
