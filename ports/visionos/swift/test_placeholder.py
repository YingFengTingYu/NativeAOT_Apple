"""Refuse shape changes and mismatched builder constraints before Swift emission."""
import unittest

import placeholder
from test_projection import item


class PlaceholderTests(unittest.TestCase):
    def test_transaction_preserves_the_inout_edit_and_body(self):
        row = item(['View', 'transaction(_:body:)'], 'method',
                   'nonisolated func transaction<V>(_ transform: @escaping (inout Transaction) -> Void, '
                   '@ContentBuilder body: (PlaceholderContentView<Self>) -> V) -> some View where V : View',
                   'some View', ['(inout Transaction) -> Void', '(PlaceholderContentView<Self>) -> V'])
        row['generic'] = True
        projection = placeholder.lower(row)
        self.assertTrue(projection['trigger'])
        self.assertEqual(projection['content_builders'], (1,))
        self.assertEqual(projection['parameters'], ['TriggerTransaction', 'AnyView'])
        for other in (dict(row, parameters=row['parameters'][:1]), dict(row, result='some Scene'),
                      dict(row, declaration=row['declaration'].replace('body: ', 'body: @escaping ')),
                      dict(row, declaration=row['declaration'] + ', V : Equatable')):
            self.assertIs(placeholder.lower(other), other)

    def test_preserve_the_default_primitive_button_style_path(self):
        row = item(['View', 'buttonStyle(_:)'], 'method',
                   'nonisolated func buttonStyle<S>(_ style: S) -> some View where S : ButtonStyle',
                   'some View', ['S'])
        row['generic'] = True
        self.assertTrue(placeholder.lower(row)['button_style'])
        primitive = dict(row, declaration=row['declaration'].replace(' : ButtonStyle', ' : PrimitiveButtonStyle'))
        self.assertIs(placeholder.lower(primitive), primitive)

    def test_modifier_requires_a_matching_modified_content(self):
        row = item(['View', 'modifier(_:)'], 'method',
                   'nonisolated func modifier<T>(_ modifier: T) -> ModifiedContent<Self, T>',
                   'ModifiedContent<Self, T>', ['T'])
        self.assertTrue(placeholder.lower(row)['custom_modifier'])
        for other in (dict(row, parameters=['U']), dict(row, result='ModifiedContent<Self, Other>'),
                      dict(row, declaration=row['declaration'] + ' where T : Sendable')):
            self.assertIs(placeholder.lower(other), other)
