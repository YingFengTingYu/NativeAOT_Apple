import copy
import unittest
from types import SimpleNamespace
import reality_ik as ik


class IKTests(unittest.TestCase):
    def test_exact_dispatch_and_crossed_setter(self):
        stem = 's:17RealityFoundation5IKRigV21ConstraintsCollectionVyAC10ConstraintVSgSScip'
        native = '$s' + stem[2:-1]
        key = 'RealityKit:' + stem
        row = dict(name='IKRig.ConstraintsCollection.subscript(_:)', module='RealityKit',
                   status='swift-wrapper', id=stem, imports={'get': {'entryPoint': 'r'}, 'set': {'entryPoint': 'w'}})
        refs = {name: f' = function_ref @{native}{suffix} : ' for name, suffix in [('r', 'g'), ('w', 's')]}
        calls = ik.audit(refs, set(refs), [row])
        ik.verify({key: row}, calls)
        bad = copy.deepcopy(calls)
        bad[key]['ikCalls']['set']['target'] = native + 'g'
        with self.assertRaises(ValueError):
            ik.verify({key: row}, bad)
        with self.assertRaises(ValueError):
            ik.audit(dict(refs, w=refs['r']), set(refs), [row])

    def test_shape_and_ownership(self):
        for owner, element in ik.OWNERS.items():
            output = SimpleNamespace(swift=[], managed=[], report=[], wrappers={})
            for kind, member, _ in ik.signatures(owner):
                row = dict(name=owner + '.' + member, status='introduced-later', introduced='2.0.0', id=kind)
                ik.project(output, owner, element, row, kind)
            self.assertEqual(len(output.report), 3 if owner.endswith('SolverCollection') else 4)
            self.assertTrue(all(floor == '2.0.0' for _, _, floor in output.wrappers.values()))
            text = '\n'.join(output.swift)
            self.assertIn('guard list.indices.contains(position)', text)
            self.assertIn('guard box.value.indices.contains(position)', text)
            self.assertIn('vsbBorrow(id, RealityKit.' + ik.identifier(element) + '.self)', text)

    def test_decl_and_overload_drift(self):
        rows = [dict(name='C', declaration='typealias Index = UInt', status='available')]
        for candidates in [rows, rows * 2, []]:
            with self.assertRaises(ValueError):
                ik.find(candidates, 'C', 'typealias Index = Int')
        with self.assertRaises(ValueError):
            ik.find(rows * 2, 'C', rows[0]['declaration'])
