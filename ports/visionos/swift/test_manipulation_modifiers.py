import unittest

from emit import Emitter
from manipulation_modifiers import METHODS, append
from value_bindings import append_binding


class Manipulations(unittest.TestCase):
    def setUp(self):
        self.emitter = Emitter('Bridge', {})
        self.rows = [dict(name=name, declaration=signature, kind='method', id='s:' + token,
                          introduced='26.0.0', status='introduced-later')
                     for name, (signature, token, *_) in METHODS.items()]

    def test_distinct_input_and_event_types(self):
        append(self.emitter, self.rows)
        self.assertEqual(len(self.emitter.wrappers), 3)
        for index, (token, entry, minimum) in self.emitter.wrappers.items():
            source = self.emitter.swift[index]
            self.assertEqual(minimum, '26.0.0')
            self.assertEqual(entry['imports']['call']['method'], token)
            self.assertIn('apply(vsbCoordinateSpaceProtocol(space))', source)
            self.assertIn('onChanged: options.changed', source)
            self.assertEqual('Spatial.AffineTransform3D' in source, 'transform:' in entry['name'])
            self.assertEqual('Manipulable.GestureState' in source, 'updating:' in entry['name'])
        native = '\n'.join(self.emitter.swift)
        self.assertIn('action?.forward(vsbRetain(event))', native)
        self.assertIn('a.isActive == b.isActive', native)
        self.assertIn('a.transform == b.transform', native)
        managed = '\n'.join(self.emitter.managed)
        self.assertIn('AffineTransform3DBinding(global::SwiftBindings.Spatial.AffineTransform3D initial', managed)
        self.assertIn('ManipulableGestureStateBinding(ManipulableGestureState initial', managed)
        self.assertEqual(managed.count('using var current = new ManipulableEvent(items[0])'), 3)

    def test_value_binding_uses_selected_type_and_floor(self):
        append_binding(self.emitter, 'example', 'ExampleBinding', 'External.Input', 'Other.Input', '28.1.0')
        self.assertIn('@available(visionOS 28.1, *)', self.emitter.swift[-1])
        self.assertIn('VSBObservedState<External.Input>', self.emitter.swift[-1])
        self.assertIn('public Other.Input Value', self.emitter.managed[-1])
        self.assertIn('Platform.Require(28, 1, 0)', self.emitter.managed[-1])
        self.assertNotIn('@EQUALITY@', self.emitter.swift[-1])

    def test_reject_incompatible_event_or_state(self):
        for old, new in [('Manipulable.Event', 'Int'), ('Binding<AffineTransform3D>', 'AffineTransform3D'),
                         ('Binding<Manipulable.GestureState>', 'Binding<Manipulable.GestureState?>')]:
            rows = [dict(r, declaration=r['declaration'].replace(old, new)) for r in self.rows]
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, 'Expected one SwiftUI modifier'):
                append(Emitter('Bridge', {}), rows)
