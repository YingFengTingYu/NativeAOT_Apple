"""Require the exact SwiftUI builder protocol and available inputs for each lowering."""
import unittest

import menu_builders
from emit import labels


class MenuBuilderTests(unittest.TestCase):
    def test_customizable_toolbar_preserves_both_identifiers_and_placement(self):
        row = dict(name='View.toolbar(id:content:)', kind='method', generic=True,
                   declaration='nonisolated func toolbar<Content>(id: String, @ContentBuilder content: () -> Content) '
                               '-> some View where Content : CustomizableToolbarContent')
        inputs = ['ToolbarItemPlacement', 'AnyView']
        projected = menu_builders.lower(row, inputs)
        self.assertEqual(projected['parameters'], ['String', 'String', *inputs])
        self.assertEqual(labels(projected), ['_'] * 4)
        self.assertEqual(projected['menu_builder'],
                         '(id: input0) { SwiftUI.ToolbarItem(id: input1, placement: input2) { input3 } }')
        self.assertTrue(row['generic'])
        self.assertFalse(projected['generic'])

    def test_only_known_builders_with_all_required_types(self):
        for name, (signature, parameters, _) in menu_builders.BUILDERS.items():
            with self.subTest(name=name):
                row = dict(name=name, kind='method', generic=True, declaration=signature)
                types = set(parameters) - {'String'}
                self.assertIn('menu_builder', menu_builders.lower(row, types))
                for missing in types:
                    self.assertIs(menu_builders.lower(row, types - {missing}), row)
                for other in (dict(row, generic=False), dict(row, kind='property'),
                              dict(row, declaration=signature + ', Content : Sendable'),
                              dict(row, declaration=signature.replace(' -> Content', ' throws -> Content'))):
                    self.assertIs(menu_builders.lower(other, types), other)
