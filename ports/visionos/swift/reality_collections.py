"""Specialize bounded RealityKit collections without assuming Swift collection layout."""
from emit import managed_name
from reality_events import lookup

ROOTS = 'RealityViewEntityCollection'
CHILDREN = 'Entity.ChildCollection'
SEQUENCES = {
    'append(contentsOf:)': 'append<S>(contentsOf sequence: S)',
    'append(contentsOf:preservingWorldTransforms:)':
        'append<S>(contentsOf sequence: S, preservingWorldTransforms: Bool = false)',
    'insert(contentsOf:beforeIndex:)': 'insert<S>(contentsOf sequence: S, beforeIndex index: Int)',
    'replaceAll(_:)': 'replaceAll<S>(_ children: S)',
    'replaceAll(_:preservingWorldTransforms:)': 'replaceAll<S>(_ children: S, preservingWorldTransforms: Bool = false)',
}


def lower_sequence(row, owner):
    name = row['path'][-1]
    if owner not in (ROOTS, CHILDREN) or name not in SEQUENCES or not row['generic']:
        return row
    signature = ('mutating ' if owner == ROOTS else '@MainActor @preconcurrency ')
    signature += 'func ' + SEQUENCES[name] + ' where S : Sequence, S.Element : Entity'
    if row['declaration'].strip() != signature or row['parameters'][0] != 'S' or row['result'] != '()':
        raise ValueError('Unexpected RealityKit entity sequence ' + row['name'])
    return dict(row, parameters=['[Entity]', *row['parameters'][1:]], entity_sequence=True, generic=False)


def report(emitter, rows, name, kind, signature, managed, links):
    row = lookup(rows, name, kind)
    if row['declaration'].strip() != signature or row['status'] != 'available':
        raise ValueError('Unexpected RealityKit collection declaration for ' + name)
    imports = {role: dict(method=token, entryPoint='@' + token + '@') for role, token in links.items()}
    emitter.report.append(dict(module='RealityKit', name=name, id=row['id'], status='swift-wrapper',
                               managed='SwiftBindings.RealityKit.' + managed, imports=imports))


def append_subscript(emitter, rows, typ):
    mutable = typ == CHILDREN
    alias = managed_name(typ)
    getter = 'vsbchildat' if mutable else 'vsbrootat'
    links = {'get': getter}
    if mutable:
        links['set'] = 'vsbchildset'
    signature = ('@MainActor @preconcurrency ' if mutable else '') + 'subscript(index: Int) -> Entity { get'
    signature += ' set }' if mutable else ' }'
    report(emitter, rows, typ + '.subscript(_:)', 'subscript', signature, alias + '.Item', links)
    emitter.swift.append(f'''@MainActor public func {getter}(_ raw: UnsafeMutableRawPointer, _ index: Int) -> UnsafeMutableRawPointer? {{
    let list = vsbBorrow(raw, {typ}.self).value
    guard index >= list.startIndex, index < list.endIndex else {{ return nil }}
    return vsbRetain(list[index])
}}''')
    if mutable:
        emitter.swift.append('''@MainActor public func vsbchildset(_ raw: UnsafeMutableRawPointer, _ index: Int,
                                      _ entity: UnsafeMutableRawPointer) -> UInt8 {
    var list = vsbBorrow(raw, Entity.ChildCollection.self).value
    guard index >= list.startIndex, index < list.endIndex else { return 0 }
    list[index] = vsbBorrow(entity, Entity.self).value
    return 1
}''')
    setter = '''
    [DllImport("__Internal", EntryPoint = "@vsbchildset@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern byte vsbchildset(SwiftHandle handle, nint index, SwiftHandle entity);
''' if mutable else ''
    write = '''
        set {
            global::UIKit.MainThread.VerifyAccess();
            ArgumentNullException.ThrowIfNull(value);
            if (vsbchildset(Handle, index, value.Handle) == 0) throw new ArgumentOutOfRangeException(nameof(index));
        }''' if mutable else ''
    emitter.managed.append(f'''public sealed partial class {alias} {{
    [DllImport("__Internal", EntryPoint = "@{getter}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {getter}(SwiftHandle handle, nint index);
    {setter.strip()}
    public Entity this[nint index] {{
        get {{
            global::UIKit.MainThread.VerifyAccess();
            var raw = {getter}(Handle, index);
            return raw != 0 ? new Entity(raw) : throw new ArgumentOutOfRangeException(nameof(index));
        }}{write}
    }}
}}''')


def append_content(emitter, rows, protocol):
    typ = 'RealityViewContentProtocol' if protocol else 'RealityViewContent'
    alias = 'IRealityViewContent' if protocol else typ
    name = 'RootEntities' if protocol else 'Entities'
    result = 'Self.Entities' if protocol else ROOTS
    token = 'vsbprotocolroots' if protocol else 'vsbcontentroots'
    declaration = 'partial interface' if protocol else 'sealed partial class'
    source = 'Content' if protocol else 'handle'
    report(emitter, rows, typ + '.entities', 'property', f'var entities: {result} {{ get nonmutating set }}',
           alias + '.' + name, {'get': token, 'set': token + 'set'})
    read = 'vsbReadRoots(content)' if protocol else 'content.entities'
    write = 'vsbWriteRoots(content, value)' if protocol else 'content.entities = value'
    emitter.swift.append(f'''@MainActor public func {token}(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {{
    let content = vsbBorrow(raw, RealityViewContent.self).value
    return vsbRetain({read})
}}

@MainActor public func {token}set(_ raw: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer) {{
    let content = vsbBorrow(raw, RealityViewContent.self).value
    let value = vsbBorrow(list, RealityViewEntityCollection.self).value
    {write}
}}''')
    emitter.managed.append(f'''public {declaration} {alias} {{
    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}(SwiftHandle handle);
    [DllImport("__Internal", EntryPoint = "@{token}set@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern void {token}set(SwiftHandle handle, SwiftHandle list);

    public RealityViewEntityCollection {name} {{
        get {{
            global::UIKit.MainThread.VerifyAccess();
            return new RealityViewEntityCollection({token}({source}));
        }}
        set {{
            global::UIKit.MainThread.VerifyAccess();
            ArgumentNullException.ThrowIfNull(value);
            {token}set({source}, value.Handle);
        }}
    }}
}}''')


def append_entity_path(emitter, rows):
    name = 'Entity.subscript(_:)'
    row = lookup(rows, name, 'subscript')
    if (row['parameters'] != ['BindTarget.EntityPath'] or row['result'] != 'Entity?' or
            row['declaration'].strip() != '@MainActor @preconcurrency subscript(entityPath: BindTarget.EntityPath) -> Entity? { get }'):
        raise ValueError('Unexpected RealityKit entity path declaration')
    entry, = [e for e in emitter.report if e['module'] == 'RealityKit' and e['id'] == row['id']]
    if 'managed' in entry or 'imports' in entry:
        raise ValueError('Duplicate RealityKit entity path binding')
    token = 'vsbentitypath'
    entry.update(status='swift-wrapper', managed='SwiftBindings.RealityKit.Entity.Item',
                 imports={'get': dict(method=token, entryPoint='@' + token + '@')})
    floor = row['introduced'] if row['status'] == 'introduced-later' else None
    emitter.wrappers[len(emitter.swift)] = token, entry, floor
    emitter.swift.append('''@MainActor public func vsbentitypath(_ raw: UnsafeMutableRawPointer,
                                       _ path: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let entity = vsbBorrow(raw, RealityKit.Entity.self).value
    let key = vsbBorrow(path, RealityKit.BindTarget.EntityPath.self).value
    return entity[key].map(vsbRetain)
}''')
    emitter.managed.append('''public sealed partial class Entity {
    [DllImport("__Internal", EntryPoint = "@vsbentitypath@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint vsbentitypath(SwiftHandle entity, SwiftHandle path);

    public Entity? this[BindTargetEntityPath path] {
        /*available:vsbentitypath*/get {
            /*guard:vsbentitypath*/ global::UIKit.MainThread.VerifyAccess();
            ArgumentNullException.ThrowIfNull(path);
            nint result = vsbentitypath(Handle, path.Handle);
            return result == 0 ? null : new Entity(result);
        }
    }
}''')


def append_collections(emitter, rows):
    emitter.managed.append('namespace SwiftBindings.RealityKit {')
    from entity_lists import append_lists
    append_lists(emitter, rows)
    append_entity_path(emitter, rows)
    for typ in (ROOTS, CHILDREN):
        append_subscript(emitter, rows, typ)
    emitter.swift.append('''private func vsbReadRoots<C: RealityViewContentProtocol>(_ content: C) -> C.Entities {
    content.entities
}

private func vsbWriteRoots<C: RealityViewContentProtocol>(_ content: C, _ value: C.Entities) {
    content.entities = value
}''')
    append_content(emitter, rows, False)
    append_content(emitter, rows, True)
    alias = lookup(rows, CHILDREN + '.Iterator', 'typealias')
    if alias['declaration'] != 'typealias Iterator = Entity.ChildCollection.IndexingIterator<Entity.ChildCollection>':
        raise ValueError('Unexpected child iterator type')
    report(emitter, rows, CHILDREN + '.makeIterator()', 'method',
           '@MainActor @preconcurrency func makeIterator() -> Entity.ChildCollection.Iterator',
           'EntityChildCollection.MakeIterator', {'call': 'vsbchilditerator'})
    report(emitter, rows, CHILDREN + '.IndexingIterator.next()', 'method',
           'mutating func next() -> Elements.Element?', 'EntityChildIterator.Next', {'call': 'vsbchildnext'})
    emitter.swift.append('''@MainActor public func vsbchilditerator(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, Entity.ChildCollection.self).value.makeIterator())
}
@MainActor public func vsbchildnext(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbBorrow(raw, Entity.ChildCollection.Iterator.self).value.next().map(vsbRetain)
}''')
    emitter.managed.append('''public sealed partial class EntityChildCollection {
    [DllImport("__Internal", EntryPoint = "@vsbchilditerator@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint vsbchilditerator(SwiftHandle list);
    public EntityChildIterator MakeIterator() {
        global::UIKit.MainThread.VerifyAccess();
        return new EntityChildIterator(vsbchilditerator(Handle));
    }
}

public sealed class EntityChildIterator : IDisposable {
    private readonly SwiftHandle handle;
    internal EntityChildIterator(nint raw) => handle = new SwiftHandle(raw);

    [DllImport("__Internal", EntryPoint = "@vsbchildnext@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint vsbchildnext(SwiftHandle iterator);
    public Entity? Next() {
        global::UIKit.MainThread.VerifyAccess();
        var raw = vsbchildnext(handle);
        return raw == 0 ? null : new Entity(raw);
    }
    public void Dispose() => handle.Dispose();
}
}''')
