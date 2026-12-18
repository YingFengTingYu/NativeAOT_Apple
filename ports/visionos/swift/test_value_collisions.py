import unittest

from emit import disambiguate_member
from foundation_keys import collect


class QualifiedValues(unittest.TestCase):
    def test_collision_requires_distinct_dispatch(self):
        for kind, prior, expected in [('type.property', 'property', 'StaticWidth'),
                                      ('property', 'type.property', 'WidthValue'),
                                      ('property', 'property', None), ('method', 'type.method', None),
                                      ('init', 'init', None), ('property', None, None)]:
            with self.subTest(kind=kind, prior=prior):
                self.assertEqual(disambiguate_member(kind, 'Dimensions', 'Width', prior), expected)

    def test_managed_and_abi_names_are_reserved(self):
        self.assertEqual(disambiguate_member('property', 'Box', 'Handle', None), 'HandleValue')
        self.assertEqual(disambiguate_member('method', 'Box.Key', 'BoxKey', None), 'InvokeBoxKey')
        self.assertIsNone(disambiguate_member('init', 'Box', 'Box', None))
        self.assertIsNone(disambiguate_member('property', 'Box', 'Dispose', None))

    def test_later_nested_value_preserves_floor_and_deduplicates(self):
        root = dict(id='text', name='Text', kind='struct', path=['Text'], generic=False, status='available')
        value = dict(root, id='scope', name='Text.Scope', path=['Text', 'Scope'],
                     status='introduced-later', introduced='2.0.0')
        member = dict(value, id='attribute', name='Text.Scope.foreground', kind='property',
                      path=['Text', 'Scope', 'foreground'])
        self.assertEqual(collect([member], [value, member], [root], ['Text']), [member, root, value])
        with self.assertRaisesRegex(ValueError, 'reexport'):
            collect([root], [value], [root], ['Text'])
