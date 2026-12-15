"""Check generated platform specializations against the deployment target."""
import re
import subprocess
from symbols import version


def guard_platform(target, module, source, emitter):
    # Some Apple overlays emit only an iOS version in the visionOS symbol graph.
    # Let swiftc resolve the concrete overload, constrained conformance and owner.
    # The final object build must succeed, even if diagnostic formats change.
    check = subprocess.run(['xcrun', 'swiftc', '-module-name', module, *target.flags,
                            '-typecheck', '-parse-as-library', '-diagnostic-style', 'llvm',
                            '-no-color-diagnostics', source], stderr=subprocess.PIPE, text=True)
    lines = {}
    position = 1
    for index, chunk in enumerate(emitter.swift):
        end = position + chunk.count('\n') + 1
        if index in emitter.wrappers:
            lines.update(dict.fromkeys(range(position, end), index))
        position = end
    required = {}
    for index, (_, entry, declared) in emitter.wrappers.items():
        if declared:
            required[index] = version(declared)
    for diagnostic in check.stderr.splitlines():
        match = re.search(r'Bindings\.swift:(\d+):\d+: (?:error|warning): .*?available in visionOS ([\d.]+) or newer', diagnostic)
        if not match:
            continue
        index = lines.get(int(match[1]))
        if index is None:
            raise ValueError('Availability diagnostic outside generated Swift wrapper: ' + diagnostic)
        required[index] = max(required.get(index, ()), version(match[2]))
    guards = {}
    for index, minimum in required.items():
        symbol, entry, _ = emitter.wrappers[index]
        number = '.'.join(map(str, minimum))
        emitter.swift[index] = '@available(visionOS ' + number + ', *)\n' + emitter.swift[index]
        guards[symbol] = 'global::VisionOS.Platform.Require(' + ', '.join(map(str, minimum)) + '); '
        entry['requires'] = '.'.join(map(str, max(minimum, version(entry.get('requires', '0.0')))))
    source.write_text('\n'.join(emitter.swift) + '\n')
    return guards
