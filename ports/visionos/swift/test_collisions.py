"""Swift initializer collisions are diagnostic only, never additional coverage."""
from copy import deepcopy
import unittest

from check_collisions import inspect_calls


class CollisionTests(unittest.TestCase):
    def setUp(self):
        self.inventory = [
            dict(id='s:Onecfc', name='Example.init(x:)', kind='init', parameters=['Int'], declaration='init(x: Int)'),
            dict(id='s:Twocfc', name='Example.init(x:)', kind='init', parameters=['Int'], declaration='init(x: Int = 0)'),
        ]
        self.rows = [dict(self.inventory[0], module='Spatial', status='name-collision'),
                     dict(self.inventory[1], module='Spatial', status='swift-wrapper', managed='Example.CreateX',
                          imports={'call': dict(entryPoint='$sEntry')})]

    def verify(self, *calls):
        body = '\n'.join('%0 = function_ref @' + target + ' : impl' for target in calls)
        report = inspect_calls(self.rows, self.inventory, {'$sEntry': body}, {'$sEntry'})
        return report['Spatial:s:Onecfc']['outcome']

    def test_memberwise_storage_requires_unmodified_field_order(self):
        from check_collisions import storage_probe, storage_evidence
        probe = storage_probe(dict(name='Ray3D.init(origin:direction:)', parameters=['Point3D', 'Vector3D']), 7)
        self.assertIn('Ray3D(origin: value0, direction: value1)', probe)
        for row in [dict(name='Ray3D.init(origin:direction:)', parameters=['Point3D']),
                    dict(name='Ray3D.init(origin:)', parameters=['Point3D?'])]:
            self.assertIsNone(storage_probe(row, 0))
        body = '%3 = struct $Ray3D (%0, %1)\nreturn %3'
        self.assertEqual(storage_evidence(body, 'Ray3D', 2), 'memberwise')
        for bad in (body.replace('%0, %1', '%1, %0'), body.replace('return %3', 'return %0'),
                    '%2 = apply %0(%1)\n' + body, body.replace('Ray3D', 'Other')):
            self.assertEqual(storage_evidence(bad, 'Ray3D', 2), 'unresolved')

    def test_zero_initialization_must_be_returned_unchanged(self):
        from check_collisions import storage_probe, storage_evidence
        probe = storage_probe(dict(name='Rotation3D.init()', parameters=[]), 8)
        self.assertIn('-> Rotation3D { Rotation3D() }', probe)
        body = """%1 = alloc_box ${ var Rotation3D }, var, name "self"
%2 = mark_uninitialized [rootself] %1
%3 = begin_borrow [var_decl] %2
%4 = project_box %3, 0
%5 = builtin "zeroInitializer"() : $Rotation3D
%6 = begin_access [modify] [unknown] %4
assign %5 to %6
end_access %6
%9 = load [trivial] %4
end_borrow %3
destroy_value %2
return %9"""
        self.assertEqual(storage_evidence(body, 'Rotation3D', 0), 'zero-initialized')
        for bad in (body.replace('assign %5', 'assign %1'), body.replace('return %9', 'return %2'),
                    body.replace('trivial] %4', 'trivial] %3'), body.replace('zeroInitializer', 'identity')):
            self.assertEqual(storage_evidence(bad, 'Rotation3D', 0), 'unresolved')

    def test_calls_do_not_change_the_inventory(self):
        rows = deepcopy(self.rows)
        self.assertEqual(self.verify('$sOnecfC'), 'pending-symbol')
        self.assertEqual(self.verify('$sTwocfC'), 'mapped-symbol')
        self.assertEqual(self.rows, rows)

    def test_unlinked_ambiguous_and_other_overloads(self):
        with self.assertRaisesRegex(ValueError, 'Missing compiled wrapper'):
            inspect_calls(self.rows, self.inventory, {'$sEntry': ''}, set())
        self.assertEqual(self.verify('$sTwocfC', '$sOnecfC'), 'unresolved')
        self.assertEqual(self.verify('$sOther'), 'unresolved')
        self.inventory[1]['parameters'] = ['UInt']
        self.assertEqual(self.verify('$sOnecfC'), 'unresolved')
