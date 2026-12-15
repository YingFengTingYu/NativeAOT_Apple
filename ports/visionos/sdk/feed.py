#!/usr/bin/env python3
"""Produce a local NuGet workload feed from the same staging layout as install.py."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from install import FRAMEWORK, HERE, ROOT, install, run, write_json


def pack(feed, work, package, version, kind, files):
    spec = ET.Element('package')
    metadata = ET.SubElement(spec, 'metadata')
    for key, value in {'id': package, 'version': version, 'authors': 'NativeAOT_Apple',
                       'description': 'NativeAOT visionOS ' + kind, 'readme': 'README.md'}.items():
        ET.SubElement(metadata, key).text = value
    ET.SubElement(ET.SubElement(metadata, 'packageTypes'), 'packageType', name=kind)
    frameworks = {path.split('/')[1] for path in files if path.startswith('lib/')}
    if frameworks:
        dependencies = ET.SubElement(metadata, 'dependencies')
        for framework in sorted(frameworks):
            ET.SubElement(dependencies, 'group', targetFramework=framework)
    items = ET.SubElement(spec, 'files')
    files['README.md'] = HERE / 'README.md'
    for target, source in sorted(files.items()):
        ET.SubElement(items, 'file', src=str(source), target=target)
    nuspec = work / (package + '.nuspec')
    ET.ElementTree(spec).write(nuspec, encoding='utf-8', xml_declaration=True)
    run('dotnet', 'pack', nuspec, '-o', feed, cwd=work)
    with ZipFile(feed / f'{package}.{version}.nupkg') as archive:
        missing = set(files) - set(archive.namelist())
        if missing:
            raise RuntimeError(f'{package} is missing {sorted(missing)}')


def tree(folder, prefix=''):
    return {prefix + path.relative_to(folder).as_posix(): path for path in folder.rglob('*')
            if path.is_file() and '__pycache__' not in path.parts}


def build(feed, work):
    stage = work / 'stage'
    sdk = install(stage)
    manifest, = (stage / 'manifests').glob('*/*/*/WorkloadManifest.json')
    version = sdk.name
    band, identifier = manifest.parents[2].name, manifest.parents[1].name
    spec = json.loads(manifest.read_text())
    template = sdk.parent.name.replace('.Sdk.', '.Templates.')
    spec['workloads']['visionos']['packs'].append(template)
    spec['packs'][template] = {'kind': 'template', 'version': version}
    write_json(manifest, spec)
    feed.mkdir()
    pack(feed, work, sdk.parent.name, version, 'DotnetPlatform', tree(sdk))
    pack(feed, work, template, version, 'Template', tree(stage / 'templates', 'content/'))
    pack(feed, work, f'{identifier}.Manifest-{band}', version, 'DotnetPlatform', tree(manifest.parent, 'data/'))
    shutil.copytree(stage / 'manifests', feed / 'sdk-manifests')
    for file in ('bootstrap.py', 'activate.sh', 'README.md'):
        shutil.copy2(HERE / file, feed)
    (feed / '.nativeaot-visionos-feed').touch()
    return f'NativeAOT.visionOS-{FRAMEWORK}-{version}-osx-arm64'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/visionos-feed')
    parser.add_argument('--archive', action='store_true', help='Create a portable, versioned zip next to the feed')
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists() and not (output / '.nativeaot-visionos-feed').is_file():
        parser.error('Choose an unused output directory for the feed.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        work = Path(folder)
        feed = work / 'feed'
        name = build(feed, work)
        if args.archive:
            archive = work / (name + '.zip')
            with ZipFile(archive, 'w') as package:
                for target, file in sorted(tree(feed).items()):
                    package.write(file, name + '/' + target)
            archive.replace(output.parent / archive.name)
            print('Workload archive:', output.parent / archive.name)
        old = work / 'previous'
        if output.exists():
            output.rename(old)
        try:
            feed.rename(output)
        except OSError:
            if old.exists():
                old.rename(output)
            raise
    print('Workload feed:', output)


if __name__ == '__main__':
    main()
