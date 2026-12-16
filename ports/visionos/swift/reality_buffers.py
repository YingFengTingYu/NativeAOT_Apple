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


def append_buffers(emitter, rows, types):
    emitter.managed.append('namespace SwiftBindings.RealityKit {')
    add_values(emitter, rows, types)
    add_semantics(emitter, rows)
    add_map(emitter)
    for index, owner in enumerate(CONTAINERS):
        add_container(emitter, rows, owner, 'vsbmesh' + str(index))
    emitter.managed.append('}')


def add_container(emitter, rows, owner, prefix):
    alias = managed_name(owner)
    emitter.managed.append('public sealed partial class ' + alias + ' {')
    report(emitter, rows, owner + '.buffers', 'property',
           'var buffers: [MeshBuffers.Identifier : AnyMeshBuffer] { get }', alias + '.Buffers',
           {'get': prefix + 'buffers'})
    emitter.swift.append(f'''public func {prefix}buffers(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {{
    vsbRetain(vsbBorrow(raw, RealityKit.{owner}.self).value.buffers)
}}''')
    emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{prefix}buffers@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {prefix}buffers(SwiftHandle raw);
    public MeshBufferMap Buffers => new({prefix}buffers(Handle));''')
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
    public {managed}? this[{key} key]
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
