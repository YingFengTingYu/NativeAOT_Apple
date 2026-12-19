#!/usr/bin/env python3
"""Link upstream Swift ABI fixtures as static libraries in a plain visionOS application."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'apple'))
from config import ROOT, TARGETS
from publish import run, verify


def check(folder, device):
    project = folder / 'Swift interop'
    project.mkdir()
    for name in ['Program.cs', 'SwiftInterop.csproj']:
        shutil.copy2(HERE.parent / 'SwiftInterop' / name, project)
    for rid, (sdk, target) in TARGETS.items():
        dest = project / rid
        dest.mkdir()
        sysroot = subprocess.check_output(['xcrun', '--sdk', sdk, '--show-sdk-path'], text=True).strip()
        for module in ['SwiftSelfContext', 'SwiftIndirectResult', 'SwiftErrorHandling']:
            source = ROOT / 'src/tests/Interop/Swift' / module / (module + '.swift')
            run('xcrun', 'swiftc', '-module-name', module, '-target', target, '-sdk', sysroot,
                '-parse-as-library', '-enable-library-evolution', '-O', '-emit-object', source,
                '-o', dest / (module + '.o'))
        run('xcrun', 'libtool', '-static', '-o', dest / 'libProbes.a', *sorted(dest.glob('*.o')))
        output = folder / rid
        # A build server owned by another temporary CLI session may exit
        # while this probe is publishing. Keep test processes independent.
        run('dotnet', 'build', project, '--disable-build-servers', '-c', 'Release', '-r', rid, '-p:CodesignKey=-', '-o', output, cwd=folder)
        bundle = output / 'SwiftInterop.app'
        binary = bundle / 'SwiftInterop'
        verify(binary, rid.split('-')[0])
        run('codesign', '--verify', '--strict', bundle)
        if device and rid == 'visionossimulator-arm64':
            result = subprocess.check_output(['xcrun', 'simctl', 'spawn', device, binary],
                                             stderr=subprocess.STDOUT, timeout=60, text=True)
            print(result)
            if 'Swift ABI PASS' not in result:
                raise RuntimeError('Swift fixture failed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--device', help='Booted Apple Vision Pro simulator UDID')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        check(Path(temp), args.device)
