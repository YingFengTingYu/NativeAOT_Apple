import unittest
import numeric_fields as fields


class NumericTextTests(unittest.TestCase):
    def test_title_and_input_specializations(self):
        name = 'TextField.init(_:value:format:prompt:)'
        text = ('nonisolated init<S, F>(_ title: S, value: Binding<F.FormatInput?>, format: F, prompt: Text? = nil) '
                'where S : StringProtocol, F : ParseableFormatStyle, F.FormatOutput == String')
        args = ['S', 'Binding<F.FormatInput?>', 'F', 'Text?']
        method, spec, title, optional, _ = fields.plan(name, text, args)
        self.assertEqual(method, 'CreateOptionalNumber')
        self.assertEqual(spec, {'Label': 'Text', 'F': 'FloatingPointFormatStyle<Double>', 'S': 'String'})
        self.assertTrue(optional)
        self.assertEqual(title, 'S')
        self.assertIsNone(fields.plan(name, text.replace('StringProtocol', 'Hashable'), args))
        self.assertIsNone(fields.plan(name, text.replace('FormatInput?', 'FormatInput'), args))
        self.assertIsNone(fields.plan(name, text, args[:-1]))

    def test_changes_and_commit_do_not_alias(self):
        name = 'TextField.init(_:value:formatter:onEditingChanged:onCommit:)'
        text = ('nonisolated init<S, V>(_ title: S, value: Binding<V>, formatter: Formatter, '
                'onEditingChanged: @escaping (Bool) -> Void, onCommit: @escaping () -> Void) where S : StringProtocol')
        args = ['S', 'Binding<V>', 'Formatter', '(Bool) -> Void', '() -> Void']
        method, spec, _, optional, labels = fields.plan(name, text, args)
        self.assertEqual(method, 'CreateFormattedNumber')
        self.assertEqual(spec['V'], 'Double')
        self.assertFalse(optional)
        self.assertEqual(labels[-2:], ['onEditingChanged', 'onCommit'])
        self.assertIsNone(fields.plan(name, text.replace('@escaping ', ''), args))
        self.assertIsNone(fields.plan(name, text, args[:3] + args[:2:-1]))
        self.assertIsNone(fields.plan(name.replace('onCommit:', ''), text, args))

    def test_builder_requires_the_label_parameter(self):
        name = 'TextField.init(value:formatter:prompt:label:)'
        text = ('nonisolated init<V>(value: Binding<V>, formatter: Formatter, prompt: Text? = nil, '
                '@ContentBuilder label: () -> Label)')
        args = ['Binding<V>', 'Formatter', 'Text?', '() -> Label']
        self.assertEqual(fields.plan(name, text, args)[1]['Label'], 'AnyView')
        self.assertIsNone(fields.plan(name, text.replace('@ContentBuilder ', ''), args))
