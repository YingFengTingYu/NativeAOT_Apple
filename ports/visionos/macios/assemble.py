#!/usr/bin/env python3
"""Assemble the local workload, verified C# sources and offline API indexes."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import posixpath
import re
import subprocess
import sys
import tempfile
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import catalog
from access_summary import breakdown
from check_coverage import compare
from check_guides import README, example_command, examples

HERE = Path(__file__).resolve().parent
SAMPLES = ('TextTransfer', 'ComponentWave')


def read_files(path, expected):
    with ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(expected) or set(names) != set(expected):
            raise ValueError(f'Missing, duplicate or unexpected entries in {path.name}')
        return {name: archive.read(name) for name in names}


def sources(path, programs, tfm):
    expected = {'README.md'}
    for name in programs:
        expected.update(f'{name}/{file}' for file in ('Program.cs', 'Welcome.txt', name + '.csproj'))
    files = read_files(path, expected)
    for name, code in programs.items():
        if (files[f'{name}/Program.cs'] != code.encode()
                or ElementTree.fromstring(files[f'{name}/{name}.csproj']).findtext('PropertyGroup/TargetFramework') != tfm):
            raise ValueError('Rebuild the example archive for ' + name)
    return files


def workload_files(obj, version, framework, targets):
    feed = obj / 'workload'
    manifest, = feed.glob('sdk-manifests/*/*/*/WorkloadManifest.json')
    doc = json.loads(manifest.read_bytes())
    directory = manifest.parent.relative_to(feed)
    if doc['version'] != version or directory.name != version or any(
            spec['version'] != version for spec in doc['packs'].values()):
        raise ValueError('Rebuild the private workload for ' + version)
    sdk, = [name for name, spec in doc['packs'].items() if spec['kind'] == 'sdk']
    band, identifier = directory.parts[1:3]
    expected = {'activate.sh', 'bootstrap.py', 'README.md', '.nativeaot-visionos-feed', '.macios-visionos-feed',
                f'{directory}/WorkloadManifest.json', f'{directory}/WorkloadManifest.targets',
                f'{identifier}.Manifest-{band}.{version}.nupkg'}
    expected.update(f'{name}.{version}.nupkg' for name in doc['packs'])
    prefix = 'visionos-macios/'
    files = read_files(obj / f'{sdk}-{version}-osx-arm64.zip', {prefix + name for name in expected})
    for name in expected:
        if files[prefix + name] != (feed / name).read_bytes():
            raise ValueError('Workload archive differs from the staged feed: ' + name)
    with ZipFile(BytesIO(files[f'{prefix}{sdk}.{version}.nupkg'])) as package:
        if package.read(f'lib/{framework}/Microsoft.visionOS.dll') != (obj / 'Microsoft.visionOS.dll').read_bytes():
            raise ValueError('The platform assembly changed after the workload was built')
        for rid in targets:
            for name in ('libSwiftBindings.a', 'swift-bound.json', 'System.Private.CoreLib.dll', 'libbootstrapper.o'):
                base = f'tools/runtime/{rid}/{name}'
                staged, = (obj / 'overlay/packs').glob('*/*/' + base)
                if package.read(base) != staged.read_bytes():
                    raise ValueError('Stale runtime file: ' + base)
    return files


def api_files(obj, previous, version, sdk, targets, *, allow_new_swift_frameworks=(), allow_new_host_frameworks=()):
    host = catalog.load(obj / 'host/coverage.json')
    files = {}
    for name, read, suffix in [('api', catalog.load, 'host/coverage.json'),
                               ('swift', catalog.load_swift, ''), ('headers', catalog.load_headers, '')]:
        current = host if name == 'api' else read(obj)
        if current['sdk'] != sdk or current['minimum'] != host['minimum']:
            raise ValueError('Mismatched SDK or deployment target for ' + name)
        prior = read(previous / suffix) if previous else None
        if prior is not None:
            compare(prior, current, allow_new_swift_frameworks=allow_new_swift_frameworks,
                    allow_new_host_frameworks=allow_new_host_frameworks)
        files[f'visionos-{name}.html'] = catalog.render(
            dict(current, workload=version), prior, allow_new_swift_frameworks=allow_new_swift_frameworks,
            allow_new_host_frameworks=allow_new_host_frameworks).encode()
    for report in ('coverage.json', 'coverage.md', 'pending.md', 'signature-gaps.md', 'swift-generics.md',
                   'compositor-usage.md', 'compositor-usage.json'):
        files['host/' + report] = (obj / 'host' / report).read_bytes()
    files['inventory.json'] = (obj / 'inventory.json').read_bytes()
    for rid in targets:
        files[rid + '.swift.json'] = (obj / rid / 'swift-inventory.json').read_bytes()
    return files, host


def check_links(files):
    for name, data in files.items():
        if not name.endswith('.md'):
            continue
        for target in re.findall(r'\]\(([^)]+)\)', data.decode()):
            path = target.split('#')[0]
            if not path or '://' in path or path.startswith('mailto:'):
                continue
            if posixpath.normpath(posixpath.join(posixpath.dirname(name), path)) not in files:
                raise ValueError(f'Broken link in {name}: {target}')


def verify_install(archive, obj, tfm, targets):
    """Exercise the just-built bundle outside either checkout before it replaces the last one."""
    from probe import verify_bundle
    sys.path.insert(0, str(HERE.parent))
    from check_ipa import verify_default_package

    with tempfile.TemporaryDirectory(prefix='visionOS SDK ') as work:
        folder = Path(work)
        with ZipFile(archive) as package:
            package.extractall(folder)
        root = folder / archive.stem
        env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1',
                   DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='true', MSBUILDDISABLENODEREUSE='1',
                   UseSharedCompilation='false', NUGET_PACKAGES=str(folder / 'packages'))
        for key in ('DOTNETSDK_WORKLOAD_MANIFEST_ROOTS', 'DOTNETSDK_WORKLOAD_PACK_ROOTS'):
            env.pop(key, None)

        def run(*args):
            subprocess.run(args, check=True, cwd=root, env=env, timeout=300)

        def dotnet(*args):
            run('bash', '-ec', """
                source "$PWD/cli/activate.sh"
                test "$(command -v dotnet)" = "$PWD/cli/dotnet"
                test "$DOTNET_CLI_HOME" = "$PWD/cli/cli-home"
                exec dotnet "$@"
            """, 'verify-bundle', *args)

        run('shasum', '-a', '256', '-c', 'SHA256SUMS')
        run(sys.executable, 'visionos-macios/bootstrap.py', '--output', root / 'cli')
        dotnet('workload', 'install', 'visionos', '--source', root / 'cli/feed', '--skip-manifest-update')
        expected = (obj / 'Microsoft.visionOS.dll').read_bytes()
        for sample in (*SAMPLES, 'Apps/Hosted', 'Swift/EnvironmentTextGuide'):
            project = root / 'examples' / sample
            for rid in targets:
                output = root / 'out' / project.name / rid
                simulator = 'simulator' in rid
                # An unqualified build now produces the complete simulator app.
                command = ['build'] if simulator else ['publish', '-r', rid, '-p:EnableCodeSigning=false', '-o', output]
                dotnet(*command, project, '-c', 'Release', '-p:NuGetAudit=false')
                directory = project / 'bin/Release' / tfm / rid
                app = verify_bundle(project, directory, project.name, tfm, rid, signed=simulator)
                verify_default_package(app, rid, output)
                if (directory / 'Microsoft.visionOS.dll').read_bytes() != expected:
                    raise ValueError(f'Unexpected platform assembly for {sample} on {rid}')
                print(f'{sample} {rid} bundle verification PASS', flush=True)


def write_archive(destination, files, verify=None):
    checksums = []
    for name, data in sorted(files.items()):
        if (not name or name.startswith('/') or '\\' in name or any(c in name for c in '\r\n\0')
                or {'', '.', '..'}.intersection(name.split('/')) or name == 'SHA256SUMS'):
            raise ValueError('Invalid bundle path: ' + repr(name))
        checksums.append(sha256(data).hexdigest() + '  ' + name + '\n')
    contents = dict(files, SHA256SUMS=''.join(checksums).encode())
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        tmp = Path(work) / destination.name
        with ZipFile(tmp, 'w') as archive:
            for name, data in sorted(contents.items()):
                mode = ZIP_STORED if name.endswith('.nupkg') else ZIP_DEFLATED
                archive.writestr(ZipInfo(destination.stem + '/' + name), data, compress_type=mode)
        with ZipFile(tmp) as archive:
            failed = archive.testzip()
            if failed:
                raise ValueError('Corrupt bundle entry: ' + failed)
        if verify:
            verify(tmp)
        tmp.replace(destination)


def quickstart(host, version, sdk, xcode, tfm, targets):
    return (HERE / 'quickstart.md.in').read_text().format(
        version=version, sdk=sdk, xcode=xcode, tfm=tfm, access=breakdown(host),
        selected=host['total'], publish='\n'.join(
            example_command("examples/TextTransfer", rid) + f' -o "$PWD/out/{rid}"' for rid in targets)).encode()


def assemble(macios, output, previous, verify=False, *, allow_new_swift_frameworks=(), allow_new_host_frameworks=()):
    sys.path.insert(0, str(macios.resolve() / 'visionos'))
    from build import FRAMEWORK, OBJ, PACK_VERSION, RUNTIME, SDK, TARGETS, XCODE_SDK
    from check_workload import guide_projects

    if RUNTIME.resolve() != HERE.parents[2]:
        raise ValueError('Set VISIONOS_RUNTIME_ROOT to the NativeAOT_Apple checkout running this script')
    tfm = FRAMEWORK + '-visionos'
    files = workload_files(OBJ, PACK_VERSION, FRAMEWORK, TARGETS)
    guide = files['visionos-macios/README.md']
    apps = {name: code for name, (code, _) in guide_projects(guide.decode()).items()}
    for prefix, filename, programs in [('Apps', 'Examples', apps), ('Swift', 'SwiftExamples', examples(README.read_text()))]:
        bundle = sources(OBJ / f'{filename}-{PACK_VERSION}.zip', programs, tfm)
        if prefix == 'Apps' and bundle['README.md'] != guide:
            raise ValueError('Application projects came from a different workload')
        files.update({'examples/' + prefix + '/' + name: data for name, data in bundle.items()})
    for sample in SAMPLES:
        for name in ('Program.cs', 'README.md', sample + '.csproj'):
            files['examples/' + sample + '/' + name] = (HERE / sample / name).read_bytes()
    reports, host = api_files(OBJ, previous, PACK_VERSION, XCODE_SDK, TARGETS,
                              allow_new_swift_frameworks=allow_new_swift_frameworks,
                              allow_new_host_frameworks=allow_new_host_frameworks)
    receipt = dict(workload=PACK_VERSION, tfm=tfm, xcodeSDK=XCODE_SDK, selected=host['total'], pending=host['pending'])
    reports['release.json'] = (json.dumps(receipt, indent=2) + '\n').encode()
    files.update({'api/' + name: data for name, data in reports.items()})
    files['README.md'] = quickstart(host, PACK_VERSION, SDK, XCODE_SDK, tfm, TARGETS)
    result = (output or OBJ) / f'visionOS-{PACK_VERSION}-osx-arm64.zip'
    check_links(files)
    write_archive(result, files, (lambda path: verify_install(path, OBJ, tfm, TARGETS)) if verify else None)
    print(sha256(result.read_bytes()).hexdigest(), result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('macios', type=Path, help='Restored macios checkout with verified builds')
    parser.add_argument('--previous', type=Path, help='An earlier bundle’s api folder for comparison')
    parser.add_argument('--output', type=Path, help='Destination directory, defaults to visionos/obj')
    parser.add_argument('--verify', action='store_true',
                        help='Test private CLI installation and publish sample apps before replacing the bundle')
    parser.add_argument('--allow-new-host-framework', dest='host_frameworks', action='append', default=[],
                        help='Include a new host framework by exact name (repeatable)')
    parser.add_argument('--allow-new-swift-framework', dest='swift_frameworks', action='append', default=[],
                        help='Include this new Swift framework when comparing inventories (repeatable)')
    args = parser.parse_args()
    assemble(args.macios, args.output, args.previous, args.verify, allow_new_swift_frameworks=args.swift_frameworks,
             allow_new_host_frameworks=args.host_frameworks)
