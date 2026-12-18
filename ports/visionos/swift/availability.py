"""Check generated platform specializations against the deployment target."""
import re
import subprocess
from symbols import version


def guard_platform(target, module, source, emitter):
    # Some Apple overlays emit only an iOS version in the visionOS symbol graph.
    # Let swiftc resolve the concrete overload, constrained conformance and owner.
    # The final object build must succeed, even if diagnostic formats change.
    # Resolve overloads under their declared availability first. Otherwise
    # swiftc may select a deprecated fallback for the deployment target and
    # remove a newer overload before we can verify its SIL. Preserve line numbers.
    initial = emitter.swift.copy()
    for index, (_, _, declared) in emitter.wrappers.items():
        if declared:
            initial[index] = f'@available(visionOS {declared}, *) ' + initial[index]
    source.write_text('\n'.join(initial) + '\n')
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
    rejected = {}
    for diagnostic in check.stderr.splitlines():
        warning = re.search(r'Bindings\.swift:(\d+):\d+: warning: (.*?\bis deprecated\b.*)', diagnostic)
        if warning and int(warning[1]) in lines:
            _, entry, _ = emitter.wrappers[lines[int(warning[1])]]
            key = entry['module'], entry['id']
            if key in emitter.discovered:
                rejected[key] = 'compiler-deprecated', warning[2]
        # Swift's @_const arguments are absent from the public symbol graph.
        # Never replace a runtime parameter with an arbitrary literal.
        literal = re.search(r'Bindings\.swift:(\d+):\d+: error: (expect a compile-time constant literal)$', diagnostic)
        if literal and int(literal[1]) in lines:
            _, entry, _ = emitter.wrappers[lines[int(literal[1])]]
            key = entry['module'], entry['id']
            if key in emitter.discovered:
                rejected[key] = 'compile-time-literal-required', literal[2]
        match = re.search(r'Bindings\.swift:(\d+):\d+: (?:error|warning): .*?available in visionOS ([\d.]+) or newer', diagnostic)
        if not match:
            continue
        index = lines.get(int(match[1]))
        if index is None:
            raise ValueError('Availability diagnostic outside generated Swift wrapper: ' + diagnostic)
        required[index] = max(required.get(index, ()), version(match[2]))
    # Some extensions are deprecated only after overload resolution. Leave
    # the exact symbol pending, including both accessors of a property. The
    # existing baseline still rejects any previously published mapping loss.
    for index, (_, entry, _) in list(emitter.wrappers.items()):
        key = entry['module'], entry['id']
        if key not in rejected:
            continue
        emitter.swift[index] = ''
        for line in emitter.discovered[key]:
            emitter.managed[line] = ''
        entry.update(status=rejected[key][0], diagnostic=rejected[key][1])
        entry.pop('managed', None)
        entry.pop('imports', None)
        required.pop(index, None)
        del emitter.wrappers[index]
    # A synthesized Clang memberwise initializer can omit the platform
    # floor of the Swift overlay type. Do not expose its raw storage helper
    # before the peer that constructs the same value (e.g. ScaledPose3D).
    peers = {entry['name']: required[index] for index, (_, entry, _) in emitter.wrappers.items()
             if entry.get('spatialInit', {}).get('origin') == 'overlay' and index in required}
    for index, (_, entry, _) in emitter.wrappers.items():
        if entry.get('spatialInit', {}).get('origin') == 'storage' and entry['name'] in peers:
            required[index] = max(required.get(index, ()), peers[entry['name']])
    # The symbol report records when the full property becomes available.
    # Emit each accessor against its own floor, e.g. attachment gained a
    # setter after shipping as a read-only property.
    for index, minimum in required.items():
        _, entry, _ = emitter.wrappers[index]
        entry['requires'] = '.'.join(map(str, max(minimum, version(entry.get('requires', '0.0')))))
    guards = {}
    for index, (symbol, entry, _) in emitter.wrappers.items():
        if 'requires' not in entry:
            continue
        number = '.'.join(map(str, required[index])) if index in required else None
        if number != entry['requires']:
            link, = (link for link in entry['imports'].values() if link['method'] == symbol)
            link['requires'] = number
        if not number:
            continue
        emitter.swift[index] = '@available(visionOS ' + number + ', *)\n' + emitter.swift[index]
        guards[symbol] = 'global::VisionOS.Platform.Require(' + number.replace('.', ', ') + '); '
    source.write_text('\n'.join(emitter.swift) + '\n')
    return guards
