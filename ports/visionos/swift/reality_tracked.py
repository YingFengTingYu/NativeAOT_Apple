"""Keep one C# API while recording only the SDK that actually provides a constructor."""
from reality_templates import append_members
from symbols import MINIMUM, TARGETS, Target, identifier

ID = 's:17RealityFoundation12AnchorEntityC0A3KitEyAC5ARKit0C0_pcfc'
KEY = 'RealityKit:' + ID
NAME = 'AnchorEntity.init(_:)'
MANAGED = 'SwiftBindings.RealityKit.AnchorEntity.CreateTracked'
MEMBERS = {
    NAME: ('init', '@MainActor @preconcurrency convenience init(_ anchor: any Anchor)',
           'AnchorEntity.CreateTracked', {'call': 'vsbtrackedanchor'}),
}


def anchor_contract(emitter, rows, types):
    anchors = sorted({row['name'] for row in rows if row.get('arkit_anchor') and
                      row['kind'] in ('struct', 'class') and row['status'] in ('available', 'introduced-later')})
    if 'WorldAnchor' not in anchors or not set(anchors).issubset(types):
        raise ValueError('Review ARKit Anchor conformances and platform type selection')
    members = ['namespace SwiftBindings.ARKit {',
               'public partial interface IAnchor : IDisposable { internal SwiftHandle AnchorHandle { get; } }']
    for name in anchors:
        members.append(f'public sealed partial class {identifier(name)} : IAnchor {{ '
                       'SwiftHandle IAnchor.AnchorHandle => Handle; }')
    emitter.managed.append('\n'.join([*members, '}']))


def append(emitter, rows, target):
    matches = [row for row in rows if row['id'] == ID]
    device = target.sdk == 'xros'
    if device != bool(matches):
        raise ValueError('Review the SDK targets providing the tracked anchor initializer')
    if not device:
        # Obtain the actual availability on the device SDK. The simulator
        # only exports a compatibility guard for the shared managed assembly.
        rid, = [key for key, (sdk, _) in TARGETS.items() if sdk == 'xros']
        source = Target(rid, target.minimum)
        if source.sdk_version != target.sdk_version:
            raise ValueError('Mismatched visionOS SDK versions')
        matches = [row for row in source.inspect('RealityKit', extensions=True) if row['id'] == ID]
    append_members(emitter, matches, 'TrackedAnchors', MEMBERS)
    if not device:
        guard = emitter.report.pop()
        guard['targetGuardFor'] = KEY
        emitter.specializations.append(guard)


def shared(mappings, rid):
    # This exception is scoped to one exact ID. Losing it on device or
    # counting the simulator guard as a mapping both fail the check.
    common = dict(mappings)
    if TARGETS[rid][0] == 'xros':
        if common.pop(KEY, None) != MANAGED:
            raise ValueError('Missing device ARKit anchor initializer')
    elif KEY in common:
        raise ValueError('Unexpected simulator ARKit anchor initializer')
    return common


# AnchorUpdate<T> itself is delivered only through a provider sequence.
# Its frozen nested Event can be constructed without a session. Keep the
# concrete generic argument visible rather than casting between Swift enums.
EVENT = 'AnchorUpdate.Event'
EVENT_BOX = 'WorldAnchorUpdateEvent'
EVENT_TYPE = 'AnchorUpdate<WorldAnchor>.Event'
EVENT_SHAPES = {
    'added': 'case added', 'removed': 'case removed', 'updated': 'case updated',
    'description': 'var description: String { get }',
    'hashValue': 'var hashValue: Int { get }',
    'hash(into:)': 'func hash(into hasher: inout Hasher)',
    '==(_:_:)': 'static func == (a: AnchorUpdate<AnchorType>.Event, b: AnchorUpdate<AnchorType>.Event) -> Bool',
}
UPDATE_SHAPES = {'anchor': 'let anchor: AnchorType', 'event': 'let event: AnchorUpdate<AnchorType>.Event',
                 'timestamp': 'var timestamp: TimeInterval { get }', 'description': 'var description: String { get }'}


def verify_events(owners):
    world = owners.get('WorldAnchor', {})
    update, event = (owners.get(name, {}) for name in ('AnchorUpdate', EVENT))
    if (not world.get('arkit_anchor') or world.get('id') != 's:5ARKit11WorldAnchorV' or
            update.get('declaration') != 'struct AnchorUpdate<AnchorType> where AnchorType : Anchor' or
            update.get('id') != 's:5ARKit12AnchorUpdateV' or
            event.get('declaration') != '@frozen enum Event' or event.get('id') != 's:5ARKit12AnchorUpdateV5EventO' or
            any(owner.get('status') != 'available' for owner in (world, update, event))):
        raise ValueError('Missing ARKit WorldAnchor conformance or changed AnchorUpdate.Event')


def project_events(rows, types):
    by_name = {r['name']: r for r in rows if r['status'] in ('available', 'introduced-later')}
    verify_events(by_name)
    if 'WorldAnchor' not in types:
        raise ValueError('Unselected WorldAnchor')
    for name, shapes in (('AnchorUpdate', UPDATE_SHAPES), (EVENT, EVENT_SHAPES)):
        for member, declaration in shapes.items():
            row = by_name.get(name + '.' + member, {})
            if row.get('declaration') != declaration or row.get('status') != 'available':
                raise ValueError('ARKit update declaration changed: ' + name + '.' + member)
    result = []
    for row in rows:
        if row['name'] == EVENT:
            row = dict(row, generic=False, path=[EVENT_BOX], name=EVENT_BOX, specializedType=EVENT_TYPE)
        elif row['name'].startswith(EVENT + '.') and row['path'][-1] in EVENT_SHAPES:
            args = [EVENT_BOX if p == 'AnchorUpdate<AnchorType>.Event' else p for p in row['parameters']]
            row = dict(row, generic=False, path=[EVENT_BOX, row['path'][-1]], parameters=args,
                       anchorType='WorldAnchor', specializedArguments={EVENT_BOX: EVENT_TYPE})
            if row['kind'] == 'enum.case':
                row['swift_result'] = EVENT_TYPE
        result.append(row)
    return result, sorted(set(types) | {EVENT_BOX})


TRACKABLE = 's:5ARKit15TrackableAnchorP'
COORDINATE = 's:5ARKit0A24CoordinateSpaceProvidingP'
CLOCKS = {
    's:5ARKit6AnchorP9timestampSdvp': ('IAnchor.Timestamp', 'vsbanchortime'),
    's:5ARKit6AnchorPAAE9timestampSdvp': ('WorldAnchor.DefaultTimestamp', 'vsbworldtime'),
}
CONTRACTS = {
    'Anchor.id': ('IAnchor.Id', 'var id: UUID { get }'),
    'Anchor.originFromAnchorTransform': ('IAnchor.OriginFromAnchorTransform', 'var originFromAnchorTransform: simd_float4x4 { get }'),
    'TrackableAnchor.isTracked': ('ITrackableAnchor.IsTracked', 'var isTracked: Bool { get }'),
    'ARKitCoordinateSpaceProviding.coordinateSpace(correction:)': (
        'IARKitCoordinateSpaceProviding.CoordinateSpace',
        'func coordinateSpace(correction: ARKitCoordinateSpace.Correction) -> ARKitCoordinateSpace'),
}


def anchor_groups(rows):
    concrete = [r for r in rows if r['kind'] in ('struct', 'class') and
                r['status'] in ('available', 'introduced-later')]
    anchors = {r['name'] for r in concrete if r.get('arkit_anchor')}
    trackable = {r['name'] for r in concrete if TRACKABLE in r.get('anchorProtocols', ())}
    providers = {r['name'] for r in concrete if COORDINATE in r.get('anchorProtocols', ())}
    if not ('WorldAnchor' in trackable and trackable <= anchors and 'WorldAnchor' in providers):
        raise ValueError('Unexpected ARKit tracked anchor or coordinate space conformances')
    return {'IAnchor': anchors, 'ITrackableAnchor': trackable, 'IARKitCoordinateSpaceProviding': providers}


def anchor_protocols(emitter, rows):
    groups = anchor_groups(rows)
    visible = {r['name']: r for r in emitter.report if r['module'] == 'ARKit' and
               r['status'] == 'swift-wrapper' and r.get('imports')}
    emitter.managed.append('namespace SwiftBindings.ARKit {')
    for interface in ('ITrackableAnchor', 'IARKitCoordinateSpaceProviding'):
        for name in sorted(groups[interface]):
            alias = identifier(name.replace('.', ''))
            emitter.managed.append(f'public sealed partial class {alias} : {interface} {{ }}')
    emitter.managed.append('}')
    for name, (managed, declaration) in CONTRACTS.items():
        requirement, = [r for r in rows if r['name'] == name and r['declaration'] == declaration and
                         r['status'] in ('available', 'introduced-later')]
        interface, member = managed.split('.')
        for typ in groups[interface]:
            witness = visible.get(typ + '.' + name.split('.', 1)[1], {})
            alias = identifier(typ.replace('.', ''))
            if witness.get('managed') != f'SwiftBindings.ARKit.{alias}.{member}':
                raise ValueError('Missing native implementation of ' + name + ' on ' + typ)
        # Use the already linked concrete Swift import for every conformer.
        emitter.report.append(dict(module='ARKit', name=name, id=requirement['id'], status='adapter',
                                   managed='SwiftBindings.ARKit.' + managed))
    clocks = {row['id']: row for row in rows if row['name'] == 'Anchor.timestamp'
              and row['status'] == 'introduced-later' and row['declaration'] == 'var timestamp: TimeInterval { get }'}
    if clocks.keys() != CLOCKS.keys():
        raise ValueError('Review ARKit timestamp requirement and extension')
    emitter.managed.append('''namespace SwiftBindings.ARKit {
public partial interface IAnchor {
    global::System.Guid Id { get; }
    global::System.Numerics.Matrix4x4 OriginFromAnchorTransform { get; }
    /*available:vsbanchortime*/public double Timestamp {
        get { /*guard:vsbanchortime*/ return AnchorNative.vsbanchortime(AnchorHandle); }
    }
}
public interface ITrackableAnchor : IAnchor { bool IsTracked { get; } }
public interface IARKitCoordinateSpaceProviding {
    [global::System.Runtime.Versioning.SupportedOSPlatform("visionos@space@")]
    ARKitCoordinateSpace CoordinateSpace(ARKitCoordinateSpaceCorrection correction);
}
internal static class AnchorNative {
    [DllImport("__Internal", EntryPoint = "@vsbanchortime@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    internal static extern double vsbanchortime(SwiftHandle handle);
}
public sealed partial class WorldAnchor {
    [DllImport("__Internal", EntryPoint = "@vsbworldtime@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern double vsbworldtime(SwiftHandle handle);
    /*available:vsbworldtime*/public double DefaultTimestamp {
        get { /*guard:vsbworldtime*/ return vsbworldtime(Handle); }
    }
}
}'''.replace('@space@', next(r['introduced'] for r in rows if r['id'] == COORDINATE).removesuffix('.0')))
    bodies = {
        'vsbanchortime': '''let storage = Unmanaged<AnyObject>.fromOpaque(raw).takeUnretainedValue() as! any VSBTrackedAnchor
    return storage.anchor.timestamp''',
        'vsbworldtime': 'return vsbBorrow(raw, ARKit.WorldAnchor.self).value.timestamp',
    }
    for key, (managed, token) in CLOCKS.items():
        imports = {'get': dict(method=token, entryPoint='@' + token + '@')}
        row = dict(module='ARKit', name='Anchor.timestamp', id=key, status='swift-wrapper',
                   managed='SwiftBindings.ARKit.' + managed, imports=imports)
        emitter.report.append(row)
        emitter.wrappers[len(emitter.swift)] = token, row, clocks[key]['introduced']
        emitter.swift.append(f'''public func {token}(_ raw: UnsafeMutableRawPointer) -> Double {{
    {bodies[token]}
}}''')


def verify_clocks(functions, linked, rows):
    selectors = {row['id']: row for row in rows if row['module'] == 'ARKit' and
                 row['name'] == 'Anchor.timestamp' and row['status'] == 'swift-wrapper'}
    if not selectors:
        return
    if selectors.keys() != CLOCKS.keys():
        raise ValueError('Expected both timestamp accessors')
    for key, (member, _) in CLOCKS.items():
        row = selectors[key]
        entry = row['imports']['get']['entryPoint']
        body = functions.get(entry, '')
        witness = sum('witness_method ' in line and '#Anchor.timestamp!getter' in line for line in body.splitlines())
        extension = body.count('function_ref @$s5ARKit6AnchorPAAE9timestampSdvg ')
        expected = (1, 0) if member == 'IAnchor.Timestamp' else (0, 1)
        if (entry not in linked or row['managed'] != 'SwiftBindings.ARKit.' + member or
                (witness, extension) != expected):
            raise ValueError('Incorrect Anchor.timestamp dispatch in ' + entry)
