#!/usr/bin/env python3
"""Link both visionOS targets and optionally run the simulator executable."""
import argparse
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'ports/apple'))
from config import BIN, FRAMEWORK, VERSION
from publish import build, run

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--device', help='Booted Apple Vision Pro simulator UDID')
options = parser.parse_args()
run('dotnet', 'build', root / 'ports/visionos/Smoke', '-c', 'Release', cwd=root)
for target in ['visionos-arm64', 'visionossimulator-arm64']:
    binary = BIN / target / 'Smoke'
    build(BIN / 'Release' / FRAMEWORK / 'Smoke.dll', target, binary, [], [], [], [])
    run('codesign', '--force', '--sign', '-', binary)

if options.device:
    output = subprocess.check_output(['xcrun', 'simctl', 'spawn', options.device, binary], stderr=subprocess.STDOUT, text=True, timeout=60)
    print(output)
    if f'.NET {VERSION} visionOS ' not in output or 'NativeAOT visionOS PASS zh-CN' not in output:
        sys.exit('Smoke test did not finish.')
