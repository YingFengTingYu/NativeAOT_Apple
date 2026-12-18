import unittest

import table_builders as tables


class TableBuilders(unittest.TestCase):
    def setUp(self):
        self.name = 'TableColumn.init(_:value:content:)'
        self.text = 'nonisolated init<S>(_ title: S, value: KeyPath<RowValue, Int8?>, ' \
                    '@ContentBuilder content: @escaping (RowValue) -> Content) where S : StringProtocol'
        self.args = ['S', 'KeyPath<RowValue, Int8?>', '(RowValue) -> Content']

    def test_types_and_optional_paths(self):
        names = set()
        for kind in tables.TYPES:
            for suffix in ['', '?']:
                key = 'KeyPath<RowValue, ' + kind + suffix + '>'
                plan = tables.plan(self.name, self.text.replace(self.args[1], key), ['S', key, self.args[2]])
                self.assertEqual(plan[-2:], (kind, bool(suffix)))
                self.assertEqual(plan[1]['Sort'], 'SortDescriptor<VSBTableRow>')
                self.assertIn('dynamic var cell' + kind + ': ' + kind, tables.accessors())
                names.add(plan[0])
        self.assertEqual(len(names), 2 * len(tables.TYPES))

    def test_other_builder_and_key_path_types_are_not_implicitly_claimed(self):
        for old, new in [('KeyPath', 'WritableKeyPath'), ('Int8?', 'V'), ('RowValue', 'Other'),
                         ('ContentBuilder', 'TableRowBuilder'), ('@escaping ', ''), ('StringProtocol', 'Comparable')]:
            self.assertIsNone(tables.plan(self.name, self.text.replace(old, new),
                                           [arg.replace(old, new) for arg in self.args]))
        self.assertIsNone(tables.plan('TableColumn.init(_:sortUsing:content:)', self.text, self.args))
