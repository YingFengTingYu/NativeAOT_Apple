import unittest

from tab_builders import plan, view_plan


class TabBuilderTests(unittest.TestCase):
    def test_uses_content_label_and_optional_generic_constraints(self):
        name = 'Tab.init(_:systemImage:value:role:content:)'
        text = ('nonisolated init<S, T>(_ title: S, systemImage: String, value: T, role: TabRole?, '
                '@ContentBuilder content: () -> Content) where Value == T?, Label == DefaultTabLabel, '
                'S : StringProtocol, T : Hashable')
        parameters = ['S', 'String', 'T', 'TabRole?', '() -> Content']
        args, specialization = plan(name, text, parameters)
        self.assertEqual(specialization, {'Value': 'String?', 'Content': 'AnyView', 'Label': 'DefaultTabLabel'})
        self.assertEqual(args[-1], ('content', 'view'))
        for original, changed in [('Hashable', 'Equatable'), ('Value == T?', 'Value == T'),
                                  ('StringProtocol', 'View'), ('DefaultTabLabel', 'EmptyView'),
                                  ('@ContentBuilder', '@escaping'), ('TabRole?', 'TabRole')]:
            self.assertIsNone(plan(name, text.replace(original, changed), parameters))
        self.assertIsNone(plan(name, text, parameters[:-1] + ['() async -> Content']))
        self.assertIsNone(plan(name.replace('systemImage', 'image'), text, parameters))

    def test_no_value_and_explicit_value_are_different(self):
        self.assertEqual(plan('Tab.init(content:label:)',
                              'init(@ContentBuilder content: () -> Content, @ContentBuilder label: () -> Label)',
                              ['() -> Content', '() -> Label'])[1]['Value'], 'Never')
        self.assertEqual(plan('Tab.init(value:content:)',
                              'nonisolated init(value: Value, @ContentBuilder content: () -> Content) where Label == EmptyView',
                              ['Value', '() -> Content'])[1]['Value'], 'String')

    def test_content_builder_cannot_replace_tab_content_builder(self):
        text = ('nonisolated init<C>(@TabContentBuilder<Never> content: () -> C) where SelectionValue == Never, '
                'Content == TabContentBuilder<Never>.Content<C>, C : TabContent')
        self.assertEqual(view_plan(text), {'SelectionValue': 'Never'})
        self.assertIsNone(view_plan(text.replace('@TabContentBuilder', '@ContentBuilder')))
