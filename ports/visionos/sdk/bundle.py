"""Stage a visionOS application bundle and, for device publishes, its IPA."""
from contextlib import ExitStack
from pathlib import Path
import plistlib
import re
import shutil
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from config import up_to_date
from publish import build, run

TOOLS = Path(__file__).resolve().parent


def inputs(path):
    options = {}
    lists = {key: [] for key in ('Resource', 'Source', 'Framework', 'Library', 'PInvoke', 'ExportAssembly')}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        key, value = line.split('=', 1)
        if key in lists:
            lists[key].append(value)
        elif key in options:
            raise ValueError(f'Duplicate option {key}')
        else:
            options[key] = value
    return {**options, **lists}


def metadata(options, name, device):
    info = plistlib.loads(Path(options['Manifest']).read_bytes()) if options['Manifest'] else {}
    default_id = 'local.visionos.' + re.sub('[^A-Za-z0-9-]', '-', name)
    identifier = options['Id'] or info.get('CFBundleIdentifier') or default_id
    if not re.fullmatch(r'[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+', identifier):
        raise ValueError('Invalid ApplicationId')
    info.update({
        'CFBundleExecutable': name,
        'CFBundleIdentifier': identifier,
        'CFBundleDisplayName': options['Title'] or info.get('CFBundleDisplayName') or name,
        'CFBundleName': info.get('CFBundleName') or name,
        'CFBundlePackageType': 'APPL',
        'CFBundleInfoDictionaryVersion': '6.0',
        'CFBundleShortVersionString': options['Version'] or info.get('CFBundleShortVersionString') or '1.0',
        'CFBundleVersion': options['Build'] or info.get('CFBundleVersion') or '1',
        'CFBundleSupportedPlatforms': ['XROS' if device else 'XRSimulator'],
        'MinimumOSVersion': options['Minimum'],
        'UIDeviceFamily': [7],
    })
    role = options.get('DefaultSceneRole')
    if options.get('AppHost') == 'SwiftUI':
        scenes = info.setdefault('UIApplicationSceneManifest', {'UIApplicationSupportsMultipleScenes': True})
        if role:
            roles = {'Window': 'UIWindowSceneSessionRoleApplication',
                     'Volumetric': 'UIWindowSceneSessionRoleVolumetricApplication'}
            if role not in roles:
                raise ValueError('VisionOSDefaultSceneRole must be Window or Volumetric.')
            key = 'UIApplicationPreferredDefaultSceneSessionRole'
            if scenes.setdefault(key, roles[role]) != roles[role]:
                raise ValueError('VisionOSDefaultSceneRole conflicts with the preferred role in Info.plist.')
        return info
    if role:
        raise ValueError('VisionOSDefaultSceneRole requires VisionOSAppHost=SwiftUI.')
    if options.get('AppHost', 'UIKit') != 'UIKit':
        raise ValueError('VisionOSAppHost must be UIKit or SwiftUI.')
    info.setdefault('UIApplicationSceneManifest', {
        'UIApplicationSupportsMultipleScenes': False,
        'UISceneConfigurations': {'UIWindowSceneSessionRoleApplication': [
            {'UISceneConfigurationName': name, 'UISceneDelegateClassName': options['Delegate']}
        ]},
    })
    return info


def resources(options, bundle):
    # The SDK can return the same input through Content and None.
    copied = set()
    for item in options['Resource']:
        source, target, identity = item.split('|', 2)
        relative = Path((target or identity).replace('\\', '/'))
        if not target and relative.is_absolute():
            relative = Path(Path(source).name)
        if not relative.parts or relative.is_absolute() or '..' in relative.parts:
            raise ValueError(f'Invalid resource destination {relative}. Set LogicalName for external files.')
        pair = Path(source).resolve(), relative
        if pair in copied:
            continue
        copied.add(pair)
        dest = bundle / relative
        if dest.exists() or relative.parts[0].lower() in ('_codesignature', 'embedded.mobileprovision'):
            raise ValueError(f'Conflicting resource {relative}')
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)


def sign_bundle(bundle, identity, profile='', entitlements=''):
    sign = ['codesign', '--force', '--sign', identity]
    if profile:
        shutil.copyfile(profile, bundle / 'embedded.mobileprovision')
        sign += ['--entitlements', entitlements]
    run(*sign, bundle)
    run('codesign', '--verify', '--strict', bundle)


def write_ipa(bundle, archive, dsym):
    # Build the same symbol package as the iOS SDK. Raw dSYMs stay outside the IPA.
    symbols = archive.parent / 'Symbols'
    if dsym:
        symbols.mkdir()
        for binary in (dsym / 'Contents/Resources/DWARF').iterdir():
            run('xcrun', 'symbols', '-noTextInSOD', '-noDaemon', '-arch', 'all',
                '-symbolsPackageDir', symbols, binary)
    with ZipFile(archive, 'w', compression=ZIP_DEFLATED) as package:
        package.writestr('Payload/', b'')
        for path in [bundle, *sorted(bundle.rglob('*'))]:
            package.write(path, Path('Payload') / path.relative_to(bundle.parent))
        if dsym:
            for path in [symbols, *sorted(symbols.iterdir())]:
                package.write(path, path.relative_to(archive.parent))


def commit_outputs(outputs):
    # Each item is staged on its destination filesystem. Restore earlier outputs
    # if a later move fails, including when the IPA has a custom destination.
    with ExitStack() as rollback:
        for staged, dest in outputs:
            if dest.exists():
                old = staged.with_name(staged.name + '.previous')
                dest.rename(old)
                rollback.callback(old.rename, dest)
            staged.rename(dest)
            rollback.callback(dest.rename, staged)
        rollback.pop_all()


def publish(options):
    assembly = Path(options['Assembly']).resolve(strict=True)
    name = assembly.stem
    rid = options['Rid']
    device = rid == 'visionos-arm64'
    if not up_to_date(rid):
        sys.exit('Xcode or .NET SDK changed. Rebuild the visionOS workload.')
    identity, profile, entitlements = (options[key] for key in ('Identity', 'Profile', 'Entitlements'))
    sign = options['Sign'].lower() != 'false'
    if not sign:
        identity = profile = entitlements = ''
    elif not device and not identity:
        identity = '-'
    if sign and (identity != '-' or profile or entitlements):
        if not (device and identity and identity != '-' and profile and entitlements):
            sys.exit('Provisioned device signing requires CodesignKey, CodesignProvision and CodesignEntitlements.')
    info = metadata(options, name, device)
    destination = Path(options['Bundle']).absolute()
    if destination.suffix.lower() != '.app':
        sys.exit('AppBundleDir must point to an .app directory.')
    ipa = Path(options['Ipa']).absolute() if options['Ipa'] else None
    dsym = None if options['NoDSymUtil'].lower() == 'true' else destination.with_suffix('.app.dSYM')
    if ipa and (not device or ipa.suffix.lower() != '.ipa' or ipa.is_dir() or
                ipa.resolve().is_relative_to(destination.resolve())):
        sys.exit('IpaPackagePath must point to a device .ipa file outside the application bundle.')
    with ExitStack() as staging:
        def stage(parent):
            parent.mkdir(parents=True, exist_ok=True)
            return Path(staging.enter_context(tempfile.TemporaryDirectory(dir=parent)))

        temp = stage(destination.parent)
        bundle = temp / destination.name
        debug = temp / dsym.name if dsym else None
        bundle.mkdir()
        (bundle / 'Info.plist').write_bytes(plistlib.dumps(info))
        sources = [*sorted((TOOLS / 'native').glob('*.m')), *options['Source']]
        build(assembly, rid, temp / name, sources, options['Framework'],
              [*options['Library'], TOOLS / 'runtime' / rid / 'libSwiftBindings.a'],
              options['PInvoke'], minimum=options['Minimum'], exports=options['ExportAssembly'], dsym=debug)
        shutil.move(temp / name, bundle / name)
        shutil.copytree(TOOLS / 'notices', bundle / 'licenses/dotnet')
        resources(options, bundle)
        if sign:
            sign_bundle(bundle, identity, profile, entitlements)
        else:
            # The arm64 linker can add an ad hoc signature even without codesign.
            run('codesign', '--remove-signature', bundle / name)
        outputs = [(bundle, destination)]
        if dsym:
            outputs.append((debug, dsym))
            if options['SymbolDir']:
                published = Path(options['SymbolDir']).resolve() / dsym.name
                if published != dsym.resolve():
                    copy = stage(published.parent) / dsym.name
                    shutil.copytree(debug, copy)
                    outputs.append((copy, published))
        if ipa:
            package = stage(ipa.parent) / ipa.name
            write_ipa(bundle, package, debug if options['IpaIncludeSymbols'].lower() == 'true' else None)
            outputs.append((package, ipa))
        commit_outputs(outputs)
    print(f'visionOS {rid} -> {destination}')
    if ipa:
        status = 'signed' if profile else ('ad hoc' if identity else 'unsigned')
        print(f'visionOS IPA ({status}) -> {ipa}')
        if not profile:
            print('Device installation requires a matching provisioning profile and signing identity.')


if __name__ == '__main__':
    publish(inputs(Path(sys.argv[1])))
