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
from config import ROOT, sdk_version


def check(root, device, folder, use_run):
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
    shutil.copy2(ROOT / 'ports/visionos/Sample/ProbeView.swift', folder / 'SceneProbe')
    activity = (ROOT / 'ports/visionos/Sample/ActivityProbe.m').read_text()
    (folder / 'SceneProbe/ActivityProbe.m').write_text(activity.replace('VISIONOS_TEST_SDK', sdk_version('xrsimulator')))
    project = folder / 'SceneProbe/SceneProbe.csproj'
    project.write_text(project.read_text().replace('</Project>',
        '<ItemGroup><VisionOSSwiftSource Include="ProbeView.swift" /><VisionOSNativeSource Include="ActivityProbe.m" /></ItemGroup></Project>'))
    output = folder / 'published'
    identifier = 'org.nativeaot.test.' + uuid.uuid4().hex
    scheme = 'visionprobe' + uuid.uuid4().hex
    info = {'CFBundleURLTypes': [{'CFBundleURLName': identifier, 'CFBundleURLSchemes': [scheme]}]}
    if not use_run:
        # Exercise the opt-in branch on the direct publish/install test path.
        info['UIBackgroundModes'] = ['remote-notification']
    (folder / 'SceneProbe/Info.plist').write_bytes(plistlib.dumps(info))
    if use_run:
        env['VISION_SIM'] = device
        launch = ['dotnet', 'run', '--project', 'SceneProbe', '-c', 'Release',
                  '-p:ApplicationId=' + identifier, '--', '--check', scheme]
    else:
        run('dotnet', 'publish', 'SceneProbe', '-c', 'Release', '-r', 'visionossimulator-arm64', '-o', output,
            '-p:ApplicationId=' + identifier, timeout=240)
        bundle = output / 'SceneProbe.app'
        published = plistlib.loads((bundle / 'Info.plist').read_bytes())
        if published.get('UIBackgroundModes') != info['UIBackgroundModes']:
            raise ValueError('Missing background notification mode')
        if published['CFBundleIdentifier'] != identifier:
            raise ValueError('Bundle identifier mismatch')
        run('xcrun', 'simctl', 'install', device, bundle)
        launch = ['xcrun', 'simctl', 'launch', '--console', device, identifier, '--check', scheme]
    log = folder / 'scene.log'
    try:
        with log.open('w') as stream, subprocess.Popen(
                launch, env=env, cwd=folder, stdout=stream, stderr=subprocess.STDOUT) as process:
            try:
                deadline = time.monotonic() + (240 if use_run else 45)
                while time.monotonic() < deadline:
                    output = log.read_text(errors='replace')
                    if ('UIKit background callbacks PASS' in output and 'UIKit secure restoration PASS' in output and
                            'Objective-C object and selector PASS' in output and
                            'Foundation collections PASS' in output and
                            'Foundation dictionary PASS' in output and 'UIKit scene configuration PASS' in output and
                            'UIKit window delegate PASS' in output and 'UIKit activities PASS' in output and 'RealityKit hierarchy and System.Numerics PASS' in output and
                            'ARKit tracking inputs PASS' in output and 'ARKit providers PASS' in output and
                            'Spatial geometry PASS' in output and
                            'Swift frameworks PASS' in output and 'ARKit authorization query PASS' in output and
                            ('worldTracking=False' in output or 'ARKit event stream PASS' in output) and
                            'WebKit local HTML PASS' in output and 'UIKit host PASS ' + identifier in output and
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
        subprocess.run(['xcrun', 'simctl', 'uninstall', device, identifier], timeout=60, check=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('device', help='Booted Apple Vision Pro simulator UDID')
    parser.add_argument('--sdk', type=Path, default=ROOT / 'artifacts/visionos-sdk')
    parser.add_argument('--run', action='store_true', help='Use dotnet run instead of publish and manual install')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        check(args.sdk.resolve(), args.device, Path(temp), args.run)
