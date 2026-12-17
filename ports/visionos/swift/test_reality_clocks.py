import unittest
from unittest.mock import patch

from emit import Emitter
from mesh_audit import mesh_calls
from reality_clocks import MEMBERS, append


class RealityClocks(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(name=name, kind=kind, declaration=signature, status='available', id='s:' + name)
                     for name, (kind, signature, _, _) in MEMBERS.items()]

    def test_read_and_write_roles(self):
        emitter = Emitter('Bridge', {})
        append(emitter, self.rows)
        self.assertEqual(len(emitter.wrappers), 5)
        rows = {r['name']: r for r in emitter.report}
        self.assertEqual(set(rows['Scene.timebase']['imports']), {'get'})
        self.assertEqual(set(rows['Entity.defaultAnimationClock']['imports']), {'get', 'set'})
        calls = {r['imports']['call']['method'] for r in emitter.report if r['managed'].endswith('.PlayAnimation')}
        self.assertEqual(calls, {'vsbplayanimation', 'vsbplayhandoff'})

    def test_exact_clock_type_and_playback_overload(self):
        for old, new in [('CMClockOrTimebase?', 'CMTimebase?'), ('handoffType:', 'handoff:'),
                         ('CMTimebase { get }', 'CMTimebase { get set }')]:
            rows = [dict(row, declaration=row['declaration'].replace(old, new)) for row in self.rows]
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, 'Expected one RealityKit'):
                append(Emitter('Bridge', {}), rows)

    def test_dispatch_checks_each_accessor(self):
        row = dict(module='RealityKit', name='Entity.defaultAnimationClock', status='swift-wrapper',
                   id='s:17RealityFoundationClockvp',
                   imports={'get': dict(entryPoint='$sGet'), 'set': dict(entryPoint='$sSet')})
        functions = {'$sGet': '%0 = function_ref @$s17RealityFoundationClockvg : impl',
                     '$sSet': '%0 = function_ref @$s17RealityFoundationClockvs : impl'}
        with patch('mesh_audit.signatures_for', lambda names: {n: n for n in names}):
            evidence = mesh_calls(functions, set(functions), [row])
            self.assertEqual(set(evidence['RealityKit:' + row['id']]['sceneCalls']), {'get', 'set'})
            functions['$sSet'] = functions['$sGet']
            with self.assertRaisesRegex(ValueError, 'Unexpected scene dispatch'):
                mesh_calls(functions, set(functions), [row])
