"""Expose concrete RealityKit mesh buffer aliases without assuming the layout of MeshBuffer<Element>."""
from emit import managed_name
from reality_collections import report
from reality_events import lookup

ALIASES = {
    'Positions': 'SIMD3<Float>',
    'Normals': 'SIMD3<Float>',
    'Tangents': 'SIMD3<Float>',
    'TextureCoordinates': 'SIMD2<Float>',
    'TriangleIndices': 'UInt32',
    'JointInfluences': 'MeshJointInfluence',
    'UVs': 'SIMD4<Float>',
    'BlendShapeOffsets': 'SIMD3<Float>',
}
CONTAINERS = ('MeshResource.Part', 'MeshDescriptor')
RESERVED = {name + suffix for name in CONTAINERS for suffix in ('.buffers', '.subscript(_:)')}


SEMANTICS = {
    'positions': 'Positions', 'normals': 'Normals', 'tangents': 'Tangents', 'bitangents': 'Tangents',
    'textureCoordinates': 'TextureCoordinates', 'triangleIndices': 'TriangleIndices', 'jointInfluences': 'JointInfluences',
    **{'textureCoordinates' + str(i): 'TextureCoordinates' for i in range(1, 8)},
    **{'uv' + str(i): 'UVs' for i in range(2, 8)},
    'blendShapeOffsets(named:)': 'BlendShapeOffsets',
}
RESERVED.update('MeshBuffers.' + name for name in SEMANTICS)


def add_semantics(emitter, rows):
    emitter.managed.append('public sealed partial class MeshBuffers {')
    for field, alias in SEMANTICS.items():
        method = field.endswith(')')
        name = 'MeshBuffers.' + field
        row = lookup(rows, name, 'type.method' if method else 'type.property')
        result = f'MeshBuffers.Semantic<{ALIASES[alias]}>'
        declaration = (f'static func blendShapeOffsets(named: String) -> {result}' if method
                       else f'static let {field}: {result}')
        if row['declaration'].strip() != declaration or row['status'] not in ('available', 'introduced-later'):
            raise ValueError('Unexpected RealityKit mesh semantic ' + name)
        member = field[0].upper() + field[1:].split('(')[0]
        entry = dict(module='RealityKit', name=name, id=row['id'])
        if row['status'] == 'introduced-later':
            row = dict(row, requires=row['introduced'])
        lowered = dict(row, result='MeshBuffers' + alias + 'Key', swift_result=result)
        emitter.member('RealityKit', 'MeshBuffers', {}, lowered, member, entry)
        emitter.report.append(entry)
    emitter.managed.append('}')
    for alias in ALIASES:
        key = 'MeshBuffers' + alias + 'Key'
        emitter.managed.append(f'''public sealed class {key} : IDisposable {{
    internal SwiftHandle Handle {{ get; }}
    internal {key}(nint retained) => Handle = new SwiftHandle(retained);
    public void Dispose() => Handle.Dispose();
}}''')


def aliases(rows, selection):
    for row in rows:
        if row['kind'] != 'typealias' or row['name'] not in selection or row['path'][0] != 'MeshBuffers':
            continue
        name = row['path'][-1]
        if name not in ALIASES:
            continue
        signature = f'typealias {name} = MeshBuffer<{ALIASES[name]}>'
        if row['declaration'].strip() != signature or row['status'] not in ('available', 'introduced-later'):
            raise ValueError('Unexpected RealityKit mesh buffer alias ' + row['name'])
        yield row


ELEMENTS = {
    **{t: f's:s{len(t)}{t}V' for t in ('Int8', 'UInt8', 'Int16', 'UInt16', 'Int32', 'UInt32')},
    **{f'SIMD{n}<Float>': f's:s5SIMD{n}V' for n in (2, 3, 4)},
    'MeshJointInfluence': 's:17RealityFoundation18MeshJointInfluenceV', 'Float': 's:Sf', 'Double': 's:Sd',
}


def initializer(row):
    # Every overload uses Element in the array signature. Only the two
    # generic constraint sets distinguish one specialization from another.
    generic, extension = row.get('meshGenerics', ({}, {}))
    if extension.get('typeKind') != 'swift.struct' or extension.get('extendedModule') != 'RealityFoundation':
        return
    conditions = extension.get('constraints', [])
    if len(conditions) != 1:
        return
    element = conditions[0]['rhs']
    if element not in ELEMENTS:
        return
    same = ('sameType', 'Element', element, ELEMENTS[element])
    def key(c):
        return c['kind'], c['lhs'], c['rhs'], c.get('rhsPrecise')
    if key(conditions[0]) != same:
        return
    signatures = {
        'init(_ array: [Element])': 'Create',
        'init(elements: [Element], indices: [UInt32])': 'CreateIndexed',
        f'init<S>(_ sequence: S) where S : Sequence, S.Element == {element}': 'CreateFromSequence',
    }
    operation = signatures.get(row['declaration'].strip())
    if not operation:
        return
    params = [('Element', 0, 0)]
    expected = {same}
    if operation == 'CreateFromSequence':
        params.append(('S', 1, 0))
        expected.update({('conformance', 'S', 'Sequence', 's:ST'),
                         ('sameType', 'S.Element', element, ELEMENTS[element])})
    if ([(p['name'], p['depth'], p['index']) for p in generic.get('parameters', [])] == params
            and {key(c) for c in generic.get('constraints', [])} == expected):
        return element, operation


def add_initializers(emitter, rows, types, elements):
    if not elements:
        return
    if len(set(elements)) != len(elements) or set(elements) - ELEMENTS.keys():
        raise ValueError('Unsupported or duplicate MeshBuffer element')
    owners = {}
    for alias in aliases(rows, types):
        element = ALIASES[alias['path'][-1]]
        # Several named aliases share SIMD3<Float>. Count the SDK initializer
        # only on the canonical owner, retaining all other alias helpers.
        # An alias can be newer than the generic specialization. For
        # example, MeshBuffers.UVs requires visionOS 27 but MeshBuffer of
        # SIMD4<Float> can be constructed on earlier systems.
        if alias['status'] == 'available' and (element not in owners or alias['name'] == 'MeshBuffers.Positions'):
            owners[element] = alias
    initializers = {}
    for row in rows:
        if (row['path'][0] != 'MeshBuffer' or len(row['path']) != 2 or row['kind'] != 'init'
                or row['status'] not in ('available', 'introduced-later')):
            continue
        key = initializer(row)
        if not key:
            continue
        if key in initializers:
            raise ValueError('Ambiguous MeshBuffer initializer ' + row['id'])
        initializers[key] = row
    for element in elements:
        native = f'MeshBuffer<{element}>'
        if element in owners:
            info = owners[element]
            owner = info['name']
            emitter.managed.append('public sealed partial class ' + managed_name(owner) + ' {')
        else:
            owner = 'MeshBuffer' + {'SIMD4<Float>': 'Vector4'}.get(element, element)
            info = dict(name=owner, specializedType=native, declaration='')
            emitter.managed.append(f'''public sealed class {owner} : IDisposable {{
    internal SwiftHandle Handle {{ get; }}
    internal {owner}(nint retained) => Handle = new SwiftHandle(retained);
    public void Dispose() => Handle.Dispose();''')
            for prop, typ, decl in [('count', 'Int', 'let count: Int'), ('elements', f'[{element}]', 'var elements: [Element] { get }')]:
                if not any(r['name'] == 'MeshBuffer.' + prop and r['declaration'].strip() == decl and r['status'] == 'available'
                           for r in rows):
                    raise ValueError('Missing mesh buffer accessor ' + prop)
                key = owner + '.' + prop
                method = dict(id=key, path=[owner, prop], kind='property', name=key, parameters=[],
                              declaration=decl, result=typ, generic=False)
                entry = dict(module='RealityKit', name=key, id=key)
                emitter.member('RealityKit', owner, info, method, prop.capitalize(), entry)
                emitter.specializations.append(entry)
        for operation in ('Create', 'CreateIndexed', 'CreateFromSequence'):
            source = initializers.get((element, operation))
            if not source:
                raise ValueError(f'Missing MeshBuffer<{element}>.{operation}')
            args = [f'[{element}]'] + (['[UInt32]'] if operation == 'CreateIndexed' else [])
            lowered = dict(source, parameters=args, generic=False, swift_result=native, meshCreation=operation)
            if source['status'] == 'introduced-later':
                lowered['requires'] = source['introduced']
            entry = dict(module='RealityKit', name=source['name'], id=source['id'], meshElement=element)
            if operation == 'Create' and element in owners:
                # Promote the existing, now precisely identified alias import.
                helper, = [h for h in emitter.specializations if h['id'] == owner + '.init(_:)']
                emitter.specializations.remove(helper)
                # Availability analysis mutates this very object after
                # compilation. Do not copy it and lose the resulting guard.
                helper.update(entry)
                entry = helper
                if source['status'] != 'available':
                    raise ValueError('Review new availability for existing mesh helper ' + owner)
            else:
                emitter.member('RealityKit', owner, info, lowered, operation, entry)
            emitter.report.append(entry)
        emitter.managed.append('}')


def add_values(emitter, rows, types):
    # Concrete helper overloads are not additional symbol graph declarations.
    available = {(r['name'], r['kind'], r['declaration'].strip()) for r in rows if r['status'] == 'available'}
    for row in aliases(rows, types):
        owner = row['name']
        element = ALIASES[row['path'][-1]]
        emitter.managed.append('public sealed partial class ' + managed_name(owner) + ' {')
        for name, kind, signature, result, args, managed in [
            ('init(_:)', 'init', 'init(_ array: [Element])', 'Void', [f'[{element}]'], 'Create'),
            ('count', 'property', 'let count: Int', 'Int', [], 'Count'),
            ('elements', 'property', 'var elements: [Element] { get }', f'[{element}]', [], 'Elements'),
            ('rate', 'property', 'var rate: MeshBuffers.Rate', 'MeshBuffers.Rate', [], 'Rate'),
            ('usingRate(_:)', 'method', 'func usingRate(_ rate: MeshBuffers.Rate) -> MeshBuffer<Element>',
             owner, ['MeshBuffers.Rate'], 'UsingRate')
        ]:
            if ('MeshBuffer.' + name, kind, signature) not in available:
                raise ValueError('Missing RealityKit mesh operation ' + name)
            key = owner + '.' + name
            method = dict(id=key, path=[*row['path'], name], kind=kind, name=key, parameters=args,
                          declaration=signature, result=result, generic=False)
            if row['status'] == 'introduced-later':
                method['requires'] = row['introduced']
            entry = dict(module='RealityKit', name=key, id=key)
            emitter.member('RealityKit', owner, row, method, managed, entry)
            emitter.specializations.append(entry)
        emitter.managed.append('}')


def append_buffers(emitter, rows, types, elements=()):
    emitter.managed.append('namespace SwiftBindings.RealityKit {')
    add_values(emitter, rows, types)
    add_initializers(emitter, rows, types, elements)
    add_semantics(emitter, rows)
    add_map(emitter)
    for index, owner in enumerate(CONTAINERS):
        add_container(emitter, rows, owner, 'vsbmesh' + str(index))
    append_protocol(emitter, rows)
    emitter.managed.append('}')


def add_container(emitter, rows, owner, prefix):
    alias = managed_name(owner)
    emitter.managed.append('public sealed partial class ' + alias + ' : MeshBufferContainer {\n'
                           '    internal override SwiftHandle MeshHandle => Handle;')
    report(emitter, rows, owner + '.buffers', 'property',
           'var buffers: [MeshBuffers.Identifier : AnyMeshBuffer] { get }', alias + '.Buffers',
           {'get': prefix + 'buffers'})
    emitter.swift.append(f'''public func {prefix}buffers(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {{
    vsbRetain(vsbBorrow(raw, RealityKit.{owner}.self).value.buffers)
}}''')
    emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{prefix}buffers@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {prefix}buffers(SwiftHandle raw);
    public override MeshBufferMap Buffers => new({prefix}buffers(Handle));''')
    # One generic subscript declaration, with every built-in semantic exposed
    # through a type-safe indexer. Do not count each specialization separately.
    links = {}
    for name, element in ALIASES.items():
        managed = 'MeshBuffers' + name
        key = managed + 'Key'
        element = 'RealityKit.MeshJointInfluence' if element == 'MeshJointInfluence' else element
        semantic = f'RealityKit.MeshBuffers.Semantic<{element}>'
        getter, setter = prefix + 'get' + name.lower(), prefix + 'set' + name.lower()
        links['get' + name], links['set' + name] = getter, setter
        emitter.swift.append(f'''public func {getter}(_ raw: UnsafeMutableRawPointer, _ key: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {{
    let semantic = vsbBorrow(key, {semantic}.self).value
    return vsbBorrow(raw, RealityKit.{owner}.self).value[semantic].map {{ vsbRetain($0) }}
}}
public func {setter}(_ raw: UnsafeMutableRawPointer, _ key: UnsafeMutableRawPointer, _ value: UnsafeMutableRawPointer?) {{
    let semantic = vsbBorrow(key, {semantic}.self).value
    let buffer = value.map {{ vsbBorrow($0, RealityKit.MeshBuffer<{element}>.self).value }}
    vsbBorrow(raw, RealityKit.{owner}.self).value[semantic] = buffer
}}''')
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{getter}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {getter}(SwiftHandle raw, SwiftHandle key);
    [DllImport("__Internal", EntryPoint = "@{setter}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern void {setter}(SwiftHandle raw, SwiftHandle key, SwiftHandle input);
    public override {managed}? this[{key} key]
    {{
        get
        {{
            ArgumentNullException.ThrowIfNull(key);
            var value = {getter}(Handle, key.Handle);
            return value == 0 ? null : new {managed}(value);
        }}
        set
        {{
            ArgumentNullException.ThrowIfNull(key);
            {setter}(Handle, key.Handle, value?.Handle ?? SwiftHandle.Nil);
        }}
    }}''')
    report(emitter, rows, owner + '.subscript(_:)', 'subscript',
           'subscript<S>(semantic: S) -> MeshBuffer<S.Element>? where S : MeshBufferSemantic { get set }',
           alias + '.Item', links)
    emitter.managed.append('}')


def add_map(emitter):
    emitter.swift.append('''private typealias VSBMeshMap = [RealityKit.MeshBuffers.Identifier: RealityKit.AnyMeshBuffer]
public func vsbmeshkeys(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbPackArray(Array(vsbBorrow(raw, VSBMeshMap.self).value.keys))
}
public func vsbmeshlookup(_ raw: UnsafeMutableRawPointer, _ id: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let key = vsbBorrow(id, RealityKit.MeshBuffers.Identifier.self).value
    return vsbBorrow(raw, VSBMeshMap.self).value[key].map { vsbRetain($0) }
}''')
    emitter.managed.append('''public sealed class MeshBufferMap : IDisposable {
    private readonly SwiftHandle handle;
    internal MeshBufferMap(nint retained) => handle = new SwiftHandle(retained);
    public void Dispose() => handle.Dispose();

    [DllImport("__Internal", EntryPoint = "@vsbmeshkeys@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint KeysOf(SwiftHandle raw);

    [DllImport("__Internal", EntryPoint = "@vsbmeshlookup@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint Lookup(SwiftHandle raw, SwiftHandle id);

    public MeshBuffersIdentifier[] Keys => SwiftHandle.Unpack(KeysOf(handle), static key => new MeshBuffersIdentifier(key));
    public AnyMeshBuffer? this[MeshBuffersIdentifier id]
    {
        get
        {
            ArgumentNullException.ThrowIfNull(id);
            var value = Lookup(handle, id.Handle);
            return value == 0 ? null : new AnyMeshBuffer(value);
        }
    }
}''')


# Both existing value wrappers own a VSBStorage<Element>. Open the Swift
# existential for each operation and write the concrete value back into that
# same box, so replacing an optional buffer also updates the concrete view.
MESH_STORE = '''private protocol VSBMeshStore: AnyObject {
    var mesh: any RealityKit.MeshBufferContainer { get set }
}
extension VSBStorage: VSBMeshStore where Element: RealityKit.MeshBufferContainer {
    var mesh: any RealityKit.MeshBufferContainer {
        get { value }
        set { value = newValue as! Element }
    }
}
private func vsbMeshStore(_ raw: UnsafeMutableRawPointer) -> any VSBMeshStore {
    Unmanaged<AnyObject>.fromOpaque(raw).takeUnretainedValue() as! any VSBMeshStore
}'''

EXTENSIONS = {name: alias for name, alias in SEMANTICS.items()
              if alias not in ('TriangleIndices', 'JointInfluences', 'BlendShapeOffsets')}
EXTENSIONS.update({'blendShapeNames': None, 'blendShapeOffsets(named:)': None,
                   'setBlendShapeOffsets(named:buffer:)': None})
RESERVED.update('MeshBufferContainer.' + k for k in [*EXTENSIONS, 'buffers', 'subscript(_:)'])


def mesh_member(emitter, rows, field, kind, declaration, managed, symbols):
    name = 'MeshBufferContainer.' + field
    row = lookup(rows, name, kind)
    if row['declaration'].strip() != declaration:
        raise ValueError('Review changed RealityKit declaration for ' + name)
    record = dict(module='RealityKit', name=name, id=row['id'],
                  managed='SwiftBindings.RealityKit.MeshBufferContainer.' + managed)
    if not symbols:
        for owner in CONTAINERS:
            concrete = lookup(rows, owner + '.' + field, kind)
            target = 'SwiftBindings.RealityKit.' + managed_name(owner) + '.' + managed
            matches = [r for r in emitter.report if r['module'] == 'RealityKit' and r['id'] == concrete['id']
                       and r.get('managed') == target and r['status'] == 'swift-wrapper']
            links = {'get'} if field == 'buffers' else {role + key for role in ('get', 'set') for key in ALIASES}
            if len(matches) != 1 or set(matches[0].get('imports', {})) != links:
                raise ValueError('Missing concrete mesh requirement ' + target)
        emitter.report.append(dict(record, status='adapter'))
        return
    record.update(status='swift-wrapper', imports={})
    emitter.report.append(record)
    floor = row['introduced'] if row['status'] == 'introduced-later' else None
    for role, token, signature, body, abi in symbols:
        record['imports'][role] = dict(method=token, entryPoint='@' + token + '@')
        emitter.wrappers[len(emitter.swift)] = token, record, floor
        emitter.swift.append(f'public func {token}(_ raw: UnsafeMutableRawPointer{signature} {{\n    {body}\n}}')
        result = 'void' if token.startswith('vsbmeshset') else 'nint'
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {result} {token}(SwiftHandle storage{abi});''')


def append_protocol(emitter, rows):
    emitter.swift.append(MESH_STORE)
    emitter.managed.append('''public abstract class MeshBufferContainer {
    private protected MeshBufferContainer() { }
    internal abstract SwiftHandle MeshHandle { get; }
    public abstract MeshBufferMap Buffers { get; }''')
    mesh_member(emitter, rows, 'buffers', 'property', 'var buffers: [MeshBuffers.Identifier : AnyMeshBuffer] { get }',
                'Buffers', [])
    mesh_member(emitter, rows, 'subscript(_:)', 'subscript',
                'subscript<S>(semantic: S) -> MeshBuffer<S.Element>? where S : MeshBufferSemantic { get set }', 'Item', [])
    for alias in ALIASES:
        emitter.managed.append(f'    public abstract MeshBuffers{alias}? this[MeshBuffers{alias}Key key] {{ get; set; }}')
    for name, alias in EXTENSIONS.items():
        if not alias:
            continue
        optional = name != 'positions'
        suffix = '?' if optional else ''
        managed = name[0].upper() + name[1:]
        get, put = 'vsbmeshget' + name.lower(), 'vsbmeshset' + name.lower()
        field = 'vsbMeshStore(raw).mesh.' + name
        source = 'vsbBorrow($0, RealityKit.MeshBuffers.' + alias + '.self).value'
        read = f'{field}.map {{ vsbRetain($0) }}' if optional else f'vsbRetain({field})'
        value = 'value.map { ' + source + ' }' if optional else source.replace('$0', 'value')
        declaration = 'var ' + name + ': MeshBuffers.' + alias + suffix + ' { get set }'
        mesh_member(emitter, rows, name, 'property', declaration, managed, [
            ('get', get, ') -> UnsafeMutableRawPointer' + suffix, read, ''),
            ('set', put, ', _ value: UnsafeMutableRawPointer' + suffix + ')', field + ' = ' + value, ', SwiftHandle input')])
        check = '' if optional else 'ArgumentNullException.ThrowIfNull(value); '
        arg = 'value?.Handle ?? SwiftHandle.Nil' if optional else 'value.Handle'
        empty = 'result == 0 ? null : ' if optional else ''
        emitter.managed.append(f'''    /*available:{get}*/public MeshBuffers{alias}{suffix} {managed} {{
        get {{ /*guard:{get}*/var result = {get}(MeshHandle); return {empty}new MeshBuffers{alias}(result); }}
        set {{ /*guard:{put}*/{check}{put}(MeshHandle, {arg}); }}
    }}''')
    mesh_member(emitter, rows, 'blendShapeNames', 'property', 'var blendShapeNames: [String] { get }', 'BlendShapeNames',
                [('get', 'vsbmeshshapes', ') -> UnsafeMutableRawPointer', 'vsbRetain(vsbMeshStore(raw).mesh.blendShapeNames)', '')])
    native = ', _ bytes: UnsafeRawPointer, _ length: Int'
    abi = ', [In] byte[] bytes, nint length'
    mesh_member(emitter, rows, 'blendShapeOffsets(named:)', 'method',
                'func blendShapeOffsets(named: String) -> MeshBuffers.BlendShapeOffsets?', 'BlendShapeOffsets',
                [('call', 'vsbmeshshape', native + ') -> UnsafeMutableRawPointer?',
                  'vsbMeshStore(raw).mesh.blendShapeOffsets(named: vsbString(bytes, length)).map { vsbRetain($0) }', abi)])
    mesh_member(emitter, rows, 'setBlendShapeOffsets(named:buffer:)', 'method',
                'mutating func setBlendShapeOffsets(named: String, buffer: MeshBuffers.BlendShapeOffsets?)',
                'SetBlendShapeOffsets', [('call', 'vsbmeshsetshape', native + ', _ value: UnsafeMutableRawPointer?)',
                'let input = value.map { vsbBorrow($0, RealityKit.MeshBuffers.BlendShapeOffsets.self).value }\n'
                '    vsbMeshStore(raw).mesh.setBlendShapeOffsets(named: vsbString(bytes, length), buffer: input)',
                abi + ', SwiftHandle input')])
    emitter.managed.append('''    /*available:vsbmeshshapes*/public string[] BlendShapeNames {
        get { /*guard:vsbmeshshapes*/return global::SwiftBindings.SwiftUI.StringLabels.Read(vsbmeshshapes(MeshHandle)); }
    }
    /*available:vsbmeshshape*/public MeshBuffersBlendShapeOffsets? BlendShapeOffsets(string name) {
        /*guard:vsbmeshshape*/var bytes = Encoding.UTF8.GetBytes(name);
        var result = vsbmeshshape(MeshHandle, bytes, bytes.Length);
        return result == 0 ? null : new MeshBuffersBlendShapeOffsets(result);
    }
    /*available:vsbmeshsetshape*/public void SetBlendShapeOffsets(string name, MeshBuffersBlendShapeOffsets? buffer) {
        /*guard:vsbmeshsetshape*/var bytes = Encoding.UTF8.GetBytes(name);
        vsbmeshsetshape(MeshHandle, bytes, bytes.Length, buffer?.Handle ?? SwiftHandle.Nil);
    }
}''')


def verify_mesh_protocol(functions, linked, rows):
    for row in rows:
        if (row['module'] != 'RealityKit' or row['status'] != 'swift-wrapper'
                or not row['name'].startswith('MeshBufferContainer.')):
            continue
        for role, link in row['imports'].items():
            entry = link['entryPoint']
            target = '$s' + row['id'].removeprefix('s:')
            if role != 'call':
                if not target.endswith('vp'):
                    raise ValueError('Expected mesh protocol property ' + target)
                target = target[:-1] + {'get': 'g', 'set': 's'}[role]
            if entry not in linked or functions.get(entry, '').count('function_ref @' + target + ' ') != 1:
                raise ValueError('Missing protocol extension call ' + entry + ' -> ' + target)
