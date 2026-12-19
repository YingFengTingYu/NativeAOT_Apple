"""Check default publish outputs for both visionOS workload variants."""
from pathlib import Path
import plistlib
import subprocess
import tempfile
from zipfile import ZipFile


def verify_default_package(app, rid):
    if rid == 'visionossimulator-arm64':
        if list(app.parent.glob('*.ipa')):
            raise ValueError('Simulator publish produced an IPA')
        return

    ipa = app.with_suffix('.ipa')
    prefix = f'Payload/{app.name}/'
    expected = {prefix + path.relative_to(app).as_posix(): path for path in app.rglob('*')
                if path.is_file() and '_CodeSignature' not in path.parts}
    with ZipFile(ipa) as package:
        files = [item.filename for item in package.infolist() if not item.is_dir()]
        if sorted(files) != sorted(expected) or prefix + 'embedded.mobileprovision' in files:
            raise ValueError(f'Incorrect Payload or unexpected signing material in {ipa}')
        for name, source in expected.items():
            if source != app / app.stem and package.read(name) != source.read_bytes():
                raise ValueError(f'Changed resource in IPA: {name}')

    with tempfile.TemporaryDirectory() as work:
        subprocess.run(['ditto', '-x', '-k', ipa, work], check=True)
        payload = Path(work) / 'Payload' / app.name
        info = plistlib.loads((payload / 'Info.plist').read_bytes())
        binary = payload / app.stem
        if (info['CFBundleSupportedPlatforms'] != ['XROS'] or info['CFBundleExecutable'] != binary.name
                or not binary.stat().st_mode & 0o111 or (payload / '_CodeSignature').exists()):
            raise ValueError(f'Invalid unsigned device application in {ipa}')
        platform = subprocess.check_output(['xcrun', 'vtool', '-show-build', binary], text=True)
        commands = subprocess.check_output(['xcrun', 'otool', '-l', binary], text=True)
        if 'platform VISIONOS\n' not in platform or 'LC_CODE_SIGNATURE' in commands:
            raise ValueError(f'Expected an unsigned visionOS device executable in {ipa}')
