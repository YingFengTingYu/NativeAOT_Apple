"""Exercise a SwiftUI application lifecycle and an actual RealityView in Simulator."""
import argparse
import plistlib
from pathlib import Path
import shutil
import sys
import tempfile
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'apple'))
from config import MINIMUM, TARGETS
from bundle import metadata
from publish import run, verify

sys.path.insert(1, str(HERE.parent))
from simulator_console import run_console


def probe(device, identifier, folder, mode):
    options = ['--' + mode] if mode else []
    if mode in ('layer', 'layer-value', 'compositor', 'compositor-value'):
        markers = ['SwiftUI compositor GPU completion PASS',
                   f'SwiftUI layer running and invalidation PASS compositor={mode.startswith("compositor")} value={mode.endswith("-value")}']
    elif mode in ('values', 'defaults', 'body'):
        markers = ['SwiftUI scene constructors and release PASS', 'SwiftUI scene value mutation PASS', f'SwiftUI immersive value PASS defaults={mode == "defaults"}']
        markers.extend(['SwiftUI scene equality ordering and hashing PASS', 'SwiftUI tracking environment PASS'])
        if mode == 'body':
            markers.extend(['SwiftUI scene and app body ownership PASS', 'SwiftUI relative window placement PASS'])
        if mode != 'defaults':
            markers.append('SwiftUI open and dismiss value routes PASS')
    elif mode in ('centimeters', 'meters'):
        markers = [f'SwiftUI {mode} geometry PASS']
    elif mode in ('activity', 'activity-element'):
        markers = ['SwiftUI continue activity PASS',
                   'SwiftUI activity ' + ('active' if mode == 'activity' else 'element') + ' PASS']
    elif mode == 'volume':
        markers = ['SwiftUI volume geometry PASS', 'SwiftUI volume viewpoint mounting and values PASS']
    elif mode == 'window-only':
        markers = ['SwiftUI environment PASS', 'SwiftUI scene Active', 'SwiftUI cross-module hosting PASS', 'SwiftUI window PASS',
                   'SwiftUI captured view environment PASS', 'SwiftUI view environment writeback PASS', 'SwiftUI closed size ranges PASS', 'SwiftUI managed refresh PASS', 'SwiftUI refresh returned PASS',
                   'SwiftUI scroll geometry PASS', 'SwiftUI scroll phases and context release PASS']
    else:
        markers = ['SwiftUI environment PASS', 'SwiftUI scene Active', 'SwiftUI space Opened',
                   'RealityView content PASS', 'RealityKit scene Metal queue', 'RealityKit casts PASS', 'RealityView update PASS',
                   'SwiftUI immersion PASS']
        if mode == 'styled':
            markers.extend(['SwiftUI injected scene objects PASS', 'SwiftUI captured scene environment PASS', 'SwiftUI scene environment writeback PASS', 'SwiftUI scene change pair PASS', 'SwiftUI scene change action PASS',
                            'SwiftUI selected style PASS', 'SwiftUI scene window size PASS'])
    run_console(device, identifier, folder / 'scene.log', markers, options=['--check', *options],
                timeout=50, errors=('Exception', 'SwiftUI space Error'))
    if mode == 'window-only':
        log = (folder / 'scene.log').read_text(errors='replace')
        if log.index('SwiftUI managed refresh PASS') > log.index('SwiftUI refresh returned PASS'):
            raise RuntimeError('SwiftUI returned before the managed refresh finished')


def check_metadata(folder):
    options = dict(Manifest='', Id='', Title='', Version='', Build='', Minimum=MINIMUM, AppHost='SwiftUI')
    key = 'UIApplicationPreferredDefaultSceneSessionRole'
    manifest = folder / 'Window.plist'
    contents = {key: 'UIWindowSceneSessionRoleApplication', 'UIApplicationSupportsMultipleScenes': True}
    manifest.write_bytes(plistlib.dumps({'UIApplicationSceneManifest': contents}))
    for role in ('', 'Window'):
        options.update(DefaultSceneRole=role, Manifest=str(manifest))
        if metadata(options, 'Window', False)['UIApplicationSceneManifest'] != contents:
            raise ValueError('Explicit scene manifest not preserved')
    for role, host, reason in (('Volumetric', 'SwiftUI', 'conflicts'),
                               ('WrongRole', 'SwiftUI', 'Window or Volumetric'),
                               ('Volumetric', 'UIKit', 'requires VisionOSAppHost')):
        try:
            metadata(dict(options, DefaultSceneRole=role, AppHost=host), 'Window', False)
        except ValueError as error:
            if reason not in str(error):
                raise
        else:
            raise ValueError('Unsupported or conflicting role accepted')
    print('SwiftUI scene role validation PASS')


def check(folder, device):
    check_metadata(folder)
    source = folder / 'SwiftScenes'
    shutil.copytree(HERE.parent / 'SwiftScenes', source, ignore=shutil.ignore_patterns('bin', 'obj'))
    shutil.copy2(source / 'Checks.cs.in', source / 'Program.cs')
    (source / 'Info.plist').write_bytes(plistlib.dumps({'NSUserActivityTypes': ['org.nativeaot.activity.read']}))
    for name in ('SceneValues', 'LayerScenes'):
        shutil.copy2(source / (name + '.cs.in'), source / (name + '.cs'))
    with (source / 'Scenes.swift').open('a') as swift:
        swift.write((source / 'WindowMetrics.swift.in').read_text())
    # A volume and an ordinary window require distinct preferred launch roles.
    for volume in (True, False):
        identifier = 'org.nativeaot.scenes.' + uuid.uuid4().hex
        role = ['-p:VisionOSDefaultSceneRole=Volumetric'] if volume else []
        for rid in TARGETS:
            output = folder / ('volume' if volume else 'window') / rid
            run('dotnet', 'build', source, '-c', 'Release', '-r', rid, '-p:CodesignKey=-', '-o', output,
                '-p:ApplicationId=' + identifier, *role, cwd=folder)
            bundle = output / 'SwiftScenes.app'
            verify(bundle / 'SwiftScenes', rid.split('-')[0])
            run('codesign', '--verify', '--strict', bundle)
            manifest = plistlib.loads((bundle / 'Info.plist').read_bytes())['UIApplicationSceneManifest']
            if not manifest['UIApplicationSupportsMultipleScenes'] or 'UISceneConfigurations' in manifest:
                raise RuntimeError('A SwiftUI app must let SwiftUI configure its own scenes.')
            expected = 'UIWindowSceneSessionRoleVolumetricApplication' if volume else None
            if manifest.get('UIApplicationPreferredDefaultSceneSessionRole') != expected:
                raise RuntimeError('Incorrect default SwiftUI scene role')
            print(f'{rid} SwiftUI {expected or "default"} role PASS')
            if device and rid == 'visionossimulator-arm64':
                run('xcrun', 'simctl', 'install', device, bundle)
                try:
                    # Check defaultSize before the system has window geometry to restore.
                    for mode in (['volume'] if volume else ['styled', 'window-only', '']):
                        probe(device, identifier, folder, mode)
                finally:
                    run('xcrun', 'simctl', 'uninstall', device, identifier)
                # A newly installed app has no retained window restoration
                # sessions whose identities are incompatible with the next scene graph.
                fresh = ('centimeters', 'meters') if volume else (
                    'activity', 'activity-element', 'values', 'defaults', 'body', 'layer', 'layer-value', 'compositor', 'compositor-value')
                for mode in fresh:
                    run('xcrun', 'simctl', 'install', device, bundle)
                    try:
                        probe(device, identifier, folder, mode)
                    finally:
                        run('xcrun', 'simctl', 'uninstall', device, identifier)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', help='Booted Apple Vision Pro simulator UDID')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        check(Path(temp), args.device)
