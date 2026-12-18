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

    def test_commands_keep_arity_and_where_clauses(self):
        for n in range(2, 11):
            name = 'CommandsBuilder.buildBlock(' + '_:' * n + ')'
            types = ['C' + str(i) for i in range(n)]
            args = ', '.join('_ c' + str(i) + ': ' + t for i, t in enumerate(types))
            bounds = ', '.join(t + ' : Commands' for t in types)
            text = '@export(implementation) static func buildBlock<' + ', '.join(types) + '>(' + args + ') -> some Commands where ' + bounds
            self.assertEqual(blocks.plan(name, text, types), ('WithCommands', n))
            self.assertIsNone(blocks.plan(name, text.replace('C0 : Commands', 'C0 : View'), types))
            self.assertIsNone(blocks.plan(name, text, types[:-1]))

    def test_conditional_branches_do_not_match_their_opposites(self):
        text = 'static func buildEither<T, F>(first: T) -> _ConditionalContent<T, F> where T : Commands, F : Commands'
        self.assertEqual(blocks.plan('CommandsBuilder.buildEither(first:)', text, ['T']), ('WithFirstCommand', 1))
        self.assertIsNone(blocks.plan('CommandsBuilder.buildEither(second:)', text, ['T']))
        self.assertIsNone(blocks.plan('CommandsBuilder.buildIf(_:)', 'static func buildIf<C>(_ content: C?) -> C?', ['C?']))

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
