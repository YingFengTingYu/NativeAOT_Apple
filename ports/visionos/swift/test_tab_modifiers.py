import unittest
from types import SimpleNamespace

from tab_modifiers import append, supported


class TabModifiers(unittest.TestCase):
    def row(self, **kwargs):
        data = dict(kind='method', status='introduced-later', introduced='2.0.0', id='s:sample',
                    result='some TabContent<Self.TabValue>', name='TabContent.accessibilityLabel(_:isEnabled:)',
                    parameters=['LocalizedStringResource', 'Bool'])
        data.update(kwargs)
        return data

    def test_family_specializations_share_one_identity(self):
        emitter = SimpleNamespace(managed=[], swift=[], report=[], wrappers={})
        append(emitter, [self.row()])
        self.assertEqual(len(emitter.report), 1)
        self.assertEqual(emitter.wrappers[0][2], '2.0.0')
        native = emitter.swift[0]
        self.assertIn('Foundation.LocalizedStringResource.self', native)
        for value in ('Never', 'String', 'Optional<String>'):
            self.assertIn('apply(' + value + '.self)', native)
        for name in ('Tab', 'StringTab', 'OptionalStringTab'):
            self.assertIn('public unsafe ' + name + ' AccessibilityLabel(', '\n'.join(emitter.managed))

    def test_reject_signature_drift(self):
        for changes in (dict(kind='property'), dict(result='some View'), dict(parameters=['Text']),
                        dict(parameters=['S', 'Bool?']), dict(status='unavailable'),
                        dict(name='TabContent.dropDestination(for:action:)')):
            self.assertFalse(supported(self.row(**changes)))

    def test_variadic_calls_and_managed_bound(self):
        emitter = SimpleNamespace(managed=[], swift=[], report=[], wrappers={})
        append(emitter, [self.row(name='TabContent.defaultVisibility(_:for:)',
                                  parameters=['Visibility', 'AdaptableTabBarPlacement...'])])
        self.assertEqual(emitter.swift[0].count('tab.defaultVisibility('), 4)
        self.assertEqual(emitter.report[0]['toolbarArity'], 3)
        self.assertEqual('\n'.join(emitter.managed).count('arg1.Length > 3'), 3)
