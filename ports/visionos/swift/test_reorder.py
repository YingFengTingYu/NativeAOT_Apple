"""Regression checks for DynamicViewContent and DropSession specialization."""
import unittest

from emit import Emitter
import modifier_audit
import reorder


class ReorderTests(unittest.TestCase):
    def sdk(self):
        return [dict(id='s:' + str(index), name=name, declaration=declaration, kind='method',
                     status='introduced-later', introduced='27.0.0')
                for index, (name, declaration, _, _) in enumerate(reorder.signatures())]

    def test_only_exact_available_signatures(self):
        rows = self.sdk()
        for change in (dict(status='unavailable'), dict(status='deprecated'), dict(kind='property')):
            emitter = Emitter('Bridge', set())
            reorder.append(emitter, [dict(row, **change) for row in rows])
            self.assertFalse(emitter.report)
        for row in rows:
            row['declaration'] = row['declaration'].replace('nonisolated func', '@MainActor func')
        emitter = Emitter('Bridge', set())
        reorder.append(emitter, rows)
        self.assertFalse(emitter.report)
        with self.assertRaises(ValueError):
            reorder.append(emitter, self.sdk() * 2)

    def test_reorder_before_erasure_and_concrete_collection_types(self):
        emitter = Emitter('Bridge', set())
        rows = self.sdk()
        reorder.append(emitter, rows)
        self.assertEqual(4, len(emitter.wrappers))
        self.assertEqual(4, len({r['managed'] for r in emitter.report}))
        for index, (method, entry, minimum) in emitter.wrappers.items():
            self.assertEqual('27.0.0', minimum)
            self.assertTrue(modifier_audit.modifier(entry['name'], entry['status']))
            code = emitter.swift[index]
            self.assertIn('/*guard:' + method + '*/', '\n'.join(emitter.managed))
            self.assertIn('/*available:' + method + '*/', '\n'.join(emitter.managed))
            if entry['name'].startswith('DynamicViewContent.'):
                self.assertIn('AnyView(rows.reorderable(', code)
                self.assertIn('guard Set(keys).count == keys.count', code)
                self.assertEqual('collectionID:' in entry['name'], 'collectionID:' in code)
            else:
                self.assertEqual('itemID:' in entry['name'], r'itemID: \.text' in code)
                self.assertIn('read(SwiftUI.ReorderableSingleCollectionIdentifier.self) : read(String.self)', code)
                self.assertIn('else { return nil }', code)
