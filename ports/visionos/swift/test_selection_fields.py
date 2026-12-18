import unittest
import selection_fields as fields


class EditorSelectionTests(unittest.TestCase):
    def test_editor_excludes_attributed_selection(self):
        name = 'TextEditor.init(text:selection:)'
        declaration = 'nonisolated init(text: Binding<String>, selection: Binding<TextSelection?>)'
        params = ['Binding<String>', 'Binding<TextSelection?>']
        self.assertEqual(fields.plan(name, declaration, params), ('CreateTextEditor', {}, None))
        self.assertIsNone(fields.plan(name, declaration.replace('String', 'AttributedString'), params))
        self.assertIsNone(fields.plan(name, declaration, [params[0], 'Binding<TextSelection>']))

    def test_title_and_optional_axis_are_exact(self):
        name = 'TextField.init(_:text:selection:prompt:axis:)'
        declaration = ('nonisolated init<S>(_ title: S, text: Binding<String>, selection: Binding<TextSelection?>, '
                       'prompt: Text? = nil, axis: Axis? = nil) where S : StringProtocol')
        params = ['S', 'Binding<String>', 'Binding<TextSelection?>', 'Text?', 'Axis?']
        self.assertEqual(fields.plan(name, declaration, params),
                         ('CreateTextField', {'Label': 'Text', 'S': 'String'}, 'S'))
        self.assertIsNone(fields.plan(name, declaration.replace('Axis?', 'Axis'), params))
        self.assertIsNone(fields.plan(name, declaration, params[:-1]))
        self.assertIsNone(fields.plan(name.replace('axis:', 'axes:'), declaration, params))
