#!/usr/bin/env python3
"""Produce a local NuGet workload feed from the same staging layout as install.py."""
import argparse
import json
import re
from pathlib import Path
import shutil
import tempfile
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from install import FRAMEWORK, HERE, ROOT, install, run, write_json


def pack(feed, work, package, version, kind, files, guide_path):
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
    files['README.md'] = guide_path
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
    return pack_stage(feed, work, install(work / 'stage'))


def pack_stage(feed, work, sdk, guide_path=HERE / 'README.md'):
    # The caller owns this temporary staging directory. Adding template packs
    # updates its manifest, so never pass a live workload installation.
    stage = sdk.parents[2]
    if not stage.is_relative_to(work) or sdk.parents[1].name != 'packs':
        raise ValueError('Expected an SDK pack in the temporary staging directory')
    manifest, = (stage / 'manifests').glob('*/*/*/WorkloadManifest.json')
    version = sdk.name
    band, identifier = manifest.parents[2].name, manifest.parents[1].name
    spec = json.loads(manifest.read_text())
    template = sdk.parent.name.replace('.Sdk.', '.Templates.')
    spec['workloads']['visionos']['packs'].append(template)
    spec['packs'][template] = {'kind': 'template', 'version': version}
    write_json(manifest, spec)
    feed.mkdir()
    pack(feed, work, sdk.parent.name, version, 'DotnetPlatform', tree(sdk), guide_path)
    pack(feed, work, template, version, 'Template', tree(stage / 'templates', 'content/'), guide_path)
    pack(feed, work, f'{identifier}.Manifest-{band}', version, 'DotnetPlatform', tree(manifest.parent, 'data/'), guide_path)
    shutil.copytree(stage / 'manifests', feed / 'sdk-manifests')
    for file in ('bootstrap.py', 'activate.sh'):
        shutil.copy2(HERE / file, feed)
    # The portable archive has no source tree. Include exact host requirements and
    # retain the usage instructions without repository-relative links.
    stamp = json.loads(next((sdk / 'tools/runtime').glob('*/toolchain.json')).read_text())
    guide = guide_path.read_text()
    guide = re.sub(r'\[([^\]]+)\]\(\.\./[^)]+\)', r'\1', guide)
    title, body = guide.split('\n', 1)
    requirements = (f"工作负载 {version} 使用 .NET SDK {stamp['dotnet']}、visionOS SDK {stamp['sdk']} "
                    f"（构建号 {stamp['sdkBuild']}）。")
    if guide_path == HERE / 'README.md':
        # Custom feeds provide their own isolated CLI paths and installation steps.
        requirements += ("首次安装请在本目录执行 `python3 bootstrap.py`，再执行脚本输出的两条命令。"
                         "源码构建和绑定开发章节需另备 NativeAOT_Apple 源码。")
    (feed / 'README.md').write_text(title + '\n\n' + requirements + '\n' + body)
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
