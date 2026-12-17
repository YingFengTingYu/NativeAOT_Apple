"""Verify that CoreText helper types stay outside the SwiftUI coverage count."""
import unittest

from emit import Emitter, cs_type, qualify_platform_types
from line_height import append_line_height


class LineHeightTests(unittest.TestCase):
    def test_line_height_is_qualified_only_for_the_two_swiftui_calls(self):
        native = 'AttributedString.LineHeight?'
        for name in ['View.lineHeight(_:)', 'EnvironmentValues.lineHeight', 'Example.height']:
            row = dict(name=name, result=native, parameters=[native])
            mapped = qualify_platform_types(row, 'SwiftUI')
            result = native if name == 'Example.height' else 'Foundation.' + native
            self.assertEqual([result], mapped['parameters'])
            self.assertEqual(result, mapped['result'])
            self.assertEqual(row['result'], qualify_platform_types(row, 'RealityKit')['result'])
        self.assertEqual('global::SwiftBindings.Foundation.AttributedStringLineHeight?', cs_type('Foundation.' + native))

    def test_wrong_extension_or_missing_factory_is_rejected(self):
        parent = dict(name='AttributedString', path=['AttributedString'], id='s:Root',
                      status='available', kind='struct', generic=False, view=False)
        child = dict(name='AttributedString.LineHeight', path=['AttributedString', 'LineHeight'], id='s:Other',
                     kind='struct', status='available', generic=False, view=False)

        class Target:
            def inspect(self, module, extensions=False):
                return [parent] if module == 'Foundation' else [child]

        with self.assertRaisesRegex(ValueError, 'Unexpected owner'):
            append_line_height(Emitter('Bridge', set()), Target())
        child['id'] = 's:Root8CoreTextE10LineHeightV'
        with self.assertRaisesRegex(ValueError, 'Incomplete CoreText'):
            append_line_height(Emitter('Bridge', set()), Target())
