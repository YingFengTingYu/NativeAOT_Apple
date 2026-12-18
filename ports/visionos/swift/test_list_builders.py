import unittest

import list_builders


class ListBuilders(unittest.TestCase):
    def test_key_paths_and_binding_are_distinct(self):
        name = 'List.init(_:id:children:selection:rowContent:)'
        args = ['Binding<Data>', 'KeyPath<Data.Element, ID>', 'WritableKeyPath<Data.Element, Data?>',
                'Binding<Set<SelectionValue>>?', '(Binding<Data.Element>) -> RowContent']
        text = 'init(@ContentBuilder rowContent: @escaping (Binding<Data.Element>) -> RowContent)'
        method, spec, kind, selection, tree, keyed, editable = list_builders.plan(name, text, args)
        self.assertEqual((method, kind, selection, tree, keyed, editable),
                         ('CreateListTreeById', 'binding', 'Multiple', True, True, False))
        self.assertEqual(spec, {'Data': '[VSBListRow]', 'ID': 'Int', 'SelectionValue': 'Int', 'RowContent': 'AnyView'})
        for index, bad in enumerate(('Data', 'KeyPath<Data.Element, Int>', 'KeyPath<Data.Element, Data?>',
                                     'Binding<SelectionValue>', '(Data.Element) -> RowContent')):
            altered = args.copy()
            altered[index] = bad
            self.assertIsNone(list_builders.plan(name, text, altered))

    def test_exclude_other_builder_protocols(self):
        params = ['Data', '(Data.Element) -> Content']
        for builder in ('TabContentBuilder', 'AttachmentContentBuilder', 'TableRowBuilder', 'ToolbarContentBuilder'):
            self.assertIsNone(list_builders.plan('ForEach.init(_:content:)', '@' + builder + ' content: @escaping', params))

    def test_require_correct_edit_collection_and_closure(self):
        name = 'ForEach.init(_:editActions:content:)'
        text = 'init(@ContentBuilder content: @escaping (Binding<C.Element>) -> R)'
        args = ['Binding<C>', 'EditActions<C>', '(Binding<C.Element>) -> R']
        self.assertTrue(list_builders.plan(name, text, args)[6])
        self.assertIsNone(list_builders.plan(name, text, [args[0], 'EditActions<Data>', args[-1]]))
        self.assertIsNone(list_builders.plan(name, text.replace('@escaping', ''), args))
