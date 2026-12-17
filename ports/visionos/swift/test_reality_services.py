from copy import deepcopy
import unittest

from emit import Emitter
from reality_services import MEMBERS, append
from reality_templates import append_members


class SceneServices(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(name=name, kind=kind, declaration=sig, id='s:' + name,
                          introduced='26.0.0' if 'Service' not in name else '1.0.0',
                          status='introduced-later' if 'Service' not in name else 'available')
                     for name, (kind, sig, _, _) in MEMBERS.items()]

    def test_guards_follow_opaque_type_and_initializer(self):
        emitter = Emitter('Bridge', {})
        append(emitter, self.rows)
        self.assertEqual(len(emitter.wrappers), 4)
        native = emitter.swift[1]
        self.assertNotIn('@available(visionOS @', native)
        self.assertIn('@available(visionOS 26.0.0, *)\nprivate struct VSBSceneAncestor', native)
        self.assertIn('/*available:vsbsceneancestor*/public sealed class SceneAncestorSpace', emitter.managed[1])
        self.assertEqual(set(emitter.report[1]['imports']), {'get', 'set'})

    def test_new_deployment_floor(self):
        emitter = Emitter('Bridge', {})
        append(emitter, [dict(row, status='available') for row in self.rows])
        self.assertNotIn('@available(visionOS', emitter.swift[1])

    def test_require_all_accessors_and_exact_opaque_declaration(self):
        incomplete = deepcopy(MEMBERS)
        del incomplete['Scene.synchronizationService'][-1]['set']
        with self.assertRaisesRegex(ValueError, 'Incomplete RealityKit projection'):
            append_members(Emitter('Bridge', {}), self.rows, 'SceneServices', incomplete)
        self.rows[0]['declaration'] = self.rows[0]['declaration'].replace('some ', 'any ')
        with self.assertRaisesRegex(ValueError, 'Expected one RealityKit'):
            append(Emitter('Bridge', {}), self.rows)

    def test_sync_dispatch_requires_typed_slot_and_applied_register(self):
        from mesh_audit import synchronization_calls, synchronization_slot
        for role in ('get', 'set'):
            slot = synchronization_slot(role)
            body = (f"%5 = class_method %3, {slot['call']} : {slot['methodType']}, $@convention(method) ...\n"
                    "%6 = apply %5(%3) : ...")
            self.assertEqual(list(synchronization_calls(body, role)), [slot])
            for bad in (body.replace('apply %5', 'apply %51'), body.replace('any ', 'some '),
                        body.replace('Service!', 'Other!'), body.replace('class_method', 'witness_method')):
                self.assertFalse(list(synchronization_calls(bad, role)))
