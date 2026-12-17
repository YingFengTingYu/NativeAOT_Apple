"""Project distinct ComponentSet overloads, including the SDK's renamed ABI accessors."""
from dataclasses import dataclass

ACTOR = '@MainActor @preconcurrency '
ANIMATED = '_ImplicitlyAnimatableBuiltinComponent'


@dataclass(frozen=True)
class Access:
    suffix: str
    declaration: str
    constraint: str
    index: str
    abi: str = ''


def accessors():
    result = {}
    for constraint, prefix in [('Component', ''), (ANIMATED, 'Animated')]:
        def decl(args):
            return ACTOR + f'subscript<T>({args}) -> T? where T : {constraint} {{ get set }}'

        plain = decl('componentType: T.Type')
        optimized = decl('optimized componentType: T.Type')
        labeled = decl('componentType componentType: T.Type')
        result[f'Get{prefix}Optimized'] = Access('subscript(_:)', f'@abi({optimized}) {plain}',
                                                constraint, 'C.self', 'optimized')
        result[f'Get{prefix}ByType'] = Access('subscript(componentType:)', f'@abi({plain}) {labeled}',
                                             constraint, 'componentType: C.self', 'componentType')
        result[f'Get{prefix}BackDeployed'] = Access('subscript(_:_:)',
            decl('componentType: T.Type, backDeploy: Void = ()'), constraint, 'C.self, ()')
        if constraint == 'Component':
            result['GetWithoutAnimation'] = Access('subscript(withoutAnimation:)',
                decl('withoutAnimation withoutAnimation: T.Type'), constraint, 'withoutAnimation: C.self')
    return result


TYPED = accessors()
OWNER = 'SwiftBindings.RealityKit.EntityComponentSet.'
OBSERVABLE_OWNER = 'SwiftBindings.RealityKit.EntityObservableComponents.'
OBSERVABLE = {
    'Get': Access('subscript(_:)', 'subscript<T>(type: T.Type) -> T? where T : Component { get set }',
                  'Component', 'C.self'),
    'GetAnimated': Access('subscript(_:)', 'subscript<T>(componentType: T.Type) -> T? where T : '
                          + ANIMATED + ' { get set }', ANIMATED, 'C.self'),
}
ACCESSORS = {OWNER: TYPED, OBSERVABLE_OWNER: OBSERVABLE}
PROPERTIES = {'Entity.ComponentSet.' + x.suffix for x in TYPED.values()}
PROPERTIES.update('Entity.Observable.Components.' + x.suffix for x in OBSERVABLE.values())


def abi_signature(member, signature):
    # These are two different public subscripts. Only apply @abi to a
    # declaration which matched the full graph signature during generation.
    access = TYPED.get(member)
    if not access or not access.abi:
        return signature
    before, after = ('', 'optimized: ') if access.abi == 'optimized' else ('componentType: ', '')
    base = f'<A where A: RealityKit.{access.constraint}>'
    expected = f'{base}({before}A.Type) -> A?'
    if not signature.endswith(expected):
        raise ValueError('Unexpected ComponentSet ABI source for ' + member + ': ' + signature)
    return signature[:-len(expected)] + f'{base}({after}A.Type) -> A?'


def swift_wrapper(access, token, read, owner='Entity.ComponentSet'):
    # Open the concrete metatype under the constraint of this overload.
    # A missing component is success with a nil output, unlike an invalid type.
    pointer = 'UnsafeMutableRawPointer'
    if read:
        argument = f'_ output: UnsafeMutablePointer<{pointer}?>'
        body = f'output.pointee = storage.value[{access.index}].map {{ vsbRetain($0) }}'
        initialize = 'output.pointee = nil\n    '
    else:
        argument = f'_ item: {pointer}?'
        body = f'''let value = item.map(vsbUnboxComponent)
        if let value, !(value is C) {{ return 0 }}
        storage.value[{access.index}] = value as? C'''
        initialize = ''
    kind = 'let type = vsbComponent(key)!'
    if access.constraint == ANIMATED:
        kind = f'guard let type = vsbComponent(key)! as? any RealityKit.{ANIMATED}.Type else {{ return 0 }}'
    return f'''@MainActor public func {token}(_ raw: {pointer}, _ key: {pointer}, {argument}) -> UInt8 {{
    {initialize}{kind}
    func accessValue<C: RealityKit.{access.constraint}>(_: C.Type) -> UInt8 {{
        let storage = vsbBorrow(raw, {owner}.self)
        {body}
        return 1
    }}
    return accessValue(type)
}}'''


def managed_wrapper(member, token, read, owner='EntityComponentSet'):
    function = member if read else 'Set' + member[3:]
    argument = 'out nint result' if read else 'SwiftHandle item'
    passed = 'out nint result' if read else 'value?.ComponentHandle ?? SwiftHandle.Nil'
    returns = '\n        return result == 0 ? null : T.FromRetained(result);' if read else ''
    return f'''public sealed partial class {owner} {{
    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern byte {token}(SwiftHandle handle, SwiftHandle type, {argument});

    /*available:{token}*/public {'T?' if read else 'void'} {function}<T>({'' if read else 'T? value'}) where T : class, IComponent<T>
    {{
        /*guard:{token}*/ global::UIKit.MainThread.VerifyAccess();
        using var type = T.TypeToken;
        if ({token}(Handle, type.Handle, {passed}) == 0)
            throw new ArgumentException("Component type does not satisfy the Swift subscript constraint.", nameof(T));{returns}
    }}
}}'''


def append_typed(emitter, rows, entries):
    from reality_components import component_member
    for prefix, accessors in ACCESSORS.items():
        observed = prefix == OBSERVABLE_OWNER
        owner = 'Entity.Observable.Components' if observed else 'Entity.ComponentSet'
        for member, access in accessors.items():
            row = component_member(rows, access.suffix, access.declaration, owner)
            entry = entries[row['id']]
            if 'managed' in entry or 'imports' in entry:
                raise ValueError('Duplicate typed component projection ' + row['name'])
            entry.update(status='swift-wrapper', managed=prefix + member, imports={})
            floor = row['introduced'] if row['status'] == 'introduced-later' else None
            for role in ('get', 'set'):
                token = ('vsbobservablecomp' if observed else 'vsbcomp') + role + member[3:].lower()
                entry['imports'][role] = dict(method=token, entryPoint='@' + token + '@')
                emitter.wrappers[len(emitter.swift)] = token, entry, floor
                emitter.swift.append(swift_wrapper(access, token, role == 'get', owner))
                emitter.managed.append(managed_wrapper(member, token, role == 'get', owner.replace('.', '')))
