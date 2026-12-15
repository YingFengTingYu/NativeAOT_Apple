"""Exercise a SwiftUI application lifecycle and an actual RealityView in Simulator."""
import argparse
import plistlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'apple'))
from config import TARGETS
from publish import run, verify


def probe(device, identifier, folder, window_only, styled=False):
    options = ['--window-only'] if window_only else []
    markers = ['SwiftUI environment PASS', 'SwiftUI scene Active', 'SwiftUI window PASS'] if window_only else [
        'SwiftUI environment PASS', 'SwiftUI scene Active', 'SwiftUI space Opened', 'RealityView content PASS', 'RealityKit casts PASS', 'RealityView update PASS', 'SwiftUI immersion PASS']
    if styled:
        options.append('--styled')
        markers.extend(['SwiftUI selected style PASS', 'SwiftUI scene window size PASS'])
    log = folder / 'scene.log'
    with log.open('w') as stream, subprocess.Popen(
            ['xcrun', 'simctl', 'launch', '--console', device, identifier, '--check', *options],
            stdout=stream, stderr=subprocess.STDOUT) as proc:
        try:
            deadline = time.monotonic() + 50
            while time.monotonic() < deadline:
                text = log.read_text(errors='replace')
                if proc.poll() is not None or 'Exception' in text or 'SwiftUI space Error' in text:
                    raise RuntimeError(text)
                if all(m in text for m in markers):
                    print(text)
                    return
                time.sleep(0.2)
            raise TimeoutError(text)
        finally:
            subprocess.run(['xcrun', 'simctl', 'terminate', device, identifier], check=False, timeout=20)
            if proc.poll() is None:
                proc.terminate()


def check(folder, device):
    source = folder / 'SwiftScenes'
    shutil.copytree(HERE.parent / 'SwiftScenes', source, ignore=shutil.ignore_patterns('bin', 'obj'))
    shutil.copy2(source / 'Checks.cs.in', source / 'Program.cs')
    with (source / 'Scenes.swift').open('a') as swift:
        swift.write((source / 'WindowMetrics.swift.in').read_text())
    identifier = 'org.nativeaot.scenes.' + uuid.uuid4().hex
    for rid in TARGETS:
        output = folder / rid
        run('dotnet', 'publish', source, '-c', 'Release', '-r', rid, '-o', output,
            '-p:ApplicationId=' + identifier, cwd=folder)
        bundle = output / 'SwiftScenes.app'
        verify(bundle / 'SwiftScenes', rid.split('-')[0])
        run('codesign', '--verify', '--strict', bundle)
        manifest = plistlib.loads((bundle / 'Info.plist').read_bytes())['UIApplicationSceneManifest']
        if not manifest['UIApplicationSupportsMultipleScenes'] or 'UISceneConfigurations' in manifest:
            raise RuntimeError('A SwiftUI app must let SwiftUI configure its own scenes.')
        if device and rid == 'visionossimulator-arm64':
            run('xcrun', 'simctl', 'install', device, bundle)
            try:
                # Test defaultSize on the initial presentation, before the system
                # has a previous window geometry to restore for this application.
                probe(device, identifier, folder, False, styled=True)
                probe(device, identifier, folder, True)
                probe(device, identifier, folder, False)
            finally:
                run('xcrun', 'simctl', 'uninstall', device, identifier)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', help='Booted Apple Vision Pro simulator UDID')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        check(Path(temp), args.device)
