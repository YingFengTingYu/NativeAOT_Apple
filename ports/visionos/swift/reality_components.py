"""Generate one set of managed component types for every supported visionOS target."""
from symbols import Target, TARGETS


def component_types(rows):
    return {row['name'] for row in rows if row.get('component') and not row['generic']
            and row['kind'] in ('struct', 'enum', 'class') and row['status'] in ('available', 'introduced-later')}


def event_components(required, components):
    if not set(required) <= components:
        raise ValueError('Missing required RealityKit event component conformance')
    return required + sorted(components.difference(required))


def common_components(target, rows, spec):
    # RealityKit can export hardware-only components. Keep those in the
    # per-target inventory, outside the common managed DLL.
    names = component_types(rows)
    for rid in TARGETS:
        if rid == target.rid:
            continue
        peer = Target(rid, target.minimum)
        other = peer.inspect(spec['module'])
        for extra in spec.get('index', []):
            other.extend(peer.inspect(extra, extensions=True))
        names.intersection_update(component_types(other))
    return names
