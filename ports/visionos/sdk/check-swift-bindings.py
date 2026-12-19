"""Check automatic C# bindings from a multi-file Swift module in a normal application."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'apple'))
from config import TARGETS
from publish import run, verify


def check(folder, device):
    project = folder / 'Swift bindings'
    shutil.copytree(HERE.parent / 'SwiftBindings', project, ignore=shutil.ignore_patterns('bin', 'obj'))
    for rid in TARGETS:
        output = folder / rid
        # A build server owned by another temporary CLI session may exit
        # while this probe is publishing. Keep test processes independent.
        run('dotnet', 'build', project, '--disable-build-servers', '-c', 'Release', '-r', rid, '-p:CodesignKey=-', '-o', output, cwd=folder)
        bundle = output / 'SwiftSample.app'
        binary = bundle / 'SwiftSample'
        verify(binary, rid.split('-')[0])
        run('codesign', '--verify', '--strict', bundle)
        report, = (project / 'obj').glob(f'**/{rid}/visionos-swift/swift-bound.json')
        rows = json.loads(report.read_text())['symbols']
        statuses = {row['name']: row['status'] for row in rows}
        expected = {'add(_:to:)': 'direct', 'ratio(_:_:)': 'direct', 'identity(_:)': 'generic',
                    'greet(_:)': 'swift-wrapper', 'echo(_:fail:)': 'swift-async', 'Meter.copy(if:)': 'swift-wrapper',
                    'Meter.Sample.Unit.meters': 'swift-wrapper', 'Meter.Sample.unit': 'swift-wrapper',
                    'orderedIDs(_:)': 'swift-wrapper', 'rotatedPoints(_:)': 'swift-wrapper',
                    'echoFocus(_:)': 'swift-wrapper',
                    'transformedPoint(_:by:)': 'swift-wrapper',
                    'transformRows(_:)': 'swift-wrapper', 'swapColumns(_:)': 'swift-wrapper',
                    'TupleValues.next()': 'swift-wrapper', 'TupleValues.limits': 'swift-wrapper',
                    'orderedIndices(_:)': 'swift-wrapper', 'delayedSamples(_:)': 'swift-async',
                    'selectedPoints(_:indices:)': 'swift-async',
                    'translations(_:)': 'swift-wrapper', 'delayedMap(_:)': 'swift-async',
                    'Meter.readings(_:)': 'swift-async'}
        if any(statuses.get(name) != value for name, value in expected.items()):
            raise RuntimeError(statuses)
        if any(row.get('managed') for row in rows if row['name'] in ('hidden()', 'internalOnly()')):
            raise RuntimeError('Non-public or unavailable APIs were bound')
        links = {row['name']: row['imports'] for row in rows if 'imports' in row}
        if set(links['Meter.value']) != {'get', 'set'} or set(links['DelayedMeter.value']) != {'get'}:
            raise RuntimeError('Swift read-only and writable accessors were not distinguished')
        if any(set(links[key]) != {'call'} for key in ['add(_:to:)', 'echo(_:fail:)']):
            raise RuntimeError('Missing direct or async Swift import')
        native = subprocess.check_output(['xcrun', 'nm', '-gjU', report.parent / 'libSwiftBindings.a'],
                                         text=True).splitlines()
        for row in rows:
            if bool(row.get('imports')) != (row['status'] in ('direct', 'swift-wrapper', 'swift-async')):
                raise RuntimeError(f'Unexpected Swift import status: {row}')
            for link in row.get('imports', {}).values():
                if '_' + link['entryPoint'] not in native:
                    raise RuntimeError(f'Undeclared Swift linker symbol: {link}')
        if device and rid == 'visionossimulator-arm64':
            result = subprocess.run(['xcrun', 'simctl', 'spawn', device, binary],
                                    stderr=subprocess.STDOUT, stdout=subprocess.PIPE, timeout=60, text=True)
            if result.returncode or any(marker not in result.stdout for marker in
                                        ('Swift bindings PASS', 'Swift tuple evaluation and ownership PASS',
                                         'Swift dictionary key equality and ownership PASS',
                                         'Swift app-defined focus types PASS', 'Swift nullable SIMD input and output PASS',
                                         'Swift asynchronous array snapshots PASS')):
                raise RuntimeError(result.stdout)
            print(result.stdout)
    # A no-op build must reuse the generated sources, including after switching RIDs.
    stamp = report.stat().st_mtime_ns
    run('dotnet', 'build', project, '--disable-build-servers', '-c', 'Release', '-r', rid, cwd=folder)
    if report.stat().st_mtime_ns != stamp:
        raise RuntimeError('Swift generator ran on an unchanged project')
    (project / 'Added.swift').write_text('public func added() -> Int32 { 42 }\n')
    run('dotnet', 'build', project, '--disable-build-servers', '-c', 'Release', '-r', rid, cwd=folder)
    if 'added()' not in report.read_text():
        raise RuntimeError('New Swift input was ignored')
    (project / 'Added.swift').unlink()
    run('dotnet', 'build', project, '--disable-build-servers', '-c', 'Release', '-r', rid, cwd=folder)
    if 'added()' in report.read_text():
        raise RuntimeError('Removed Swift input remains in the generated API')
    print('PASS Swift API filtering, incremental build, device and simulator bundles')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', help='Booted Apple Vision Pro simulator UDID')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder), args.device)
