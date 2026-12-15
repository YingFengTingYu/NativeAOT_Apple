"""One source for .NET, deployment and SDK versions across all build stages."""
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BIN = HERE / 'runtime' if (HERE / 'runtime').is_dir() else ROOT / 'artifacts/bin/apple'
VERSIONS = {node.tag: node.text for node in
            ET.parse(HERE / 'Versions.props').find("PropertyGroup[@Label='Versions']")}
VERSION = VERSIONS['AppleRuntimeVersion']
FRAMEWORK = 'net' + '.'.join(VERSION.split('.')[:2])
MINIMUM = VERSIONS['VisionOSMinimumVersion']
TARGETS = {
    'visionos-arm64': ('xros', 'arm64-apple-xros' + MINIMUM),
    'visionossimulator-arm64': ('xrsimulator', 'arm64-apple-xros' + MINIMUM + '-simulator'),
}


def sdk_version(name):
    return subprocess.check_output(['xcrun', '--sdk', name, '--show-sdk-version'], text=True).strip()


def require_dotnet():
    sdk = subprocess.check_output(['dotnet', '--version'], text=True).strip()
    if not sdk.startswith(FRAMEWORK[3:] + '.'):
        raise SystemExit(f'{FRAMEWORK} requires a matching .NET SDK, found {sdk}.')
    return sdk


def toolchain(rid):
    sdk = TARGETS[rid][0]
    # NuGet-only revisions do not affect the compiler, CoreLib or native libraries.
    inputs = {key: value for key, value in VERSIONS.items() if key != 'VisionOSPackRevision'}
    return {'versions': inputs, 'rid': rid, 'dotnet': require_dotnet(), 'sdk': sdk_version(sdk),
            'sdkBuild': subprocess.check_output(['xcrun', '--sdk', sdk, '--show-sdk-build-version'], text=True).strip()}


def up_to_date(rid):
    stamp = BIN / rid / 'toolchain.json'
    return stamp.is_file() and json.loads(stamp.read_text()) == toolchain(rid)
