"""Checked RealityKit collection projections, derived from the public associated types."""
import re
from emit import managed_name

OWNERS = {
    'IKRig.ConstraintsCollection': 'IKRig.Constraint',
    'IKRig.JointCollection': 'IKRig.Joint',
    'IKComponent.SolverCollection': 'IKComponent.Solver',
    'IKComponent.JointCollection': 'IKComponent.Joint',
    'IKComponent.ConstraintCollection': 'IKComponent.Constraint',
}
RESERVED = {owner + '.' + member for owner in OWNERS for member in ('subscript(_:)', 'index(after:)')}


def identifier(element):
    return element + '.ID' if element.endswith('.Solver') else 'IKRig.' + element.split('.')[1] + '.ID'


def signatures(owner):
    yield 'Next', 'index(after:)', f'func index(after: {owner}.Index) -> {owner}.Index'
    for kind, typ in [('position', owner + '.Index'), ('id', owner + '.Element.ID'), ('name', 'String')]:
        if kind == 'name' and owner.endswith('.SolverCollection'):
            continue
        optional = '' if kind == 'position' else '?'
        yield kind, 'subscript(_:)', f'subscript({kind}: {typ}) -> {owner}.Element{optional} {{ get set }}'


def find(rows, name, signature):
    matches = [row for row in rows if row['name'] == name and row['declaration'].strip() == signature
               and row['status'] in ('available', 'introduced-later')]
    if len(matches) != 1:
        raise ValueError('Unexpected RealityKit declaration ' + name + ' ' + signature)
    return matches[0]


def lower(rows):
    # Resolve Element.ID via the public Element and ID aliases, never by
    # assuming that two opaque handles have a compatible representation.
    aliases = {}
    for owner, element in OWNERS.items():
        find(rows, owner + '.Index', 'typealias Index = Int')
        find(rows, owner + '.Element', 'typealias Element = ' + element)
        target = identifier(element)
        if target != element + '.ID':
            find(rows, element + '.ID', 'typealias ID = ' + target)
        aliases[owner + '.Index'] = 'Int'
        aliases[owner + '.Element.ID'] = target
        aliases['[' + owner + '.Element]'] = '[' + element + ']'
    result = []
    for row in rows:
        name, _, member = row['name'].rpartition('.')
        if name in OWNERS and member in ('startIndex', 'endIndex', 'contains(_:)', 'init(_:)'):
            row = dict(row, parameters=[aliases.get(p, p) for p in row['parameters']],
                       result=aliases.get(row['result'], row['result']))
        result.append(row)
    return result


def native(token, result, parameters):
    return f'''    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {result} {token}(SwiftHandle me, {parameters});'''


def project(emitter, owner, element, row, kind):
    alias, value = managed_name(owner), managed_name(element)
    stem = 'vsbik' + alias + kind
    swift = 'RealityKit.' + owner
    def register(member, **functions):
        imports = {role: dict(method=stem + role, entryPoint='@' + stem + role + '@') for role in functions}
        entry = dict(module='RealityKit', name=row['name'], id=row['id'], status='swift-wrapper',
                     managed='SwiftBindings.RealityKit.' + alias + '.' + member, imports=imports)
        emitter.report.append(entry)
        floor = row['introduced'] if row['status'] == 'introduced-later' else None
        for role, text in functions.items():
            emitter.wrappers[len(emitter.swift)] = (stem + role, entry, floor)
            emitter.swift.append(text)

    pointer = 'UnsafeMutableRawPointer'
    if kind == 'Next':
        token = stem + 'call'
        register('IndexAfter', call=f'''public func {token}(_ raw: {pointer}, _ position: Int) -> Int {{
    let list = vsbBorrow(raw, {swift}.self).value
    guard list.indices.contains(position) else {{ return -1 }}
    return list.index(after: position)
}}''')
        emitter.managed.append(native(token, 'nint', 'nint position') + f'''
    /*available:{token}*/public nint IndexAfter(nint position) {{
        /*guard:{token}*/ var result = {token}(Handle, position);
        return result >= 0 ? result : throw new ArgumentOutOfRangeException(nameof(position));
    }}''')
        return

    checked = kind == 'position'
    if checked:
        parameter, abi, key, argument = 'nint position', 'nint position', '_ position: Int', 'position'
        before, index = '', 'position'
    elif kind == 'name':
        parameter, abi, key, argument = ('string name', 'byte[] bytes, nint length',
                                        '_ bytes: UnsafeRawPointer?, _ length: Int', 'bytes, bytes.Length')
        before = 'ArgumentNullException.ThrowIfNull(name); var bytes = Encoding.UTF8.GetBytes(name);'
        index = 'vsbString(bytes, length)'
    else:
        typ = identifier(element)
        parameter, abi, key, argument = managed_name(typ) + ' id', 'SwiftHandle id', '_ id: ' + pointer, 'id.Handle'
        before, index = 'ArgumentNullException.ThrowIfNull(id);', f'vsbBorrow(id, RealityKit.{typ}.self).value'
    read, write = stem + 'get', stem + 'set'
    getter = f'vsbRetain(list[{index}])' if checked else f'list[{index}].map(vsbRetain)'
    check = 'guard list.indices.contains(position) else { return nil }' if checked else ''
    validate = 'guard box.value.indices.contains(position), let item else { return 0 }' if checked else ''
    assign = f'vsbBorrow(item, RealityKit.{element}.self).value' if checked else (
        f'item.map {{ vsbBorrow($0, RealityKit.{element}.self).value }}')
    register('Item', get=f'''public func {read}(_ raw: {pointer}, {key}) -> {pointer}? {{
    let list = vsbBorrow(raw, {swift}.self).value
    {check}
    return {getter}
}}''', set=f'''public func {write}(_ raw: {pointer}, {key}, _ item: {pointer}?) -> UInt8 {{
    let box = vsbBorrow(raw, {swift}.self)
    {validate}
    box.value[{index}] = {assign}
    return 1
}}''')
    emitter.managed.append(native(read, 'nint', abi))
    emitter.managed.append(native(write, 'byte', abi + ', SwiftHandle item'))
    suffix = '' if checked else '?'
    missing = 'throw new ArgumentOutOfRangeException(nameof(position))' if checked else 'null'
    validate = 'ArgumentNullException.ThrowIfNull(value);' if checked else ''
    item = 'value.Handle' if checked else 'value?.Handle ?? SwiftHandle.Nil'
    emitter.managed.append(f'''    /*available:{read}*/public {value}{suffix} this[{parameter}] {{
        get {{
            /*guard:{read}*/ {before}
            var result = {read}(Handle, {argument});
            return result != 0 ? new {value}(result) : {missing};
        }}
        set {{
            /*guard:{write}*/ {before} {validate}
            if ({write}(Handle, {argument}, {item}) == 0)
                throw new ArgumentOutOfRangeException("{kind}");
        }}
    }}''')


def append(emitter, rows):
    emitter.managed.append('namespace SwiftBindings.RealityKit {')
    for owner, element in OWNERS.items():
        emitter.managed.append('public sealed partial class ' + managed_name(owner) + ' {')
        for kind, member, signature in signatures(owner):
            project(emitter, owner, element, find(rows, owner + '.' + member, signature), kind)
        emitter.managed.append('}')
    append_update(emitter, rows)
    emitter.managed.append('}')


UPDATE = 'IKRig.JointCollection.forEach(descendantOf:inclusive:update:)'
RESERVED.add(UPDATE)


def append_update(emitter, rows):
    row = find(rows, UPDATE, 'mutating func forEach(descendantOf rootJointName: String, inclusive: Bool = false, '
               'update: (inout IKRig.JointCollection.Element) -> Void)')
    entry = dict(module='RealityKit', name=UPDATE, id=row['id'], status='swift-wrapper',
                 managed='SwiftBindings.RealityKit.IKRigJointCollection.ForEachDescendant',
                 imports={'call': dict(method='vsbikupdate', entryPoint='@vsbikupdate@')})
    emitter.report.append(entry)
    floor = row['introduced'] if row['status'] == 'introduced-later' else None
    emitter.wrappers[len(emitter.swift)] = ('vsbikupdate', entry, floor)
    # Do not hold an exclusive access to the original storage during a managed
    # callback. Only write the updated collection back after every visit succeeds.
    emitter.swift.append('''public func vsbikupdate(_ raw: UnsafeMutableRawPointer,
    _ bytes: UnsafeRawPointer?, _ length: Int, _ inclusive: UInt8, _ context: UnsafeMutableRawPointer,
    _ visit: @convention(c) (UnsafeMutableRawPointer, UnsafeMutableRawPointer) -> UInt8) {
    let box = vsbBorrow(raw, RealityKit.IKRig.JointCollection.self)
    var snapshot = box.value
    var failed = false
    snapshot.forEach(descendantOf: vsbString(bytes, length), inclusive: inclusive != 0) { value in
        if failed { return }
        let joint = VSBStorage(value)
        failed = visit(context, Unmanaged.passRetained(joint).toOpaque()) == 0
        if !failed { value = joint.value }
    }
    if !failed { box.value = snapshot }
}''')
    emitter.managed.append('''public sealed partial class IKRigJointCollection {
    private sealed class JointUpdate(Action<IKRigJoint> update) {
        internal readonly Action<IKRigJoint> Update = update;
        internal global::System.Runtime.ExceptionServices.ExceptionDispatchInfo? Failure;
    }

    [DllImport("__Internal", EntryPoint = "@vsbikupdate@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern unsafe void vsbikupdate(SwiftHandle handle, byte[] name, nint length, byte inclusive,
        nint context, delegate* unmanaged<nint, nint, byte> visit);

    [UnmanagedCallersOnly]
    private static byte VisitJoint(nint context, nint raw) {
        var state = (JointUpdate)GCHandle.FromIntPtr(context).Target!;
        try {
            using var joint = new IKRigJoint(raw);
            state.Update(joint);
            return 1;
        } catch (Exception error) {
            state.Failure = global::System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(error);
            return 0;
        }
    }

    /// <summary>Update each borrowed joint during the callback. Exceptions discard the edits.</summary>
    /*available:vsbikupdate*/public unsafe void ForEachDescendant(string root, Action<IKRigJoint> update, bool inclusive = false) {
        /*guard:vsbikupdate*/ ArgumentNullException.ThrowIfNull(update);
        var name = Encoding.UTF8.GetBytes(root);
        var state = new JointUpdate(update);
        var context = GCHandle.Alloc(state);
        try { vsbikupdate(Handle, name, name.Length, (byte)(inclusive ? 1 : 0), GCHandle.ToIntPtr(context), &VisitJoint); }
        finally { context.Free(); }
        state.Failure?.Throw();
    }
}''')


def roles(name):
    owner, _, member = name.rpartition('.')
    if owner not in OWNERS:
        return
    if member == 'subscript(_:)':
        return {'get', 'set'}
    if member in ('startIndex', 'endIndex'):
        return {'get'}
    if member in ('contains(_:)', 'index(after:)', 'init(_:)') or name == UPDATE:
        return {'call'}


def dispatch(symbol, role):
    if not symbol.startswith('s:'):
        raise ValueError('Invalid IK symbol ' + symbol)
    native = '$s' + symbol[2:]
    if role == 'call' and native.endswith('F'):
        return native
    if role == 'call' and native.endswith('fc'):
        return native[:-1] + 'C'
    if role in ('get', 'set') and native.endswith('p'):
        return native[:-1] + role[0]
    raise ValueError('Invalid IK accessor ' + symbol)


def audit(functions, linked, rows):
    result = {}
    for row in rows:
        if row['module'] != 'RealityKit' or not roles(row['name']) or row['status'] != 'swift-wrapper':
            continue
        key = row['module'] + ':' + row['id']
        calls = {}
        for role, link in row['imports'].items():
            entry = link['entryPoint']
            expected = dispatch(row['id'], role)
            refs = re.findall(r' = function_ref @(\S+) : ', functions.get(entry, ''))
            if entry not in linked or refs.count(expected) != 1:
                raise ValueError(f'Unexpected IK {role} for {key}: {refs}')
            calls[role] = dict(entryPoint=entry, target=expected)
        result[key] = dict(ikCalls=calls)
    return result


def verify(records, declarations):
    for key, row in records.items():
        expected = roles(row['name'])
        if not key.startswith('RealityKit:') or not expected:
            continue
        calls, links = declarations[key].get('ikCalls', {}), row['imports']
        if row['status'] != 'swift-wrapper' or expected != calls.keys() or expected != links.keys():
            raise ValueError('Incomplete IK accessor evidence ' + key)
        for role in expected:
            if calls[role] != dict(entryPoint=links[role]['entryPoint'], target=dispatch(key.split(':', 1)[1], role)):
                raise ValueError('Incorrect IK target ' + key)
