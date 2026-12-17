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
