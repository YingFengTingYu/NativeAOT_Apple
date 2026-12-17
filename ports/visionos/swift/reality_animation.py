"""Closed RealityKit animation bindings, preserving the original declaration IDs."""

OWNERS = {'FromToByAnimation', 'SampledAnimation', 'FromToByAction'}


def constraints(symbol):
    generic = symbol.get('swiftGenerics', {})
    extension = symbol.get('swiftExtension', {})
    if any((p['name'], p['depth'], p['index']) != ('Value', 0, 0) for p in generic.get('parameters', [])):
        return False
    conditions = [*generic.get('constraints', []), *extension.get('constraints', [])]
    allowed = {('Value', 'conformance', 'AnimatableData', 's:17RealityFoundation14AnimatableDataP'),
               ('Value', 'sameType', 'Float', 's:Sf')}
    return all((c['lhs'], c['kind'], c['rhs'], c.get('rhsPrecise')) in allowed for c in conditions)


def project(rows, types):
    selected = set()
    result = []
    for r in rows:
        path = r['path']
        if (not r.get('floatAnimation') or len(path) > 2 or path[0] not in OWNERS or
                r['status'] not in ('available', 'introduced-later')):
            result.append(r)
            continue
        owner = path[0]
        alias = 'Float' + owner
        if len(path) == 1:
            if r['kind'] != 'struct' or r['declaration'] != f'struct {owner}<Value> where Value : AnimatableData':
                raise ValueError('Unknown RealityKit animation type: ' + owner)
            selected.add(alias)
            result.append(dict(r, name=alias, path=[alias], generic=False, specializedType=owner + '<Float>'))
        elif r['kind'] in ('property', 'init') and 'any Decoder' not in r['parameters']:
            substitutions = {'Value': 'Float', 'Value?': 'Float?', '[Value]': '[Float]'}
            row = dict(r, path=[alias, path[-1]], generic=False, animationValue='Float',
                       parameters=[substitutions.get(t, t) for t in r['parameters']],
                       result=substitutions.get(r['result'], r['result']))
            if r['kind'] == 'init':
                row['swift_result'] = owner + '<Float>'
            result.append(row)
        else:
            result.append(r)
    if selected != {'Float' + t for t in OWNERS}:
        raise ValueError('Missing generic RealityKit animation definitions')
    return result, sorted(set(types) | selected)


def targets(name, symbol):
    if not symbol.startswith('s:17RealityFoundation') or not symbol.endswith('fc'):
        raise ValueError('Unexpected RealityKit animation initializer: ' + symbol)
    current = '$s' + symbol[2:-1] + 'C'
    # The timing function's ABI predates the move to RealityFoundation.
    # Its extra module substitution also shifts the two optional time aliases.
    if name.startswith('FromToByAction.init('):
        return {current, current.replace('AA23AnimationTimingFunctionV', '0A3Kit23AnimationTimingFunctionV', 1)}
    if name.startswith('FromToByAnimation.init(') and 'AA0F14TimingFunctionV' in current:
        legacy = current.replace('AA0F14TimingFunctionV', '0A3Kit0F14TimingFunctionV', 1)
        return {current, legacy.replace('SdSgA6_A6_S2dSftcfC', 'SdSgA7_A7_S2dSftcfC')}
    return {current}
