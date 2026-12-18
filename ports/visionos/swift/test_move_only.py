import unittest

from emit import discover_types
from move_only import check, references


class NoncopyableTests(unittest.TestCase):
    def test_copyable_change_invalidates_exclusion(self):
        check('public struct TableState : ~Swift::Copyable {', ['TableState'])
        check('public struct TableState : ~Swift.Copyable {', ['TableState'])
        with self.assertRaisesRegex(ValueError, 'TableState'):
            check('public struct TableState : Swift.Copyable {', ['TableState'])

    def test_owner_and_argument_are_reported(self):
        names = ['TableState']
        self.assertTrue(references(dict(path=['TableState', 'count'], declaration='var count: Int'), names))
        self.assertTrue(references(dict(path=['Game', 'use'], declaration='func use(_ table: TableState)'), names))
        self.assertFalse(references(dict(path=['Game', 'run'], declaration='func run(_ x: NewTableState)'), names))
        rows = [dict(name=n, generic=False, view=False, kind='struct', status='available') for n in ('TableState', 'Player')]
        spec = dict(types=[], typeDiscovery='all', noncopyableTypes=names)
        self.assertEqual(discover_types(rows, spec), ['Player'])
        with self.assertRaisesRegex(ValueError, 'noncopyable'):
            discover_types(rows, dict(spec, types=names))
