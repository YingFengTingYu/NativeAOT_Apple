import unittest

import result_builders as blocks


class BlockTests(unittest.TestCase):
    def test_keep_constraint_and_arity(self):
        name = 'ToolbarContentBuilder.buildBlock(_:_:)'
        text = ('@export(implementation) static func buildBlock<C0, C1>(_ c0: C0, _ c1: C1) '
                '-> some ToolbarContent where C0 : ToolbarContent, C1 : ToolbarContent')
        self.assertEqual(blocks.plan(name, text, ['C0', 'C1']), ('WithToolbar', 2))
        self.assertEqual(blocks.plan(name, text.replace('ToolbarContent', 'CustomizableToolbarContent'),
                                     ['C0', 'C1']), ('WithCustomizableToolbar', 2))
        self.assertIsNone(blocks.plan(name, text, ['C0']))
        self.assertIsNone(blocks.plan(name, text, ['C0', 'C0']))
        self.assertIsNone(blocks.plan(name, text.replace('C0 : ToolbarContent', 'C0 : View'), ['C0', 'C1']))

    def test_sort_requirement_is_not_a_never_column(self):
        name = 'TableColumnBuilder.buildBlock(_:)'
        prefix = 'static func buildBlock<Column>(_ column: Column) -> Column where RowValue == Column.TableRowValue, '
        ordered = prefix + 'Sort == Column.TableColumnSortComparator, Column : TableColumnContent'
        plain = prefix + 'Column : TableColumnContent, Column.TableColumnSortComparator == Never'
        self.assertEqual(blocks.plan(name, ordered, ['Column']), ('CreateSortableColumns', 1))
        self.assertEqual(blocks.plan(name, plain, ['Column']), ('CreateColumns', 1))
        self.assertIsNone(blocks.plan(name, prefix, ['Column']))

    def test_sil_requires_the_exact_builder_and_a_unique_call(self):
        row = dict(resultBuilder='GroupTabs', id='s:7SwiftUI17TabContentBuilderV10buildBlockxFZ',
                   name='TabContentBuilder.buildBlock(_:)', imports={'call': {'entryPoint': 'entry'}})
        body = '  %34 = function_ref @$s' + row['id'][2:] + ' : $@convention(method)'
        found = blocks.audit({'entry': body}, {'entry'}, [row])
        self.assertIn('SwiftUI:' + row['id'], found)
        for code in ('', body.replace('Blockx', 'Blocky'), body + '\n' + body):
            with self.assertRaises(ValueError):
                blocks.audit({'entry': code}, {'entry'}, [row])
