"""Check actual C# calls, native inputs and linked symbols of each WindEngine Hello slice."""
from pathlib import Path
import re
import plistlib
import json
import sys
import zipfile
from check import PORT, run, check_package


def inventory(platform):
    sources = [p for p in platform.rglob('*.cs') if not {'obj','bin'}.intersection(p.parts)]
    text = '\n'.join(p.read_text() for p in sources)
    declarations = re.findall(r'\[DllImport\((?:"__Internal"|AudioToolbox)\)\]\s*(?:\w+\s+)+?(\w+)\s*\(', text)
    assert len(declarations) == text.count('[DllImport('), 'Review P/Invoke declarations'
    entries = set(declarations)
    assert not any(s.startswith(('WindLegacy', 'Legacy')) for s in entries)
    assert 'Class("UIDocumentPickerViewController") == 0' in text
    assert 'Responds(app, "registerUserNotificationSettings:")' in text
    assert 'WindLegacyHttp_' not in text and 'WindLegacy_' not in text
    aliases = dict(re.findall(r'using (\w+) = Legacy\.(\w+);', text))
    calls = {(aliases.get(cls,cls), method) for cls, method in re.findall(r'\b(\w+)\.(\w+)\(', text)}
    definitions = (PORT / 'Platform/Bindings.g.cs').read_text()
    methods = {(cls,method) for cls, body in re.findall(r'public static class (\w+)\s*{(.*?)}', definitions, re.S)
               for method in re.findall(r'public static \w+ (\w+)\(', body)}
    used = methods & calls
    for cls in ('AVSpeechSynthesizer','AVAudioSession','CMMotionManager','GCController','GLKView','NSURLSession',
                'NSUserDefaults','UIDocumentPickerViewController','UIApplication','UIAccessibilityElement','UITextView'):
        assert any(c == cls for c,_ in used), cls
    print(f'C# references {len(used)} of {len(methods)} projected methods and {len(entries)} distinct direct C imports')
    assert len(used) >= 272 and len(entries) == 31
    return entries


def verify(engine, package, project=None, rid='universal'):
    platform = engine / 'src/platforms/WindEngine.Platforms.iOS.Legacy'
    entries = inventory(platform)
    hello = project or engine / 'samples/Hello/platforms/Hello.iOS.Legacy'
    obj = hello / 'obj/Release/net11.0-ioslegacy' / ('ioslegacy-' + rid)
    inputs = (obj / 'legacy.inputs').read_text(encoding='utf-8-sig')
    native = [Path(name.split('|')[0]).name for name in re.findall('^Source=(.*)$', inputs, re.M)]
    assert sorted(native) == ['Blocks.m', 'Messaging.g.m', 'legacy_random.c'], native
    assert 'NativeAOT.iOSLegacy.dll' in inputs and 'WindEngine.Platforms.iOS.Legacy.dll' in inputs
    if project:
        assets = json.loads((project / 'obj/project.assets.json').read_text())
        lib, = [lib for name, lib in assets['libraries'].items() if name.startswith('WindEngine.Platforms.iOS.Legacy/')]
        assert lib['type'] == 'package'
        assert '/windengine.platforms.ios.legacy/' in inputs and '/native/legacy_random.c|' in inputs
        assert not any(file.endswith(('.m','.py')) for file in lib['files'])
    arches = ['arm', 'arm64'] if rid == 'universal' else [rid]
    linked = {}
    for arch in arches:
        binary = obj / 'ioslegacy' / arch / 'Hello.iOS.Legacy'
        linked['armv7' if arch == 'arm' else arch] = binary
        symbols = run('nm', '-m', binary)
        imports = set(re.findall(r'undefined\).*?external _(\w+) \(from ', symbols))
        assert not entries - imports, sorted(entries - imports)
        assert {'class_addMethod', 'objc_allocateClassPair', 'objc_msgSend', 'UIApplicationMain', 'SecTrustEvaluate'} <= imports
        assert ('objc_msgSend_stret' in imports) == (arch == 'arm')
        assert not re.search(r' _(WindLegacy\w*_|LegacyRunApplication|LegacyInstallWindow|LegacyScreenBounds)', symbols)
        assert 'OBJC_CLASS_$_UIDocumentPickerViewController' not in symbols
        for fn in ('LegacyPermissionBlock','LegacyObjectBlock','LegacyCompletionBlock','LegacyInvokeChallenge',
                   'ILegacy_CGRect_objc_msgSend','ILegacy_NSRange_objc_msgSend', 'ILegacy_CGPoint_objc_msgSend_IntPtr'):
            assert ' _' + fn + '\n' in symbols, fn
        # Hello does not call every platform service. Check the entire dispatch
        # ABI before dead stripping, including CMAcceleration used by Device.
        messaging = binary.parent / f'native{native.index("Messaging.g.m")}.o'
        expected = set(re.findall('EntryPoint="(ILegacy_\\w+)"', (PORT / 'Platform/Bindings.g.cs').read_text()))
        exports = set(re.findall(r' _(ILegacy_\w+)$', run('nm', '-g', messaging), re.M))
        assert expected == exports and len(expected) == 47, expected ^ exports
        libraries = run('xcrun', 'otool', '-L', binary)
        for lib in ('GLKit','GameController','CoreMotion','AVFoundation','Security','UIKit','AudioToolbox'):
            assert '/' + lib + '.framework/' in libraries, lib
        print(f'PASS {arch} · managed host, bgen dispatch, delegate registrar, blocks and C imports')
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
    check_package(package, list(linked), linked=linked)


if __name__ == '__main__':
    verify(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None,
           sys.argv[4] if len(sys.argv) > 4 else 'universal')
