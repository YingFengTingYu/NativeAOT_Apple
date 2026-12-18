import unittest
from types import SimpleNamespace

import layer_metal
import physical
from compositor_layers import native_target
from emit import Emitter


class LayerMetal(unittest.TestCase):
    def setUp(self):
        self.target = SimpleNamespace(sdk='xros')
        self.rows = [dict(name=name, id=next(k.partition(':')[2] for k, v in physical.baseline().items()
                                             if v == 'SwiftBindings.CompositorServices.' + member),
                          declaration=signature, status='introduced-later', introduced='26.0.0')
                     for name, (signature, member, _) in layer_metal.MEMBERS.items()]

    def test_reject_unsupported_signature_and_simulator_drift(self):
        with self.assertRaisesRegex(ValueError, 'simulator support'):
            layer_metal.select(SimpleNamespace(sdk='xrsimulator'), self.rows)
        with self.assertRaisesRegex(ValueError, 'physical layer property'):
            layer_metal.select(self.target, [dict(r, declaration=r['declaration'].replace('MTL4', 'MTL'))
                                             for r in self.rows])
        with self.assertRaises(ValueError):
            layer_metal.select(self.target, self.rows * 2)

    def test_device_dispatch_and_legacy_submission_exclusion(self):
        emitter = Emitter('Test', set())
        layer_metal.append(emitter, layer_metal.select(self.target, self.rows))
        self.assertEqual(len(emitter.wrappers), 3)
        targets = {native_target(r['id'], role) for r in emitter.report for role in r['imports']}
        self.assertIn('cp_layer_renderer_get_mtl4_command_queue', targets)
        self.assertTrue(any(t.endswith('supportsMTL4Sbvg') for t in targets))
        self.assertTrue(any(t.endswith('supportsMTL4Sbvs') for t in targets))
        body = layer_metal.BODIES['vsbrenderqueue4']
        self.assertLess(body.index('configuration.supportsMTL4'), body.index('renderer.commandQueue'))
        self.assertIn('#if !targetEnvironment(simulator)', '\n'.join(emitter.swift))
