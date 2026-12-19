"""Check WindEngine's actual iOS Legacy P/Invoke inventory against both device builds of Hello."""
from pathlib import Path
import re
import plistlib
import json
import sys
import zipfile
from check import run, check_package


def verify(engine, package, project=None, rid='universal'):
    platform = engine / 'src/platforms/WindEngine.Platforms.iOS.Legacy'
    entries = {}
    for source in platform.rglob('*.cs'):
        if 'obj' in source.parts or 'bin' in source.parts:
            continue
        text = source.read_text()
        declarations = re.findall(r'\[DllImport\(([^)]*)\)\]\s*(?:\w+\s+)+?(\w+)\s*\(', text)
        assert len(declarations) == text.count('[DllImport('), source
        for options, method in declarations:
            override = re.search(r'EntryPoint\s*=\s*"([^"]+)"', options)
            entries[override[1] if override else method] = options.split(',')[0]
    assert set(entries.values()) == {'"__Internal"', 'AudioToolbox'}
    assert len(entries) == 64, 'Review new WindEngine bindings before updating the baseline'
    internal = {entry for entry, module in entries.items() if module == '"__Internal"'}
    hello = project or engine / 'samples/Hello/platforms/Hello.iOS.Legacy'
    obj = hello / 'obj/Release/net11.0-ioslegacy' / ('ioslegacy-' + rid)
    if project:
        assets = json.loads((project / 'obj/project.assets.json').read_text())
        platform, = [lib for name, lib in assets['libraries'].items() if name.startswith('WindEngine.Platforms.iOS.Legacy/')]
        assert platform['type'] == 'package'
        inputs = (obj / 'legacy.inputs').read_text()
        assert '/windengine.platforms.ios.legacy/' in inputs and '/native/legacy_host.m|false' in inputs
    arches = ['arm', 'arm64'] if rid == 'universal' else [rid]
    for arch in arches:
        path = obj / 'ioslegacy' / arch
        objects = list(path.glob('native*.o'))
        assert len(objects) == 9
        host_calls = run('nm', '-u', path / 'native0.o').splitlines()
        for fn in ['_LegacyInstallWindow', '_LegacyScreenBounds', '_LegacyRunApplication']:
            assert fn in host_calls, fn
        exports = set(re.findall(r' [Tt] _(\w+)$', run('nm', '-g', *objects), re.M))
        assert not internal - exports, sorted(internal - exports)
        # The native linker may dead-strip unused engine methods. Verify framework
        # calls against the linked binary and all bridge exports before stripping.
        imports = run('nm', '-m', path / 'Hello.iOS.Legacy')
        audio = set(re.findall(r'undefined\).*?external _(\w+) \(from AudioToolbox\)', imports))
        assert not set(entries) - internal - audio, sorted(set(entries) - internal - audio)
        for name in ('UIDocumentPickerViewController', 'UIUserNotificationSettings'):
            assert 'weak external _OBJC_CLASS_$_' + name in imports, name
        print(f'PASS {arch} · {len(internal)} bridge exports and {len(entries)-len(internal)} AudioToolbox imports')
    with zipfile.ZipFile(package) as archive:
        prefix = 'Payload/Hello.iOS.Legacy.app/'
        info = plistlib.loads(archive.read(prefix + 'Info.plist'))
        assert 'app_icon_76' in info['CFBundleIcons~ipad']['CFBundlePrimaryIcon']['CFBundleIconFiles']
        assert len([s for s in archive.namelist() if s.startswith(prefix + 'app_icon_') and s.endswith('.png')]) == 9
        assert len([s for s in archive.namelist() if s.endswith('.bundle')]) >= 2
        if project:
            assert info['CFBundleIdentifier'] == 'org.windengine.hello.legacy.ioslegacy-' + rid
        for name in ['wind-assets/engine.catalog', 'wind-https-trust/isrg-root-x1.cer',
                     'wind-https-trust/certum-trusted-network-ca.cer']:
            assert archive.getinfo('Payload/Hello.iOS.Legacy.app/' + name).file_size
    check_package(package, ['armv7' if a == 'arm' else a for a in arches])


if __name__ == '__main__':
    verify(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None,
           sys.argv[4] if len(sys.argv) > 4 else 'universal')
