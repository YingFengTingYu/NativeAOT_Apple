import unittest
from unittest.mock import patch

from emit import Emitter
from mesh_audit import mesh_calls
from reality_motion import MEMBERS, MOTION, PARAMETERS, append


class EntityMotion(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(name=name, kind=kind, declaration=sig, id='s:' + name, status='available')
                     for name, (kind, sig, _, _) in MEMBERS.items()]

    def test_native_roles_match_callbacks_and_generic_accessors(self):
        emitter = Emitter('Bridge', {})
        append(emitter, self.rows)
        self.assertEqual(len(emitter.wrappers), 3)
        entries = {row['name']: set(row['imports']) for row in emitter.report}
        self.assertEqual(entries, {MOTION: {'call'}, PARAMETERS: {'get', 'set'}})

    def test_changed_parameter_constraint_and_callback_rejected(self):
        for old, new in [('BindableData', 'Codable'), ('{ get set }', '{ get }'),
                         ('CollisionFlags', 'UInt8'), ('collisionHandler:', 'onContact:')]:
            rows = [dict(row, declaration=row['declaration'].replace(old, new)) for row in self.rows]
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, 'Expected one RealityKit'):
                append(Emitter('Bridge', {}), rows)

    def test_subscript_calls_must_use_correct_getter_and_setter(self):
        row = dict(module='RealityKit', name=PARAMETERS, status='swift-wrapper', id='s:17RealityFoundationTestip',
                   imports={'get': dict(entryPoint='$sGet'), 'set': dict(entryPoint='$sSet')})
        functions = {'$sGet': '%0 = function_ref @$sGetRead : func',
                     '$sGetRead': '%1 = function_ref @$s17RealityFoundationTestig : getter',
                     '$sSet': '%0 = function_ref @$sSetWrite : func',
                     '$sSetWrite': '%1 = function_ref @$s17RealityFoundationTestis : setter'}
        with patch('mesh_audit.signatures_for', lambda names: {n: n for n in names}):
            proof = mesh_calls(functions, set(functions), [row])['RealityKit:' + row['id']]['sceneCalls']
            self.assertEqual(proof['get']['body'], '$sGetRead')
            self.assertEqual(proof['set']['body'], '$sSetWrite')
            functions['$sSetWrite'] = functions['$sGetRead']
            with self.assertRaisesRegex(ValueError, 'Unexpected scene dispatch'):
                mesh_calls(functions, set(functions), [row])
