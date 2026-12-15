#!/usr/bin/env python3
"""Instantiate the template in an isolated hive and verify a real UIKit scene on Simulator."""
import argparse
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'apple'))
from config import ROOT


def check(root, device, folder):
    env = dict(os.environ)
    installed = (root / '.nativeaot-visionos-cli').is_file()
    if not installed:
        env.update(DOTNETSDK_WORKLOAD_MANIFEST_ROOTS=str(root / 'manifests'),
                   DOTNETSDK_WORKLOAD_PACK_ROOTS=str(root))

    def run(*command, timeout=120, **kwargs):
        subprocess.run(command, cwd=folder, env=env, timeout=timeout, check=True, **kwargs)

    hive = []
    if not installed:
        hive = ['--debug:custom-hive', folder / 'hive']
        run('dotnet', 'new', 'install', root / 'templates', *hive)
    run('dotnet', 'new', 'visionos', '-n', 'SceneProbe', *hive)
    if (folder / 'SceneProbe/Checks.cs').exists() or '--check' in (folder / 'SceneProbe/Program.cs').read_text():
        raise ValueError('Test code leaked into the project template')
    shutil.copy2(ROOT / 'ports/visionos/Sample/Checks.cs', folder / 'SceneProbe')
    output = folder / 'published'
    identifier = 'org.nativeaot.test.' + uuid.uuid4().hex
    scheme = 'visionprobe' + uuid.uuid4().hex
    (folder / 'SceneProbe/Info.plist').write_bytes(plistlib.dumps({
        'CFBundleURLTypes': [{'CFBundleURLName': identifier, 'CFBundleURLSchemes': [scheme]}]
    }))
    run('dotnet', 'publish', 'SceneProbe', '-c', 'Release', '-o', output,
        '-p:ApplicationId=' + identifier, timeout=240)
    bundle = output / 'SceneProbe.app'
    if plistlib.loads((bundle / 'Info.plist').read_bytes())['CFBundleIdentifier'] != identifier:
        raise ValueError('Bundle identifier mismatch')
    run('xcrun', 'simctl', 'install', device, bundle)
    log = folder / 'scene.log'
    try:
        with log.open('w') as stream, subprocess.Popen(
                ['xcrun', 'simctl', 'launch', '--console', device, identifier, '--check', scheme],
                stdout=stream, stderr=subprocess.STDOUT) as process:
            try:
                deadline = time.monotonic() + 45
                while time.monotonic() < deadline:
                    output = log.read_text(errors='replace')
                    if ('WebKit local HTML PASS' in output and 'UIKit host PASS ' + identifier in output and
                            'UIKit open PASS' in output and
                            'UIKit URL PASS ' + scheme + ' test /hello' in output):
                        print(output)
                        return
                    if process.poll() is not None or 'Exception' in output:
                        raise RuntimeError(output)
                    time.sleep(0.2)
                raise TimeoutError(output)
            finally:
                if process.poll() is None:
                    process.terminate()
    finally:
        run('xcrun', 'simctl', 'uninstall', device, identifier)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('device', help='Booted Apple Vision Pro simulator UDID')
    parser.add_argument('--sdk', type=Path, default=ROOT / 'artifacts/visionos-sdk')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        check(args.sdk.resolve(), args.device, Path(temp))
