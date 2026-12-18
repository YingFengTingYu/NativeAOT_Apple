import unittest
import unittest.mock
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
        self.rows.extend(dict(name=name, id=key, declaration=signature, status='introduced-later', introduced='26.0.0')
                         for key, (name, signature, _, _) in layer_metal.CALLS.items())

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
        self.assertEqual(len(emitter.wrappers), 7)
        targets = {native_target(r['id'], role) for r in emitter.report for role in r['imports']}
        self.assertIn('cp_layer_renderer_get_mtl4_command_queue', targets)
        self.assertTrue(any(t.endswith('supportsMTL4Sbvg') for t in targets))
        self.assertTrue(any(t.endswith('supportsMTL4Sbvs') for t in targets))
        body = layer_metal.BODIES['vsbrenderqueue4']
        self.assertLess(body.index('configuration.supportsMTL4'), body.index('renderer.commandQueue'))
        self.assertIn('#if !targetEnvironment(simulator)', '\n'.join(emitter.swift))

    def test_frame_overloads_require_the_exact_clang_import(self):
        record = self.rows[-1]
        legacy = dict(record, id=record['id'].replace('_mtl4_', '_'),
                      declaration=record['declaration'].replace('MTL4', 'MTL'))
        self.assertEqual(layer_metal.select(self.target, [*self.rows, legacy]), self.rows)
        with self.assertRaisesRegex(ValueError, 'inventory'):
            layer_metal.select(self.target, self.rows[:-1] + [legacy])
        with self.assertRaisesRegex(ValueError, 'signature'):
            layer_metal.select(self.target, self.rows[:-1] + [dict(legacy, id=record['id'])])
        with self.assertRaisesRegex(ValueError, 'name'):
            layer_metal.select(self.target, self.rows[:-1] + [dict(record, name='wrong')])

    def test_submit_order_and_simulator_exclusion(self):
        emitter = Emitter('Test', set())
        layer_metal.append(emitter, self.rows)
        frames = {row['id']: row for row in emitter.report if row['id'] in layer_metal.CALLS}
        self.assertEqual(set(frames), set(layer_metal.CALLS))
        for key in frames:
            self.assertEqual(native_target(key, 'call'), key.removeprefix('c:@F@'))
        all_swift = '\n'.join(emitter.swift)
        order = ['frame.queryDrawables()', 'frame.startSubmission()', 'buffer.beginCommandBuffer(',
                 'buffer.endCommandBuffer()', 'commandQueue.commit(', 'drawable.encodePresent()',
                 'frame.endSubmission()', 'feedback.wait()']
        offsets = [all_swift.index(item) for item in order]
        self.assertEqual(sorted(offsets), offsets)
        with unittest.mock.patch('physical.baseline', return_value={
                k: v for k, v in physical.baseline().items() if k.startswith('CompositorServices:')}):
            physical.guard(emitter, SimpleNamespace(sdk='xrsimulator'), dict(deviceOnlyTypes=[]))
        self.assertFalse(emitter.report)
        for index in emitter.wrappers:
            self.assertIn('preconditionFailure', emitter.swift[index])
