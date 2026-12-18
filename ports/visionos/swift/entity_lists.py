'''Bind the EntityCollection requirements on live children and the defaults on independent lists.'''
import re

PREFIX = 's:17RealityFoundation16EntityCollectionP'
# Selector, signature, C# method, argument shapes, Swift call, available as a default.
MEMBERS = (
    ('append(_:)', 'append(_ entity: Entity)', 'Append', 'e', 'append(item)', True),
    ('append(contentsOf:)', 'append<S>(contentsOf sequence: S)', 'AppendRange', 's', 'append(contentsOf: items)', True),
    ('insert(_:beforeIndex:)', 'insert(_ entity: Entity, beforeIndex index: Int)',
     'Insert', 'ei', 'insert(item, beforeIndex: index)', True),
    ('insert(contentsOf:beforeIndex:)', 'insert<S>(contentsOf sequence: S, beforeIndex index: Int)',
     'InsertRange', 'si', 'insert(contentsOf: items, beforeIndex: index)', False),
    ('remove(_:)', 'remove(_ entity: Entity)', 'Remove', 'e', 'remove(item)', True),
    ('remove(at:)', 'remove(at index: Int)', 'RemoveAt', 'i', 'remove(at: index)', False),
    ('removeAll()', 'removeAll()', 'RemoveAll', '', 'removeAll()', True),
    ('removeAll(where:)', 'removeAll(where: (Entity) throws -> Bool) rethrows',
     'RemoveWhere', 'p', 'removeAll', True),
    ('replaceAll(_:)', 'replaceAll<S>(_ entities: S)', 'ReplaceAll', 's', 'replaceAll(items)', True),
)


def select(rows, default, name, signature):
    key = 'EntityCollection.' + name
    matches = [row for row in rows if row['name'] == key and row['id'].startswith(PREFIX)
               and row['id'].startswith(PREFIX + 'AAE') == default]
    if '<S>' in signature:
        signature += ' where S : Sequence, S.Element : Entity'
    if default:
        signature = signature.replace('(where:', '(where shouldBeRemoved:')
    if (len(matches) != 1 or matches[0]['kind'] != 'method' or matches[0]['status'] != 'available' or
            matches[0]['declaration'].strip() != 'mutating func ' + signature):
        raise ValueError('Incorrect EntityCollection declaration for ' + key)
    return matches[0]


# Only provide the two primitives required to use Apple's implementations. In particular
# neither Swift nor managed code here implements the seven protocol extension algorithms.
STORAGE = '''
private struct VSBEntityList: RealityKit.EntityCollection {
    private var storage = [RealityKit.Entity]()
    var startIndex: Int { storage.startIndex }
    var endIndex: Int { storage.endIndex }
    func index(after i: Int) -> Int { storage.index(after: i) }
    subscript(index: Int) -> RealityKit.Entity { storage[index] }
    mutating func insert<S: Sequence>(contentsOf elements: S, beforeIndex i: Int) where S.Element: RealityKit.Entity {
        storage.insert(contentsOf: Array(elements), at: i)
    }
    mutating func remove(at index: Int) { storage.remove(at: index) }
}

private enum VSBEntityPredicateError: Error { case aborted }

@MainActor public func vsbmakeentitylist() -> UnsafeMutableRawPointer {
    vsbRetain(VSBEntityList())
}
@MainActor public func vsbmakeentitycollection(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let live: any RealityKit.EntityCollection = vsbBorrow(raw, RealityKit.Entity.ChildCollection.self).value
    return vsbRetain(live)
}'''

PREDICATE = '''
    do {
        try list.removeAll { entity in
            let verdict = visit(context, vsbRetain(entity))
            guard verdict != 2 else { throw VSBEntityPredicateError.aborted }
            return verdict == 1
        }
    } catch { return 0 }
'''

MANAGED_PREDICATE = '''
    private sealed class Filter(Func<Entity, bool> predicate) {
        internal readonly Func<Entity, bool> Predicate = predicate;
        internal global::System.Runtime.ExceptionServices.ExceptionDispatchInfo? Failure;
    }

    [UnmanagedCallersOnly]
    private static byte Visit(nint context, nint raw) {
        var state = (Filter)GCHandle.FromIntPtr(context).Target!;
        try {
            using var entity = new Entity(raw);
            return state.Predicate(entity) ? (byte)1 : (byte)0;
        } catch (Exception error) {
            state.Failure = global::System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(error);
            return 2;
        }
    }
'''


def native(token, typ, args, call):
    params = ['_ raw: UnsafeMutableRawPointer']
    code = [f'let box = vsbBorrow(raw, {typ})', 'var list = box.value']
    if 'i' in args:
        op = '<=' if call.startswith('insert') else '<'
        code.append(f'guard index >= list.startIndex, index {op} list.endIndex else {{ return 0 }}')
    for arg in args:
        if arg in 'es':
            params.append('_ input: UnsafeMutableRawPointer')
            code.append('let item = vsbBorrow(input, RealityKit.Entity.self).value' if arg == 'e'
                        else 'let items = AnySequence(vsbUnpackArray(input, RealityKit.Entity.self))')
        elif arg == 'i':
            params.append('_ index: Int')
        elif arg == 'p':
            params.extend(('_ context: UnsafeMutableRawPointer',
                           '_ visit: @convention(c) (UnsafeMutableRawPointer, UnsafeMutableRawPointer) -> UInt8'))
    code.append(PREDICATE.strip() if args == 'p' else 'list.' + call)
    # Keep managed callbacks outside the exclusive access to the box.
    code += ['box.value = list', 'return 1']
    return ('@MainActor public func ' + token + '(' + ', '.join(params) + ') -> UInt8 {\n    ' +
            '\n    '.join(code) + '\n}')


def managed(token, method, args):
    abi = ['SwiftHandle handle']
    inputs = []
    passed = ['handle']
    body = ['VerifyMutation();']
    for arg in args:
        if arg == 'e':
            inputs.append('Entity item')
            body.append('ArgumentNullException.ThrowIfNull(item);')
            abi.append('SwiftHandle item')
            passed.append('item.Handle')
        elif arg == 's':
            inputs.append('global::System.Collections.Generic.IEnumerable<Entity> items')
            body.append('using var list = SwiftHandle.Pack(global::System.Linq.Enumerable.ToArray(items), static e => e.Handle);')
            abi.append('SwiftHandle list')
            passed.append('list')
        elif arg == 'i':
            inputs.append('nint index')
            abi.append('nint index')
            passed.append('index')
        elif arg == 'p':
            inputs.append('Func<Entity, bool> predicate')
            abi.append('nint context, delegate* unmanaged<nint, nint, byte> visit')
            passed.append('GCHandle.ToIntPtr(context), &Visit')
    invoke = token + '(' + ', '.join(passed) + ')'
    doc = ''
    if 'i' in args:
        body.append(f'if ({invoke} == 0) throw new ArgumentOutOfRangeException(nameof(index));')
    elif args == 'p':
        doc = '/// <summary>Borrow each entity for the callback only. Do not mutate this hierarchy while filtering.</summary>\n    '
        body += ['ArgumentNullException.ThrowIfNull(predicate);', 'var state = new Filter(predicate);',
                 'var context = GCHandle.Alloc(state);', 'filtering = true;',
                 'try {', f'    if ({invoke} == 0) state.Failure!.Throw();',
                 '} finally { filtering = false; context.Free(); }']
    else:
        body.append(invoke + ';')
    return f'''
    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern unsafe byte {token}({", ".join(abi)});

    {doc}public unsafe void {method}({", ".join(inputs)}) {{
        ''' + '\n        '.join(body) + '''
    }'''


def append_lists(emitter, rows):
    emitter.swift.append(STORAGE)
    for default in (False, True):
        alias = 'EntityList' if default else 'EntityCollection'
        typ = 'VSBEntityList.self' if default else '(any RealityKit.EntityCollection).self'
        prefix = 'vsb' + alias.lower()
        create = 'vsbmake' + alias.lower()
        emitter.swift.append(f'''@MainActor public func {prefix}values(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {{
    let list = vsbBorrow(raw, {typ}).value
    return vsbPackArray(Array(list))
}}''')
        emitter.managed.append(f'''public sealed class {alias} : IDisposable {{
    private readonly SwiftHandle handle;
    private bool filtering;
    private void VerifyMutation() {{
        global::UIKit.MainThread.VerifyAccess();
        if (filtering) throw new InvalidOperationException("Cannot edit the entity collection from its predicate.");
    }}

    [DllImport("__Internal", EntryPoint = "@{create}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {create}({'' if default else 'SwiftHandle children'});
    public {alias}({'' if default else 'EntityChildCollection children'}) {{
        global::UIKit.MainThread.VerifyAccess();
        {'' if default else 'ArgumentNullException.ThrowIfNull(children); '}handle = new SwiftHandle({create}({'' if default else 'children.Handle'}));
    }}
    public void Dispose() => handle.Dispose();

    [DllImport("__Internal", EntryPoint = "@{prefix}values@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {prefix}values(SwiftHandle handle);
    public Entity[] ToArray() {{
        global::UIKit.MainThread.VerifyAccess();
        return SwiftHandle.Unpack({prefix}values(handle), static raw => new Entity(raw));
    }}
''' + MANAGED_PREDICATE)
        for name, signature, method, args, call, has_default in MEMBERS:
            token = prefix + method.lower()
            if not default or has_default:
                row = select(rows, default, name, signature)
                emitter.report.append(dict(module='RealityKit', name=row['name'], id=row['id'], status='swift-wrapper',
                                           managed='SwiftBindings.RealityKit.' + alias + '.' + method,
                                           imports={'call': dict(method=token, entryPoint='@' + token + '@')}))
            emitter.swift.append(native(token, typ, args, call))
            emitter.managed.append(managed(token, method, args))
        emitter.managed.append('}')


def verify_lists(functions, linked, rows):
    shapes = {name: args for name, _, _, args, _, _ in MEMBERS}
    for row in rows:
        if row['module'] != 'RealityKit' or row['status'] != 'swift-wrapper' or not row['name'].startswith('EntityCollection.'):
            continue
        entry = row['imports']['call']['entryPoint']
        body = functions.get(entry, '')
        if entry not in linked:
            raise ValueError('Missing entity collection wrapper ' + entry)
        if row['id'].startswith(PREFIX + 'AAE'):
            # The SDK's USR records RealityFoundation.Entity, the ABI uses its original RealityKit module.
            target = '$s' + row['id'][2:]
            targets = {target, target.replace('AA0C0C', '0A3Kit0C0C')}
            calls = re.findall(r' = function_ref @(\$s\S+) : ', body)
            if sum(x in targets for x in calls) != 1:
                raise ValueError('Incorrect default implementation for ' + entry + ' -> ' + target)
        else:
            name = row['name'].split('.')[-1]
            args = shapes[name]
            generic = '<S where S : Sequence, S.Element : Entity>' if 's' in args else ''
            types = ', '.join({'s': 'S', 'e': 'Entity', 'i': 'Int', 'p': '(Entity) throws -> Bool'}[a] for a in args)
            error = ' throws' if args == 'p' else ''
            expected = (name.partition('(')[0] + ' : <Self where Self : EntityCollection>' + generic +
                        ' (inout Self) -> (' + types + ')' + error + ' -> ()')
            calls = re.findall(r' = witness_method [^\n]+?, #EntityCollection\.(.+?), %', body)
            if calls != [expected]:
                raise ValueError(f'Incorrect EntityCollection witness {entry} -> {calls}, expected {expected}')
