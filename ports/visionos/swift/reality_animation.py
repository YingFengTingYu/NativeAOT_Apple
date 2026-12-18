"""Closed RealityKit animation bindings, preserving the original declaration IDs."""

OWNERS = {'FromToByAnimation', 'SampledAnimation', 'FromToByAction', 'BlendTreeAnimation'}
FLOAT_ONLY = {'FromToByAction', 'BlendTreeAnimation'}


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
            if value not in supported or (owner in FLOAT_ONLY and value != 'Float'):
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
    expected = {prefix(v, t) for t in OWNERS for v in values if t not in FLOAT_ONLY or v == 'Float'}
    if selected != expected:
        raise ValueError('Missing generic RealityKit animation definitions')
    return result, sorted(set(types) | selected)


# Both Swift declarations quantify over the same EntityAction type. Keep
# the original precise IDs and specialize each member once, including arrays
# whose element is a nested associated type.
ACTION_OWNERS = {'ActionAnimation', 'ActionEventDefinition'}
ACTION_ID = 's:17RealityFoundation12EntityActionP'
ENABLE = 'SetEntityEnabledAction'
ENABLE_ID = 's:17RealityFoundation22SetEntityEnabledActionV'


def action_constraint(symbol):
    if symbol.get('swiftExtension', {}).get('constraints'):
        return False
    signature = symbol.get('swiftGenerics')
    if not signature:
        return symbol['kind']['identifier'] == 'swift.property'
    return (signature.get('parameters') == [dict(name='ActionType', index=0, depth=0)]
            and signature.get('constraints') == [dict(kind='conformance', lhs='ActionType',
                                                      rhs='EntityAction', rhsPrecise=ACTION_ID)])


def action_alias(owner):
    return 'SetEntityEnabled' + owner


def actions(rows, types, value):
    if value != ENABLE or value not in types:
        raise ValueError('Unsupported or unselected action type')
    declarations = {row['name']: row for row in rows if row['status'] in ('available', 'introduced-later')}
    concrete = declarations[value]
    if (concrete['id'] != ENABLE_ID or not concrete.get('entityAction') or
            declarations[value + '.EventParameterType']['declaration'] != 'typealias EventParameterType = Never' or
            declarations['ActionAnimation.EventDefinitionType']['declaration'] !=
            'typealias EventDefinitionType = ActionEventDefinition<ActionType>'):
        raise ValueError('RealityKit EntityAction or event parameter type changed')
    element = action_alias('ActionEventDefinition')
    native_event = f'ActionEventDefinition<{value}>'
    substitutions = {'ActionType': value, 'ActionType?': value + '?',
                     '[ActionAnimation<ActionType>.EventDefinitionType]': f'[{element}]',
                     '[ActionEventDefinition<ActionType>]': f'[{element}]'}
    selected, result = set(), []
    for r in rows:
        owner = r['path'][0]
        if (owner not in ACTION_OWNERS or not r.get('actionConstraint') or len(r['path']) > 2
                or r['status'] not in ('available', 'introduced-later')
                or r['kind'] not in ('struct', 'property', 'init')):
            result.append(r)
            continue
        alias = action_alias(owner)
        native = f'{owner}<{value}>'
        if len(r['path']) == 1:
            if r['declaration'] != f'struct {owner}<ActionType> where ActionType : EntityAction':
                raise ValueError('Unexpected action owner ' + owner)
            result.append(dict(r, generic=False, path=[alias], name=alias, specializedType=native))
            selected.add(alias)
            continue
        # Optional<Never> only has nil. Expose the defaulted initializer,
        # leave the property out of the bound inventory.
        if r['result'] == 'ActionEventDefinition<ActionType>.EventParameterType?':
            result.append(r)
            continue
        args = [substitutions.get(t, t) for t in r['parameters']]
        row = dict(r, generic=False, path=[alias, r['path'][1]], animationValue=value,
                   result=substitutions.get(r['result'], r['result']), arrayTypes={element: native_event})
        if r['kind'] == 'init':
            row['swift_result'] = native
            if owner == 'ActionEventDefinition':
                if (args != ['TimeInterval', 'TimeInterval', 'ActionEventDefinition<ActionType>.EventParameterType?']
                        or not r['declaration'].endswith('.EventParameterType? = nil)')):
                    raise ValueError('Missing default for action event parameter')
                args.pop()
                row['path'] = [alias, 'init(startTime:duration:)']
        result.append(dict(row, parameters=args))
    if selected != {action_alias(owner) for owner in ACTION_OWNERS}:
        raise ValueError('Missing generic RealityKit action declarations')
    return result, sorted(set(types) | selected)



SEQUENCES = {
    'JointTransforms': ('Transform', 's:17RealityFoundation9TransformV'),
    'BlendShapeWeights': ('Float', 's:Sf'),
    'RenderLayer.Set': ('RenderLayer', 's:17RealityFoundation11RenderLayerV'),
}


def sequence_element(symbol, owner):
    if owner not in SEQUENCES or symbol.get('swiftExtension', {}).get('constraints'):
        return
    element, precise = SEQUENCES[owner]
    generic = symbol.get('swiftGenerics', {})
    if (generic.get('parameters') == [dict(name='S', index=0, depth=0)] and
            generic.get('constraints') == [dict(kind='conformance', lhs='S', rhs='Sequence', rhsPrecise='s:ST'),
                                          dict(kind='sameType', lhs='S.Element', rhs=element, rhsPrecise=precise)]):
        return element


def sequences(rows):
    for row in rows:
        if row.get('sequenceElement'):
            if row['parameters'] != ['S'] or row['path'][-1] != 'init(_:)':
                raise ValueError('Unexpected generic sequence initializer ' + row['name'])
            row = dict(row, generic=False, parameters=['[' + row['sequenceElement'] + ']'])
        yield row


# Both nested Swift types are defined only on SampledAnimation where
# Value == JointTransforms. Some property graphs omit the outer constraint.
SKELETAL = 'SampledAnimation.SkeletalAnimationOperation'
MOTION = SKELETAL + '.RootMotionOptions'
JOINT = 'JointTransforms'
SAMPLED = 'SampledAnimation'
JOINT_BOXES = {SKELETAL: 'JointSkeletalOperation', MOTION: 'JointRootMotionOptions'}


def joint_scope(row):
    name = row['name']
    for scope in (MOTION, SKELETAL):
        if name.startswith(scope + '.'):
            return scope
    if name.startswith('SampledAnimation.processAndCreateAnimation('):
        return SAMPLED
    return None


def joint_owner(scope, declarations):
    if scope is None:
        return
    for shell in (SKELETAL, MOTION):
        row = declarations.get(shell)
        if not row or row['kind'] != 'struct' or row.get('animationValues') != [JOINT]:
            raise ValueError('Unverified JointTransforms constraint on ' + shell)
    return JOINT_BOXES.get(scope, prefix(JOINT, SAMPLED))


def skeletal(rows, types):
    parent = prefix(JOINT, SAMPLED)
    if parent not in types or JOINT not in types:
        raise ValueError('Missing joint sample specialization')
    declarations = {r['name']: r for r in rows if r['status'] in ('available', 'introduced-later')}
    joint_owner(SAMPLED, declarations)
    native = {alias: name.replace(SAMPLED, f'{SAMPLED}<{JOINT}>') for name, alias in JOINT_BOXES.items()}
    aliases = {'any AnimationDefinition': 'AnimationDefinition'}
    for alias, spelling in native.items():
        for item in (spelling, spelling.replace(f'<{JOINT}>', '<Value>')):
            aliases[item] = alias
            aliases['[' + item + ']'] = '[' + alias + ']'
    result = []
    for row in rows:
        name = row['name']
        scope = joint_scope(row)
        if name not in declarations:
            result.append(row)
        elif name in JOINT_BOXES:
            alias = JOINT_BOXES[name]
            result.append(dict(row, name=alias, path=[alias], generic=False, specializedType=native[alias]))
        elif scope and row['kind'] in ('type.method', 'type.property', 'property', 'method', 'init') and (
                JOINT in row.get('animationValues', ()) and (scope != SAMPLED or row['animationValues'] == [JOINT])):
            alias = joint_owner(scope, declarations)
            ret = aliases.get(row['result'], row['result'])
            lowered = dict(row, path=[alias, row['path'][-1]], animationValue=JOINT, generic=False,
                           parameters=[aliases.get(p, p) for p in row['parameters']], result=ret,
                           arrayTypes=native, specializedArguments=native)
            if row['kind'] == 'init':
                lowered['swift_result'] = native[alias]
            elif ret in native:
                lowered['swift_result'] = native[ret]
            result.append(lowered)
        else:
            result.append(row)
    return result, sorted(set(types) | set(native))


def targets(name, symbol):
    if not symbol.startswith('s:17RealityFoundation') or not symbol.endswith('fc'):
        raise ValueError('Unexpected RealityKit animation initializer: ' + symbol)
    current = '$s' + symbol[2:-1] + 'C'
    # The timing function's ABI predates the move to RealityFoundation.
    # Its extra module substitution also shifts the two optional time aliases.
    if name == 'JointTransforms.init(_:)':
        # Transform retains its RealityKit ABI while its declaration now
        # appears in RealityFoundation. Only accept the exact same constraint.
        return {current, current.replace('STRzAA9TransformV7Element', 'STRz0A3Kit9TransformV7Element', 1)}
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


# Swift owns the existential container. The C# handles never reinterpret the
# memory of a concrete animation or expose Swift witness tables to NativeAOT.
PROTOCOLS = {'AnimationDefinition', 'BlendTreeNode'}
NODES = {'BlendTreeSourceNode', 'BlendTreeBlendNode'}
ERASED = {'any AnimationDefinition': 'AnimationDefinition',
          '(any AnimationDefinition)?': 'AnimationDefinition?',
          'any BlendTreeNode': 'BlendTreeNode', '[any BlendTreeNode]': '[BlendTreeNode]'}


def blends(emitter, rows, types):
    declarations = {r['name']: r for r in rows if len(r['path']) == 1}
    for name in PROTOCOLS:
        proto = declarations.get(name)
        if not proto or proto['kind'] != 'protocol' or proto['status'] != 'available' or proto['generic']:
            raise ValueError('Missing RealityKit blend protocol ' + name)
    targets = PROTOCOLS | NODES | {'FloatBlendTreeAnimation', 'AnimationResource'}
    if not targets - PROTOCOLS <= set(types):
        raise ValueError('Incomplete RealityKit blend types')
    emitter.swift.append(BLEND_VALIDATION)
    result = []
    for row in rows:
        if len(row['path']) == 1 and row['name'] in PROTOCOLS:
            row = dict(row, boxedProtocol=True)
        elif len(row['path']) == 2 and row['path'][0] in targets and not row['generic']:
            if (row['name'] == 'AnimationResource.generate(with:)' and
                    row['parameters'] == ['any AnimationDefinition'] and row['result'] == 'AnimationResource'):
                if 'throws' not in row['declaration'].split():
                    raise ValueError('Expected a throwing RealityKit resource generator')
                row = dict(row, validateBlend=True)
            row = dict(row, parameters=[ERASED.get(p, p) for p in row['parameters']],
                       result=ERASED.get(row['result'], row['result']))
        result.append(row)
    emitter.managed.append('namespace SwiftBindings.RealityKit {')
    for name in sorted(types):
        decl = declarations.get(name, {})
        native = decl.get('specializedType', name)
        if name in NODES:
            proto = 'BlendTreeNode'
        elif native.endswith('>') and native.startswith((
                'FromToByAnimation<', 'SampledAnimation<', 'BlendTreeAnimation<', 'ActionAnimation<')):
            proto = 'AnimationDefinition'
        else:
            continue
        floor = None
        if native.startswith('ActionAnimation<') and decl['status'] == 'introduced-later':
            floor = decl['introduced']
        elif decl['status'] != 'available':
            raise ValueError('Unexpected availability for blend conversion ' + name)
        token = 'vsbconvert' + name
        # Let swiftc determine the floor of the *closed* type too. For
        # example, BlendShapeWeights shipped later than SampledAnimation.
        entry = dict(id=token, module='RealityKit', name=name + '.As' + proto)
        emitter.wrappers[len(emitter.swift)] = (token, entry, floor)
        emitter.swift.append(f"""public func {token}(_ input: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {{
    let value: any RealityKit.{proto} = vsbBorrow(input, RealityKit.{native}.self).value
    return Unmanaged.passRetained(VSBStorage<any RealityKit.{proto}>(value)).toOpaque()
}}""")
        emitter.managed.append(f"""public sealed partial class {name} {{
    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}(SwiftHandle source);
    public {proto} As{proto}() {{ /*guard:{token}*/ return new({token}(Handle)); }}
}}""")
    emitter.managed.append('}')
    return result, sorted(set(types) | PROTOCOLS)


# A one-input blend crashes in CoreRE during asset registration on the 27.2
# simulator, even with a pure Swift caller. Keep editable, incomplete trees
# usable until the caller tries to turn one into a playable resource.
BLEND_VALIDATION = """
private enum VSBBlendError: Error { case insufficientSources, missingSource }
private func vsbValidateBlend(_ definition: any RealityKit.AnimationDefinition) throws -> any RealityKit.AnimationDefinition {
    guard let tree = definition as? RealityKit.BlendTreeAnimation<Float> else { return definition }
    var pending: [any RealityKit.BlendTreeNode] = [tree.root]
    while let node = pending.popLast() {
        if let blend = node as? RealityKit.BlendTreeBlendNode {
            guard blend.sources.count >= 2 else { throw VSBBlendError.insufficientSources }
            pending.append(contentsOf: blend.sources)
        } else if let leaf = node as? RealityKit.BlendTreeSourceNode {
            guard let source = leaf.source else { throw VSBBlendError.missingSource }
            if let nested = source as? RealityKit.BlendTreeAnimation<Float> { pending.append(nested.root) }
        }
    }
    return definition
}
"""
