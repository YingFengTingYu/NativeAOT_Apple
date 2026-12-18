import unittest
from types import SimpleNamespace

from reality_buffers import ALIASES, CONTAINERS, mesh_member, verify_mesh_protocol


class MeshContracts(unittest.TestCase):
    def test_extension_accessors_must_not_share_a_call(self):
        row = dict(module='RealityKit', name='MeshBufferContainer.positions', status='swift-wrapper',
                   id='s:MeshPositionsvp', imports={'get': dict(entryPoint='getter'), 'set': dict(entryPoint='setter')})
        bodies = dict(getter='function_ref @$sMeshPositionsvg : ', setter='function_ref @$sMeshPositionsvs : ')
        verify_mesh_protocol(bodies, set(bodies), [row])
        with self.assertRaises(ValueError):
            verify_mesh_protocol(dict(bodies, setter=bodies['getter']), set(bodies), [row])
        with self.assertRaises(ValueError):
            verify_mesh_protocol(bodies, {'getter'}, [row])

    def test_protocol_adapter_requires_all_concrete_indexers(self):
        field = 'subscript(_:)'
        rows = [dict(name=name + '.' + field, kind='subscript', id=name, status='available', declaration='subscript')
                for name in ('MeshBufferContainer', *CONTAINERS)]
        emitter = SimpleNamespace(report=[
            dict(id=name, module='RealityKit', status='swift-wrapper',
                 managed='SwiftBindings.RealityKit.' + name.replace('.', '') + '.Item',
                 imports={role + alias: {} for role in ('get', 'set') for alias in ALIASES}) for name in CONTAINERS])
        mesh_member(emitter, rows, field, 'subscript', 'subscript', 'Item', [])
        self.assertEqual(emitter.report[-1]['status'], 'adapter')
        del emitter.report[0]['imports']['setNormals']
        with self.assertRaises(ValueError):
            mesh_member(emitter, rows, field, 'subscript', 'subscript', 'Item', [])
