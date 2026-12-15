#!/usr/bin/env python3
"""Exercise a disposable workload installation from the local NuGet feed."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def check(feed, folder, device):
    cli = folder / 'private CLI'
    env = {**os.environ, 'DOTNET_NOLOGO': '1', 'DOTNET_CLI_UI_LANGUAGE': 'en',
           'DOTNET_CLI_TELEMETRY_OPTOUT': '1', 'DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE': 'true',
           'MSBUILDDISABLENODEREUSE': '1', 'UseSharedCompilation': 'false'}
    for key in ('DOTNETSDK_WORKLOAD_MANIFEST_ROOTS', 'DOTNETSDK_WORKLOAD_PACK_ROOTS'):
        env.pop(key, None)
    subprocess.run([sys.executable, feed / 'bootstrap.py', '--output', cli], check=True, cwd=folder, env=env)

    def run(*command, expect=True):
        # Keep all mutable installer state inside the temporary CLI, even if activation fails.
        result = subprocess.run(['bash', '-ec', '''
            source "$1/activate.sh"
            test "$(command -v dotnet)" = "$1/dotnet"
            test "$DOTNET_CLI_HOME" = "$1/cli-home"
            shift
            exec "$@"
        ''', 'check', cli, *command], check=False, cwd=folder, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=420, text=True)
        if (result.returncode == 0) != expect:
            raise RuntimeError(result.stdout)
        return result.stdout

    def installed(expected):
        listing = run('dotnet', 'workload', 'list')
        if any(line.split()[:1] == ['visionos'] for line in listing.splitlines()) != expected:
            raise RuntimeError(listing)
        if bool(list((cli / 'packs').glob('NativeAOT.visionOS.*/**/bound.json'))) != expected:
            raise RuntimeError('Workload record and installed packs do not agree')

    source = ['--skip-manifest-update', '--source', cli / 'feed']
    installed(False)
    run('dotnet', 'workload', 'install', 'visionos', *source)
    installed(True)
    run('dotnet', 'new', 'visionos', '-n', 'RestoreProbe')
    project = 'RestoreProbe/RestoreProbe.csproj'
    run('dotnet', 'workload', 'uninstall', 'visionos')
    installed(False)
    run('dotnet', 'new', 'list', 'visionos', expect=False)
    error = run('dotnet', 'build', project, expect=False)
    if 'NETSDK1147' not in error or 'visionos' not in error:
        raise RuntimeError(error)
    run('dotnet', 'workload', 'restore', project, *source)
    installed(True)
    run('dotnet', 'build', project)
    run('dotnet', 'new', 'visionos-swiftui', '-n', 'SpatialProbe')
    if (folder / 'SpatialProbe/Checks.cs.in').exists() or '--check' in (folder / 'SpatialProbe/Program.cs').read_text():
        raise RuntimeError('Probe logic leaked into the SwiftUI app template.')
    run('dotnet', 'build', 'SpatialProbe/SpatialProbe.csproj', '-c', 'Release')
    print('PASS workload install, template discovery, uninstall, missing workload and restore')
    print(run(sys.executable, HERE / 'check.py', '--sdk', cli, '--publish',
              *(['--device', device] if device else [])))
    print(run(sys.executable, HERE / 'check-swift-bindings.py', *(['--device', device] if device else [])))
    if device:
        print(run(sys.executable, HERE / 'check-ui.py', device, '--sdk', cli, '--run'))
    print(run(sys.executable, HERE / 'check-scenes.py', *(['--device', device] if device else [])))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--feed', type=Path, default=HERE.parents[2] / 'artifacts/visionos-feed')
    parser.add_argument('--device', help='Booted Apple Vision Pro simulator UDID')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        check(args.feed.resolve(), Path(folder), args.device)
