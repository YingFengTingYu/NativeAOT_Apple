"""Check RealityKit's selected event metatypes and per-overload projection."""
import unittest

from emit import Emitter
from reality_events import PATHS, emit_path, tokens


class RealityEventTests(unittest.TestCase):
    def test_version_guard_does_not_rewrite_event_factory(self):
        row = dict(name='SceneEvents.Tracking', kind='struct', generic=False,
                   status='introduced-later', introduced='3.2.1')
        swift, cs = tokens([row], {'SceneEvents': ['Tracking']}, {'SceneEvents.Tracking'})
        self.assertIn('#available(visionOS 3.2.1, *)', swift)
        self.assertIn('SupportedOSPlatform("visionos3.2.1")', cs)
        self.assertIn('Require(3, 2, 1); return new(1, static raw => new SceneEventsTracking(raw));', cs)
        for invalid in ([], [row, row], [dict(row, status='unavailable')], [dict(row, generic=True)]):
            with self.assertRaises(ValueError):
                tokens(invalid, {'SceneEvents': ['Tracking']}, {'SceneEvents.Tracking'})

    def test_distinct_dispatch_for_each_overload(self):
        emitter = Emitter('Bridge', set())
        for name, path in PATHS.items():
            emit_path(emitter, dict(name=name, path=name.split('.'), id='test:' + name), path)
            native, cs = emitter.swift[-1], emitter.managed[-1]
            if 'Protocol.' in name:
                self.assertIn('C: RealityViewContentProtocol', native)
                self.assertIn('this IRealityViewContent content', cs)
            elif 'Content.' in name:
                self.assertIn('host.subscribe(', native)
                self.assertNotIn('C: RealityViewContentProtocol', native)
            if 'subscribe(' in name:
                self.assertIn('[weak sink]', native)
                self.assertIn('token.cancel', native)
            self.assertEqual(':on:' in name, 'on: vsbSource(source)' in native)
            self.assertEqual('componentType:' in name, 'componentType: vsbComponent(component)' in native)
            self.assertIn('vsbrk' + path + '(', cs)
        imports = [row['imports']['call']['method'] for row in emitter.report]
        self.assertEqual(len(imports), len(set(imports)))
        self.assertEqual(len(imports), 9)
