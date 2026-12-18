import unittest

from attachment_view import ALIAS, BASE, CONDITION, FACTORY, NATIVE, RESULT, project, specialization
from modifier_audit import modifier


class AccessibilityAttachments(unittest.TestCase):
    def test_extension_and_exact_generic_constraints(self):
        ext = dict(extendedModule='SwiftUICore', typeKind='swift.struct', constraints=[CONDITION])
        string = dict(kind='conformance', lhs='S', rhs='StringProtocol', rhsPrecise='s:Sy')
        params = BASE + [dict(name='S', index=0, depth=1)]
        generic = dict(parameters=params, constraints=[CONDITION, string])
        symbol = dict(swiftGenerics=generic, swiftExtension=ext)
        self.assertEqual(specialization(symbol), dict(Content='AnyView', Modifier='AccessibilityAttachmentModifier', S='String'))
        self.assertIsNone(specialization(dict(symbol, swiftExtension=dict(ext, constraints=[]))))
        self.assertIsNone(specialization(dict(symbol, swiftGenerics=dict(generic, constraints=[CONDITION, dict(string, rhsPrecise='s:Foo')]))))
        self.assertIsNone(specialization(dict(symbol, swiftGenerics=dict(generic, parameters=params + [dict(name='U')]))))

    def test_typed_chain_and_separate_factory(self):
        root = dict(name='ModifiedContent', kind='struct', status='available', generic=True)
        seed = dict(name='View.accessibilityLabel(_:)', kind='method', path=['View', 'accessibilityLabel(_:)'],
                    parameters=['Text'], result='ModifiedContent<Self, AccessibilityAttachmentModifier>', status='available')
        item = dict(seed, name='ModifiedContent.accessibilityLabel(_:)', path=['ModifiedContent', seed['path'][1]],
                    parameters=['S'], attachment=dict(Content='AnyView', Modifier='AccessibilityAttachmentModifier', S='String'),
                    generic=True, result=RESULT)
        excluded = dict(item, attachment=None)
        helpers = set()
        (factory, concrete, view, method, untouched), types = project([root, seed, item, excluded], ['AnyView', 'Text'], helpers)
        self.assertEqual(helpers, {FACTORY})
        self.assertIn(ALIAS, types)
        self.assertIs(view, seed)
        self.assertIs(untouched, excluded)
        self.assertEqual(concrete['specializedType'], NATIVE)
        for r in (method, factory):
            self.assertEqual((r['result'], r['swift_result']), (ALIAS, NATIVE))
        self.assertEqual(method['parameters'], ['String'])
        self.assertTrue(modifier(method['name'], 'swift-wrapper'))
        with self.assertRaisesRegex(ValueError, 'Unexpected generic'):
            project([root, seed, dict(item, parameters=['S', 'S'])], ['AnyView', 'Text'], set())
