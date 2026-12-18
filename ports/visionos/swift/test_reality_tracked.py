import unittest
from types import SimpleNamespace
from unittest.mock import patch

from emit import Emitter
from reality_tracked import ID, KEY, MANAGED, MEMBERS, NAME, anchor_contract, append, shared


class TrackedAnchors(unittest.TestCase):
    def test_anchor_events_require_a_frozen_nested_enum_and_world_conformance(self):
        from reality_tracked import verify_events
        world = dict(status='available', arkit_anchor=True, id='s:5ARKit11WorldAnchorV')
        event = dict(status='available', id='s:5ARKit12AnchorUpdateV5EventO', declaration='@frozen enum Event')
        parent = dict(status='available', id='s:5ARKit12AnchorUpdateV',
                      declaration='struct AnchorUpdate<AnchorType> where AnchorType : Anchor')
        owners = {'WorldAnchor': world, 'AnchorUpdate.Event': event, 'AnchorUpdate': parent}
        verify_events(owners)
        for key, changes in [('WorldAnchor', dict(arkit_anchor=False)), ('WorldAnchor', dict(id='s:Other')),
                             ('AnchorUpdate', dict(status='introduced-later')),
                             ('AnchorUpdate.Event', dict(declaration='enum Event'))]:
            with self.assertRaisesRegex(ValueError, 'AnchorUpdate.Event'):
                verify_events({**owners, key: dict(owners[key], **changes)})

    def setUp(self):
        self.device = SimpleNamespace(sdk='xros', sdk_version='27.2', minimum='1.0')
        self.simulator = SimpleNamespace(sdk='xrsimulator', sdk_version='27.2', minimum='1.0')
        self.row = dict(name=NAME, id=ID, kind='init', declaration=MEMBERS[NAME][1],
                        status='introduced-later', introduced='2.0.0')

    def test_exact_overload_and_compatibility_guard(self):
        peer = dict(self.row, declaration='init(_ target: AnchoringComponent.Target)', id='s:Other')
        device = Emitter('Bridge', {})
        append(device, [self.row, peer], self.device)
        simulator = Emitter('Bridge', {})
        with patch('reality_tracked.Target') as target:
            target.return_value.sdk_version = self.device.sdk_version
            target.return_value.inspect.return_value = [self.row, peer]
            append(simulator, [peer], self.simulator)
        self.assertEqual(device.managed, simulator.managed)
        self.assertEqual(device.swift, simulator.swift)
        self.assertEqual(device.report[0]['id'], ID)
        self.assertFalse(simulator.report)
        self.assertEqual(simulator.specializations[0]['targetGuardFor'], KEY)
        with self.assertRaisesRegex(ValueError, 'SDK targets'):
            append(Emitter('Bridge', {}), [self.row], self.simulator)
        with self.assertRaisesRegex(ValueError, 'SDK targets'):
            append(Emitter('Bridge', {}), [peer], self.device)

    def test_conformances_are_required(self):
        emitter = Emitter('Bridge', {})
        rows = [dict(name=name, kind='struct', status='available', arkit_anchor=conforms)
                for name, conforms in [('WorldAnchor', True), ('HandAnchor', True), ('UnrelatedAnchor', False)]]
        anchor_contract(emitter, rows, {'HandAnchor', 'WorldAnchor'})
        self.assertIn('HandAnchor : IAnchor', emitter.managed[-1])
        self.assertNotIn('UnrelatedAnchor', emitter.managed[-1])
        with self.assertRaisesRegex(ValueError, 'conformances'):
            anchor_contract(emitter, rows, {'WorldAnchor'})

    def test_target_checks_never_hide_other_symbols(self):
        original = {'other': 'Ordinary'}
        device = {**original, KEY: MANAGED}
        self.assertEqual(shared(device, 'visionos-arm64'), original)
        self.assertEqual(shared(original, 'visionossimulator-arm64'), original)
        with self.assertRaisesRegex(ValueError, 'simulator'):
            shared(device, 'visionossimulator-arm64')
        for broken in [original, {KEY: 'Wrong'}]:
            with self.assertRaisesRegex(ValueError, 'device'):
                shared(broken, 'visionos-arm64')
