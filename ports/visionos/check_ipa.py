"""Verify the default iOS-style layout for both visionOS workload variants."""
import plistlib
import subprocess
from zipfile import ZipFile


def verify_default_package(app, rid, output):
    if rid == 'visionossimulator-arm64':
        if list(app.parent.glob('*.ipa')) or app.with_suffix('.app.dSYM').exists():
            raise ValueError('Simulator build produced a device package or debug archive')
        subprocess.run(['codesign', '--verify', '--strict', app], check=True)
        return

    ipa = output / (app.stem + '.ipa')
    dsym = app.with_suffix('.app.dSYM')
    if set(output.iterdir()) != {ipa, output / dsym.name}:
        raise ValueError(f'Expected only the device IPA and dSYM in {output}')
    binary = app / app.stem
    info = plistlib.loads((app / 'Info.plist').read_bytes())
    if (info['CFBundleSupportedPlatforms'] != ['XROS'] or info['CFBundleExecutable'] != binary.name
            or (app / 'embedded.mobileprovision').exists() or (app / '_CodeSignature').exists()):
        raise ValueError(f'Invalid unsigned application in {app}')
    commands = subprocess.check_output(['xcrun', 'otool', '-l', binary], text=True)
    if 'LC_CODE_SIGNATURE' in commands:
        raise ValueError(f'Unexpected signature on {binary}')

    def uuid(path):
        return subprocess.check_output(['xcrun', 'dwarfdump', '--uuid', path], text=True).split()[1]

    identifier = uuid(binary)
    if uuid(dsym) != identifier or uuid(output / dsym.name) != identifier:
        raise ValueError(f'Debug symbols do not match {binary}')
    prefix = f'Payload/{app.name}/'
    expected = {prefix + path.relative_to(app).as_posix(): path for path in app.rglob('*') if path.is_file()}
    symbols = f'Symbols/{identifier}.symbols'
    with ZipFile(ipa) as package:
        files = [item.filename for item in package.infolist() if not item.is_dir()]
        if sorted(files) != sorted([*expected, symbols]) or not package.read(symbols):
            raise ValueError(f'Incorrect payload or symbols in {ipa}')
        if not (package.getinfo(prefix + binary.name).external_attr >> 16) & 0o111:
            raise ValueError(f'Executable bit lost in {ipa}')
        for name, source in expected.items():
            if package.read(name) != source.read_bytes():
                raise ValueError(f'Changed file in IPA: {name}')
