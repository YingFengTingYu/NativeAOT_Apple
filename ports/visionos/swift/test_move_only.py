import unittest

from emit import discover_types
from move_only import check, references


class NoncopyableTests(unittest.TestCase):
    def test_reexported_storage_types_are_verified_in_their_defining_graphs(self):
        from unittest.mock import patch
        from move_only import verify_storage, verify_reexports
        spec = dict(module='Base', index=['Kit', 'Draw', 'Model'],
                    storageModules={'Frame': 'Draw', 'Mesh': 'Model'},
                    noncopyableTypes=['Frame.State', 'Mesh.Input'])
        headers = {'Kit': '@_exported public import Draw\n@_exported import Model\n@_exported public import Base',
                   'Draw': 'extension Draw.Frame {\n  public struct State : ~Swift.Copyable {\n  }\n}',
                   'Model': 'final public class Mesh {\n  public struct Input : ~Swift.Copyable {\n  }\n}'}
        with patch('move_only.interfaces', side_effect=lambda _, name: [headers[name]]):
            verify_reexports(None, 'Kit', spec)
            verify_storage(None, 'Kit', spec, 'noncopyableTypes', 'Copyable')
            with self.assertRaisesRegex(ValueError, 'Frame.State'):
                verify_storage(None, 'Kit', spec, 'noncopyableTypes', 'Escapable')
            headers['Kit'] = headers['Kit'].replace('@_exported import Model', 'import Model')
            with self.assertRaisesRegex(ValueError, 'Model'):
                verify_reexports(None, 'Kit', spec)

    def test_renderer_does_not_rename_legacy_mesh_part(self):
        from emit import managed_name
        self.assertEqual(managed_name('LowLevelMesh.Part'), 'LowLevelMeshPart')
        self.assertEqual(managed_name('LowLevelMeshPart?'), 'RendererLowLevelMeshPart?')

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
