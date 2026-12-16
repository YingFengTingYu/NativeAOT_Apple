"""Check both public graph names and the ABI spellings used for RealityKit entities."""
from event_audit import demangle


CONSTRUCTORS = {
    'Entity.init(components:)',
    'AnchorEntity.init(_:trackingMode:physicsSimulation:)',
    'AnchoringComponent.init(_:trackingMode:physicsSimulation:)',
}


def matching_constructors(symbol, candidates):
    if not symbol.startswith('s:17RealityFoundation') or not symbol.endswith('fc'):
        raise ValueError('Unexpected entity initializer ' + symbol)
    target = '$s' + symbol[2:-1] + 'C'
    methods = {s for s in candidates if s.startswith(('$s10RealityKit', '$s17RealityFoundation')) and s.endswith('fC')}
    if not methods:
        return set()
    # Convenience initializers in the ABI-compatible extension demangle as
    # init instead of __allocating_init. Keep the entire argument list, all
    # labels and every generic constraint, including repeat each T.
    signatures = {
        k: v.replace('(extension in RealityFoundation):', '').replace('.__allocating_init', '.init')
        for k, v in demangle(sorted(methods | {target})).items()
    }
    return {s for s in methods if signatures[s] == signatures[target]}
