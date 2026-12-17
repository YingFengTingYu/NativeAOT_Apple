import unittest
from types import SimpleNamespace

from content_builders import append, shape
from modifier_audit import constructor_targets


class ContentBuilders(unittest.TestCase):
    def setUp(self):
        self.button = dict(name='Button.init(action:label:)', kind='init', status='available',
                           id='s:7SwiftUI6ButtonV6action5labelACyxGyyc_xyXEtcfc',
                           declaration='init(action: @escaping () -> Void, @ContentBuilder label: () -> Label)',
                           parameters=['() -> Void', '() -> Label'])
        self.emitter = SimpleNamespace(swift=[], managed=[], wrappers={}, report=[])

    def test_action_and_content_have_distinct_lifetimes(self):
        append(self.emitter, [self.button] * 2, ['Button'])
        self.assertEqual(len(self.emitter.report), 1)
        self.assertIn('item0.perform()', self.emitter.swift[0])
        self.assertIn('item1.build()', self.emitter.swift[0])
        cs = self.emitter.managed[1]
        self.assertIn('ViewAction.Retain(action)', cs)
        self.assertIn('PresentationFactory.Retain(label)', cs)
        self.assertIn('VerifyAccess()', cs)

    def test_string_protocol_and_availability(self):
        row = dict(name='Menu.init(_:content:)', kind='init', status='introduced-later',
                   introduced='27.1', id='menu', parameters=['S', '() -> Content'],
                   declaration='init<S>(_ title: S, @ContentBuilder content: () -> Content) where S : StringProtocol')
        append(self.emitter, [row], ['Menu'])
        self.assertEqual(self.emitter.wrappers[0][2], '27.1')
        self.assertIn('UTF8.GetBytes(title)', self.emitter.managed[1])
        self.assertIn('vsbString(raw0, n0)', self.emitter.swift[0])
        self.assertIsNone(shape(dict(row, declaration=row['declaration'].replace('StringProtocol', 'Hashable')), ['Menu']))

    def test_unsupported_variants_stay_pending(self):
        self.assertIsNone(shape(self.button, ['Menu']))
        for change in [dict(status='deprecated'), dict(status='unavailable'),
                       dict(parameters=['() -> Void', '(Value) -> Label']),
                       dict(declaration=self.button['declaration'].replace('@ContentBuilder', '@SomeBuilder')),
                       dict(declaration=self.button['declaration'] + ' async'),
                       dict(declaration=self.button['declaration'] + ' rethrows')]:
            self.assertIsNone(shape(dict(self.button, **change), ['Button']))

    def test_extension_alias_preserves_signature(self):
        targets = constructor_targets('Group.init(content:)', 's:7SwiftUI5GroupV7contentACyxGxyXE_tcfc')
        self.assertEqual(targets, {'$s7SwiftUI5GroupV7contentACyxGxyXE_tcfC',
                                   '$s7SwiftUI5GroupVAAE7contentACyxGxyXE_tcfC'})
