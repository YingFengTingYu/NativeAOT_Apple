"""Build per-RID static libraries with one common managed API for the platform DLL."""
import json
from pathlib import Path

from generate import generate
from symbols import Target, TARGETS, MINIMUM
from config import ROOT

HERE = Path(__file__).resolve().parent
BRIDGE = 'VisionOSPlatformBridge'
OUTPUT = ROOT / 'artifacts/obj/apple/visionos-swift'


def build():
    frameworks = json.loads((HERE / 'platform.json').read_text())
    managed = None
    for rid in TARGETS:
        output = OUTPUT / rid
        generate(Target(rid, MINIMUM), output, None, [], frameworks, BRIDGE)
        source = (output / 'SwiftBindings.g.cs').read_bytes()
        if managed is not None and source != managed:
            raise ValueError('Swift imports differ between device and simulator. Compare the generated files in ' + str(OUTPUT))
        managed = source
    (OUTPUT / 'SwiftBindings.g.cs').write_bytes(managed)


if __name__ == '__main__':
    build()
