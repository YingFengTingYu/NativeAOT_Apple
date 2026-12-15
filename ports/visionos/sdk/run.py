"""Install a published application and forward the simulator console to dotnet run."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys


def simulator(devices, requested):
    booted = {device['udid'].upper() for runtime, group in devices.items()
              if runtime.rsplit('.', 1)[-1].lower().startswith(('xros-', 'visionos-'))
              for device in group if device['state'] == 'Booted' and device.get('isAvailable', True)}
    if requested:
        if requested.upper() not in booted:
            sys.exit('VISION_SIM must name a booted visionOS simulator UDID.')
        return requested.upper()
    if len(booted) != 1:
        sys.exit('Boot one visionOS simulator or set VISION_SIM to its UDID. Use xcrun simctl list devices.')
    return booted.pop()


def launch(bundle, arguments):
    info = plistlib.loads((bundle / 'Info.plist').read_bytes())
    if info['CFBundleSupportedPlatforms'] != ['XRSimulator']:
        sys.exit('dotnet run supports only a visionOS simulator bundle.')
    devices = json.loads(subprocess.check_output(['xcrun', 'simctl', 'list', 'devices', 'available', '-j']))
    device = simulator(devices['devices'], os.environ.get('VISION_SIM'))
    identifier = info['CFBundleIdentifier']
    print(f'Launching {identifier} on {device}', flush=True)
    subprocess.run(['xcrun', 'simctl', 'install', device, bundle], check=True)
    os.execvp('xcrun', ['xcrun', 'simctl', 'launch', '--terminate-running-process', '--console',
                        device, identifier, *arguments])


if __name__ == '__main__':
    launch(Path(sys.argv[1]), sys.argv[2:])
