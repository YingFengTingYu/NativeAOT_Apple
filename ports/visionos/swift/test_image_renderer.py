import unittest
from types import SimpleNamespace

import image_renderer


class RendererTests(unittest.TestCase):
    def test_exact_calls_and_direction(self):
        symbol = '7SwiftUI13ImageRendererC5scale'
        row = dict(name='ImageRenderer.scale', id='s:' + symbol + '14CoreFoundation7CGFloatVvp',
                   imports={'get': {'entryPoint': 'read'}, 'set': {'entryPoint': 'write'}})
        calls = {name: ['$s' + symbol + '12CoreGraphics7CGFloatVv' + suffix]
                 for name, suffix in [('read', 'g'), ('write', 's')]}
        def check():
            image_renderer.verify(row, calls, set(calls), calls.__getitem__)
        check()
        calls['write'] = calls['read']
        with self.assertRaisesRegex(ValueError, 'Unexpected ImageRenderer call'):
            check()
        del row['imports']['set']
        with self.assertRaisesRegex(ValueError, 'Missing ImageRenderer accessors'):
            check()

    def test_helpers_and_overload_drift(self):
        records = [dict(name=name, id=str(i), status='available', declaration=decl)
                   for i, (name, decl) in enumerate(image_renderer.MEMBERS.items())]
        emitter = SimpleNamespace(swift=[], managed=[], wrappers={}, report=[], specializations=[])
        image_renderer.append(emitter, records)
        self.assertEqual({r['name'] for r in emitter.report}, set(image_renderer.MEMBERS))
        self.assertTrue(all(r['id'].startswith('helper:') for r in emitter.specializations))
        self.assertIn('scoped ImageRenderPass pass', emitter.managed[0])
        self.assertIn('withoutActuallyEscaping', '\n'.join(emitter.swift))
        records[0]['declaration'] += ' async'
        with self.assertRaisesRegex(ValueError, 'Review SwiftUI signature'):
            image_renderer.append(emitter, records)
