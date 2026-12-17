"""Ensure provider overloads cannot collapse into one drop handler."""
import unittest

from emit import Emitter
import item_providers as providers
import modifier_audit


class ItemProviderTests(unittest.TestCase):
    def rows(self):
        return [dict(id='s:provider' + role, name=name, kind='method', status='available',
                     declaration=declaration, introduced=None)
                for declaration, (name, method, role) in providers.DECLARATIONS.items()]

    def test_only_checked_signatures(self):
        for change in (dict(kind='property'), dict(status='unavailable'), dict(status='deprecated'),
                       dict(name='View.itemProvider(action:)')):
            emitter = Emitter('Bridge', set())
            providers.append(emitter, [dict(row, **change) for row in self.rows()])
            self.assertFalse(emitter.report)
        for row in self.rows():
            row['declaration'] = row['declaration'].replace('func ', 'mutating func ')
            emitter = Emitter('Bridge', set())
            providers.append(emitter, [row])
            self.assertFalse(emitter.report)
        with self.assertRaises(ValueError):
            providers.append(Emitter('Bridge', set()), self.rows() * 2)

    def test_callback_arity_ownership_and_observation(self):
        emitter = Emitter('Bridge', set())
        providers.append(emitter, self.rows())
        self.assertEqual(8, len(emitter.report))
        self.assertEqual(8, len({row['imports']['call']['method'] for row in emitter.report}))
        for index, (symbol, entry, _) in emitter.wrappers.items():
            swift = emitter.swift[index]
            cs = emitter.managed[index]
            self.assertIn('/*guard:' + symbol + '*/', cs)
            self.assertTrue(modifier_audit.modifier(entry['name'], entry['status']))
            if entry['name'].startswith('View.'):
                self.assertIn('VSBActionLifetime(handler:', swift)
                self.assertIn('MainThread.VerifyAccess()', cs)
            if entry['name'] == 'View.onDrop(of:isTargeted:perform:)':
                self.assertIn('observed.map(vsbDropTarget)', swift)
                self.assertIn('handler: (owner, observed)', swift)
                self.assertIn('[weak owner]', swift)
                self.assertEqual('CGPoint' in cs, 'at: $1' in swift)
                self.assertIn('isTargeted?.Handle ?? SwiftHandle.Nil', cs)
            if entry['name'] == 'View.itemProvider(_:)':
                self.assertIn('action == null ? null', cs)
                self.assertIn('owner.map', swift)
            if entry['name'] == 'View.onDrag(_:preview:)':
                self.assertIn('preview: { factory.build() }', swift)
            if entry['name'] == 'DropInfo.itemProviders(for:)':
                self.assertIn('as [AnyObject]', swift)
                self.assertIn('ItemProviders.Read(', cs)
