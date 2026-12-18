"""Bind only verified device SDK declarations and reject simulator calls."""
from symbols import Target, TARGETS


def select(target, spec, rows, common):
    wanted = set(spec['deviceOnlyTypes'])
    def selected(records):
        return [r for r in records if r['path'][0] in wanted and r['status'] in ('available', 'introduced-later')]

    current = selected(rows)
    if target.sdk != 'xros':
        if current:
            raise ValueError('Review new simulator support for ' + str(wanted))
        rid, = [rid for rid, (sdk, _) in TARGETS.items() if sdk == 'xros']
        peer = Target(rid, target.minimum)
        if peer.sdk_version != target.sdk_version:
            raise ValueError('Different device and simulator SDK versions')
        current = selected(peer.inspect(spec['module']))
        for module in spec.get('index', []):
            current.extend(selected(peer.inspect(module, extensions=True)))
        rows = rows + current
    if {r['path'][0] for r in current} != wanted or any(r['id'] in common for r in current):
        raise ValueError('Expected device-only SDK declarations for ' + str(wanted))
    return rows, common.union(r['id'] for r in current)


def baseline():
    import json
    from pathlib import Path
    return json.loads(Path(__file__).with_name('physical.json').read_text())


def require_surface(current, device):
    common = dict(current)
    for key, expected in baseline().items():
        if device and common.pop(key, None) != expected:
            raise ValueError('Missing or renamed physical API: ' + key)
        if not device and key in common:
            raise ValueError('Physical API counted for simulator: ' + key)
    return common


def guard(emitter, target, spec):
    # Static P/Invokes in the shared assembly must resolve on both targets.
    # On the simulator the public methods throw before invoking native code.
    # Keep only a defensive rejection path for each native linkage symbol,
    # never a simulated result, and exclude these from the binding inventory.
    signature_set = baseline()
    owners = set(spec['deviceOnlyTypes'])
    found = {}
    device = target.sdk == 'xros'
    excluded = set()
    for index, (method, row, floor) in emitter.wrappers.items():
        key = row['module'] + ':' + row['id']
        if key not in signature_set and not (row['module'] == 'RealityKit' and row['name'].partition('.')[0] in owners):
            continue
        if row['status'] != 'swift-wrapper' or signature_set.get(key) != row['managed']:
            raise ValueError('Review device-only Swift projection ' + key + ' ' + row['managed'])
        found[key] = row['managed']
        row['physicalDevice'] = True
        if not device:
            signature, brace, _ = emitter.swift[index].partition(' {')
            if not brace or 'func ' + method + '(' not in signature or 'GaussianSplat' in signature:
                raise ValueError('The simulator cannot link this physical ABI: ' + signature)
            emitter.swift[index] = signature + ' { preconditionFailure("Physical visionOS device required") }'
            excluded.add(key)
    if found != signature_set:
        raise ValueError('Physical Swift wrapper inventory changed')
    if excluded:
        keep = []
        for row in emitter.report:
            key = row['module'] + ':' + row['id']
            if key in excluded:
                row['targetGuardFor'] = key
                emitter.specializations.append(row)
            else:
                keep.append(row)
        emitter.report = keep
