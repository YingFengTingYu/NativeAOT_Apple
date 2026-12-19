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


def write_ipa(bundle, archive):
    # Only the bundle belongs in Payload. Its parent also holds linker inputs.
    with ZipFile(archive, 'w', compression=ZIP_DEFLATED) as package:
        for path in sorted(bundle.rglob('*')):
            package.write(path, Path('Payload') / path.relative_to(bundle.parent))


def publish(options):
    assembly = Path(options['Assembly']).resolve(strict=True)
    name = assembly.stem
    rid = options['Rid']
    device = rid == 'visionos-arm64'
    if not up_to_date(rid):
        sys.exit('Xcode or .NET SDK changed. Rebuild the visionOS workload.')
    identity, profile, entitlements = (options[key] for key in ('Identity', 'Profile', 'Entitlements'))
    signing = options['Sign'].lower()
    if signing == 'false':
        identity = profile = entitlements = ''
    if device and signing == 'true' and not identity:
        sys.exit('EnableCodeSigning=true requires CodesignKey for a device publish.')
    if (identity not in ('', '-') or profile or entitlements) and not (device and identity not in ('', '-') and profile and entitlements):
        sys.exit('Provisioned device signing requires CodesignKey, CodesignProvision and CodesignEntitlements.')
    info = metadata(options, name, device)
    output = Path(options['PublishDir']).resolve()
    output.mkdir(parents=True, exist_ok=True)
    destination = output / (name + '.app')
    ipa = Path(options['Ipa']) if options['Ipa'] else None
    if ipa and (not device or ipa.suffix.lower() != '.ipa' or ipa.resolve().is_relative_to(destination)):
        sys.exit('IpaPackagePath must point to a device .ipa file outside the application bundle.')
    with ExitStack() as staging:
        folder = staging.enter_context(tempfile.TemporaryDirectory(dir=output))
        temp = Path(folder)
        bundle = temp / destination.name
        bundle.mkdir()
        (bundle / 'Info.plist').write_bytes(plistlib.dumps(info))
        sources = [*sorted((TOOLS / 'native').glob('*.m')), *options['Source']]
        build(assembly, rid, temp / name, sources, options['Framework'],
              [*options['Library'], TOOLS / 'runtime' / rid / 'libSwiftBindings.a'],
              options['PInvoke'], minimum=options['Minimum'], exports=options['ExportAssembly'])
        shutil.move(temp / name, bundle / name)
        shutil.copytree(TOOLS / 'notices', bundle / 'licenses/dotnet')
        resources(options, bundle)
        if identity:
            sign_bundle(bundle, identity, profile, entitlements)
        elif ipa or signing == 'false':
            # The arm64 linker can add an ad hoc signature even without codesign.
            run('codesign', '--remove-signature', bundle / name)
        if ipa:
            ipa.parent.mkdir(parents=True, exist_ok=True)
            package = Path(staging.enter_context(tempfile.TemporaryDirectory(dir=ipa.parent))) / ipa.name
            write_ipa(bundle, package)
        if not identity and signing != 'false':
            # Preserve the standalone .app's local signature without including it
            # in the IPA intended for external signing.
            sign_bundle(bundle, '-')
        old = temp / 'previous'
        if destination.exists():
            destination.rename(old)
        try:
            bundle.rename(destination)
            if ipa:
                package.replace(ipa)
        except OSError:
            if destination.exists():
                destination.rename(bundle)
            if old.exists():
                old.rename(destination)
            raise
    print(f'visionOS {rid} -> {destination}')
    if ipa:
        status = 'signed' if profile else ('ad hoc' if identity else 'unsigned')
        print(f'visionOS IPA ({status}) -> {ipa}')
        if not profile:
            print('Device installation requires a matching provisioning profile and signing identity.')


if __name__ == '__main__':
    publish(inputs(Path(sys.argv[1])))
