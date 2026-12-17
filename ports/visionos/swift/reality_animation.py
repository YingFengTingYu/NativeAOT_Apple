"""Closed RealityKit animation bindings, preserving the original declaration IDs."""

OWNERS = {'FromToByAnimation', 'SampledAnimation', 'FromToByAction'}


# Preserve both the specialized spelling and the defining Swift type ID.
# SIMD dimensions share a generic shape but have different nominal types.
VALUES = {
    'Float': ('s:Sf', 'Float'), 'Double': ('s:Sd', 'Double'),
    **{f'SIMD{n}<Float>': (f's:s5SIMD{n}V', f'Vector{n}') for n in (2, 3, 4)},
    'simd_quatf': ('c:@SA@simd_quatf', 'Quaternion'),
    'Transform': ('s:17RealityFoundation9TransformV', 'Transform'),
    'JointTransforms': ('s:17RealityFoundation15JointTransformsV', 'JointTransforms'),
    'BlendShapeWeights': ('s:17RealityFoundation17BlendShapeWeightsV', 'BlendShapeWeights'),
}


def constraints(symbol, value='Float'):
    generic = symbol.get('swiftGenerics', {})
    extension = symbol.get('swiftExtension', {})
    if any((p['name'], p['depth'], p['index']) != ('Value', 0, 0) for p in generic.get('parameters', [])):
        return False
    conditions = [*generic.get('constraints', []), *extension.get('constraints', [])]
    allowed = {('Value', 'conformance', 'AnimatableData', 's:17RealityFoundation14AnimatableDataP'),
               ('Value', 'sameType', value, VALUES[value][0])}
    return all((c['lhs'], c['kind'], c['rhs'], c.get('rhsPrecise')) in allowed for c in conditions)


def prefix(value, owner):
    return VALUES[value][1] + owner


def project(rows, types, values=('Float',), helpers=None):
    if not values or values[0] != 'Float' or len(set(values)) != len(values) or not set(values) <= VALUES.keys():
        raise ValueError('Unknown or duplicate animation specialization')
    selected = set()
    result = []
    for r in rows:
        path = r['path']
        supported = r.get('animationValues', ())
        owner = path[0]
        if (len(path) > 2 or owner not in OWNERS or r['status'] not in ('available', 'introduced-later')
                or r['kind'] not in ('struct', 'property', 'init') or 'any Decoder' in r.get('parameters', ())):
            result.append(r)
            continue
        emitted = False
        for value in values:
            if value not in supported or (owner == 'FromToByAction' and value != 'Float'):
                continue
            alias = prefix(value, owner)
            if len(path) == 1:
                if r['kind'] != 'struct' or r['declaration'] != f'struct {owner}<Value> where Value : AnimatableData':
                    raise ValueError('Unknown RealityKit animation type: ' + owner)
                selected.add(alias)
                result.append(dict(r, name=alias, path=[alias], generic=False, specializedType=f'{owner}<{value}>'))
                emitted = True
                continue
            if r['kind'] not in ('property', 'init'):
                continue
            # Bind each generic declaration once. Additional constructors make
            # its closed types usable without adding duplicate graph entries.
            helper = len(supported) > 1 and value != 'Float'
            if helper and (r['kind'] != 'init' or value in ('JointTransforms', 'BlendShapeWeights')):
                continue
            substitutions = {'Value': value, 'Value?': value + '?', '[Value]': f'[{value}]'}
            row = dict(r, path=[alias, path[-1]], generic=False, animationValue=value,
                       parameters=[substitutions.get(t, t) for t in r['parameters']],
                       result=substitutions.get(r['result'], r['result']))
            if r['kind'] == 'init':
                row['swift_result'] = f'{owner}<{value}>'
            if helper:
                row['id'] = alias + '.' + path[-1]
                if helpers is None:
                    raise ValueError('Shared animation constructors require a separate helper inventory')
                helpers.add(row['id'])
            result.append(row)
            emitted = True
        if not emitted:
            result.append(r)
    expected = {prefix(v, t) for t in OWNERS for v in values if t != 'FromToByAction' or v == 'Float'}
    if selected != expected:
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
        # The generic, joint and blend-shape initializers have distinct
        # substitution tables. Only shift the two repeated optional times.
        slot = (13 if name.startswith('FromToByAnimation.init(jointNames:') else
                10 if name.startswith('FromToByAnimation.init(weightNames:') else 6)
        tail = f'SdSgA{slot}_A{slot}_S2dSftcfC'
        if not legacy.endswith(tail):
            return {current}
        return {current, legacy[:-len(tail)] + f'SdSgA{slot + 1}_A{slot + 1}_S2dSftcfC'}
    return {current}
