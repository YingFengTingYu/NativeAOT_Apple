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
               'public interface IAnchor : IDisposable { internal SwiftHandle AnchorHandle { get; } }']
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
