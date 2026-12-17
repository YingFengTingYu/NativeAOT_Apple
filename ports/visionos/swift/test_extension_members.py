"""Regression tests for public overlay members and SwiftUI character filters."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from availability import guard_platform
from generate import decorate_managed

from emit import Emitter
from extension_members import extensions, separate
from test_projection import item


class ExtensionTests(unittest.TestCase):
    def setUp(self):
        self.emitter = Emitter('Test', set())
        self.member = item(['ContainerBackgroundPlacement', 'widget'], 'type.property',
                           'static let widget: ContainerBackgroundPlacement',
                           'ContainerBackgroundPlacement', minimum='26.0.0')
        self.sources = {'WidgetKit': {self.member['name']: self.member['declaration']}}
        self.target = Mock()
        self.target.inspect.return_value = [self.member]

    def test_extension_is_available_only_as_a_versioned_helper(self):
        owner = 'ContainerBackgroundPlacement'
        rows = [item([owner], 'struct', 'struct ' + owner)]
        helpers = extensions(self.emitter, self.target, rows, self.sources)
        self.target.inspect.assert_called_once_with('WidgetKit', extensions=True)
        self.emitter.module('SwiftUI', rows, [owner])
        separate(self.emitter, 'SwiftUI', helpers)
        self.assertIn('import WidgetKit', self.emitter.swift)
        self.assertTrue(all(row['id'] not in helpers for row in self.emitter.report))
        entry, = self.emitter.specializations
        self.assertEqual(entry['managed'], 'SwiftBindings.SwiftUI.ContainerBackgroundPlacement.Widget')
        self.target.flags = []
        with TemporaryDirectory() as folder, patch('availability.subprocess.run') as compiler:
            compiler.return_value.stderr = ''
            compiler.return_value.returncode = 0
            guards = guard_platform(self.target, 'Test', Path(folder) / 'Bindings.swift', self.emitter)
        managed = decorate_managed(self.emitter, guards)
        self.assertIn('SupportedOSPlatform("visionos26.0")', managed)
        self.assertIn('Platform.Require(26, 0, 0)', managed)
        self.assertEqual(entry['requires'], '26.0.0')
        self.assertIn('get', entry['imports'])

    def test_missing_duplicate_and_unavailable_members_are_errors(self):
        for members in ([], [self.member, self.member], [dict(self.member, status='unavailable')],
                        [dict(self.member, declaration='static let widget: String')]):
            self.target.inspect.return_value = members
            with self.assertRaisesRegex(ValueError, 'Missing or ambiguous'):
                extensions(self.emitter, self.target, [], self.sources)
        self.target.inspect.return_value = [self.member]
        with self.assertRaisesRegex(ValueError, 'Missing or ambiguous'):
            extensions(self.emitter, self.target, [self.member], self.sources)

    def test_missing_wrapper_or_native_entry_point_is_an_error(self):
        helpers = extensions(self.emitter, self.target, [], self.sources)
        for rows in ([], [dict(self.member, module='SwiftUI', status='swift-wrapper', imports={})],
                     [dict(self.member, module='SwiftUI', status='unsupported-result')]):
            self.emitter.report = rows
            with self.assertRaisesRegex(ValueError, 'Unbound'):
                separate(self.emitter, 'SwiftUI', helpers)

    def test_swiftui_uses_the_native_character_set_not_a_list_of_keys(self):
        types = ['AnyView', 'KeyPress', 'KeyPress.Phases']
        rows = [item(name.split('.'), 'struct', 'struct ' + name) for name in types]
        rows.append(item(['View', 'onKeyPress(characters:phases:action:)'], 'method',
                         'nonisolated func onKeyPress(characters: CharacterSet, phases: KeyPress.Phases = '
                         '[.down, .repeat], action: @escaping (KeyPress) -> KeyPress.Result) -> some View',
                         'some View', ['CharacterSet', 'KeyPress.Phases', '(KeyPress) -> KeyPress.Result']))
        self.emitter.module('SwiftUI', rows, types, modifiers={'View': 'AnyView'})
        swift = '\n'.join(self.emitter.swift)
        cs = '\n'.join(self.emitter.managed)
        self.assertIn('characters: Unmanaged<Foundation.NSCharacterSet>.fromOpaque(a0).takeUnretainedValue() '
                      'as Foundation.CharacterSet', swift)
        self.assertIn('OnKeyPress(global::Foundation.NSCharacterSet arg0, KeyPressPhases arg1', cs)
        self.assertIn('SwiftFoundation.Borrow(arg0)', cs)
        self.assertIn('ViewQuery.Retain(arg2)', cs)
