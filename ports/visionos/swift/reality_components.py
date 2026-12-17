"""Generate one set of managed component types for every supported visionOS target."""
import re

from emit import HERE, managed_name
from symbols import Target, TARGETS
from typed_components import ACTOR, ANIMATED, append_typed


def component_types(rows):
    return {row['name'] for row in rows if row.get('component') and not row['generic']
            and row['kind'] in ('struct', 'enum', 'class') and row['status'] in ('available', 'introduced-later')}


def event_components(required, components):
    if not set(required) <= components:
        raise ValueError('Missing required RealityKit event component conformance')
    return required + sorted(components.difference(required))


def shared_ids(graphs):
    # Do not compare display names. A hardware-only overload may share a
    # spelling with an overload that exists on the simulator.
    return set.intersection(*({r['id'] for r in graph if r['status'] in ('available', 'introduced-later')}
                              for graph in graphs))


def common_surface(target, rows, spec):
    # Keep hardware-only declarations in the per-target inventory. The
    # caller dispatches explicit guarded adapters before common generation.
    graphs = [rows]
    for rid in TARGETS:
        if rid == target.rid:
            continue
        peer = Target(rid, target.minimum)
        other = peer.inspect(spec['module'])
        for extra in spec.get('index', []):
            other.extend(peer.inspect(extra, extensions=True))
        graphs.append(other)
    return set.intersection(*(component_types(graph) for graph in graphs)), shared_ids(graphs)


# The graph may contain several generic subscripts and several variants of set.
# Match the full declaration, then require SIL evidence for that same overload.
MEMBERS = [
    ('set(_:)', ACTOR + 'func set<T>(_ component: T) where T : ' + ANIMATED,
     'SetAnimated', {'call': ('setanimated', 'byte', 2)}),
    ('has(_:)', ACTOR + 'func has(_ componentType: any Component.Type) -> Bool',
     'Has', {'call': ('has', 'byte', 2)}),
    ('remove(_:)', ACTOR + 'func remove(_ componentType: any Component.Type)',
     'Remove', {'call': ('remove', 'void', 2)}),
    ('set(_:)', ACTOR + 'func set<T>(_ component: T) where T : Component',
     'Set', {'call': ('set', 'void', 2)}),
    ('set(_:)', ACTOR + 'func set(_ components: [any Component])',
     'Set', {'call': ('setlist', 'void', 2)}),
    ('subscript(_:)', ACTOR + 'subscript(componentType: any Component.Type) -> (any Component)? { get set }',
     'Item', {'get': ('get', 'nint', 2), 'set': ('put', 'byte', 3)}),
    ('subscript(_:)', ACTOR + 'subscript(position: Entity.ComponentSet.Index) -> any Component { get }',
     'Item', {'get': ('at', 'nint', 2)}),
    ('formIndex(after:)', ACTOR + 'func formIndex(after i: inout Entity.ComponentSet.Index)',
     'FormIndexAfter', {'call': ('advance', 'byte', 2)}),
    ('Indices.formIndex(after:)', 'func formIndex(after i: inout Entity.ComponentSet.Indices.Index)',
     'FormIndexAfter', {'call': ('indexadvance', 'byte', 2)}),
    ('Indices.subscript(_:)', 'subscript(position: Entity.ComponentSet.Indices.Index) -> Entity.ComponentSet.Indices.Index { get }',
     'Item', {'get': ('indexat', 'nint', 2)}),
    ('Indices.subscript(_:)', 'subscript(bounds: Range<Entity.ComponentSet.Indices.Index>) -> Entity.ComponentSet.Indices { get }',
     'Slice', {'call': ('slice', 'nint', 3)}),
    ('Iterator.next()', 'mutating func next() -> (any Component)?',
     'Next', {'call': ('next', 'nint', 1)}),
]


def component_member(rows, suffix, signature, owner='Entity.ComponentSet'):
    name = owner + '.' + suffix
    matches = [r for r in rows if r['name'] == name and r['declaration'].strip() == signature
               and r['status'] in ('available', 'introduced-later')]
    if len(matches) != 1:
        raise ValueError('Missing or ambiguous RealityKit component declaration ' + signature)
    return matches[0]


def append_components(emitter, rows, components):
    source = (HERE / 'adapters/Components.swift').read_text()
    header, *wrappers = re.split(r'(?=^@MainActor public func vsbcomp(?!onent))', source, flags=re.M)
    native = {chunk.split('(')[0].split()[-1]: chunk.rstrip() for chunk in wrappers}
    emitter.swift.append(header)
    emitter.managed.append((HERE / 'adapters/Components.cs.in').read_text())
    emitter.managed.append('namespace SwiftBindings.RealityKit {')
    for typ in sorted(components):
        alias = managed_name(typ)
        emitter.managed.append(f'''public sealed partial class {alias} : IComponent<{alias}> {{
    SwiftHandle IComponent.ComponentHandle => Handle;
    static ComponentType IComponent<{alias}>.TypeToken => ComponentType.{alias};
    static {alias} IComponent<{alias}>.FromRetained(nint value) => new {alias}(value);
}}''')
    entries = {row['id']: row for row in emitter.report if row['module'] == 'RealityKit'}
    for suffix, declaration, member, imports in MEMBERS:
        row = component_member(rows, suffix, declaration)
        owner = managed_name(row['name'].rpartition('.')[0])
        entry = entries[row['id']]
        if 'managed' in entry or 'imports' in entry:
            raise ValueError('Duplicate component projection ' + row['name'])
        entry.update(status='swift-wrapper', managed=f'SwiftBindings.RealityKit.{owner}.{member}', imports={})
        floor = row['introduced'] if row['status'] == 'introduced-later' else None
        for role, (path, result, count) in imports.items():
            token = 'vsbcomp' + path
            entry['imports'][role] = dict(method=token, entryPoint='@' + token + '@')
            emitter.wrappers[len(emitter.swift)] = token, entry, floor
            emitter.swift.append(native.pop(token))
            params = ', '.join(f'SwiftHandle arg{i}' for i in range(count))
            emitter.managed.append(f'''public sealed partial class {owner} {{
    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {result} {token}({params});
}}''')
    append_typed(emitter, rows, entries)
    if native:
        raise ValueError('Unmapped component wrappers ' + str(sorted(native)))
    emitter.managed.append('}')
