"""Require compiler proof for Spatial constructor pairs and leave ambiguous cases pending."""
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


class SpatialStorageTests(unittest.TestCase):
    def test_parameters_and_declaring_module_select_different_factories(self):
        from spatial_storage import projection
        row = dict(kind='init', path=['Ray3D', 'init(origin:direction:)'],
                   id='s:So7SPRay3Da6origin9directionABSo9SPPoint3Da_So10SPVector3Datcfc',
                   parameters=['Point3D', 'Vector3D'])
        native = projection(row)
        self.assertEqual(native['origin'], 'storage')
        self.assertEqual(native['member'], 'CreateStored')
        self.assertEqual(native['function'], 'storedRay')
        extended = dict(row, id=row['id'].replace('a6origin', 'a7SpatialE6origin'))
        self.assertEqual(projection(extended), {'origin': 'overlay'})
        for bad in (dict(row, id='s:anotherModule'), dict(row, generic=True),
                    dict(row, parameters=['Point3DFloat', 'Vector3DFloat']),
                    dict(row, path=['Ray3D', 'init(direction:origin:)'])):
            self.assertIsNone(projection(bad))

    def test_unguarded_or_unpaired_storage_is_not_credited(self):
        from spatial_storage import verify_pairs
        native = dict(kind='init', path=['Rotation3D', 'init()'], parameters=[],
                      name='Rotation3D.init()', id='s:So12SPRotation3DaABycfc')
        row = dict(native, module='Spatial', status='swift-wrapper', imports={},
                   spatialInit=dict(origin='storage', function='zeroRotation', member='CreateZeroed', minimum=None))
        with self.assertRaisesRegex(ValueError, 'pair'):
            verify_pairs(None, [row], [native], '', {}, set())
        for change in [dict(minimum='2.0.0'), dict(function='zeroAffine'), dict(origin='overlay')]:
            invalid = dict(row, spatialInit=dict(row['spatialInit'], **change))
            with self.assertRaisesRegex(ValueError, 'Unexpected Spatial'):
                verify_pairs(None, [invalid], [native], '', {}, set())

    def test_quaternion_requires_the_union_initializer_and_unchanged_input(self):
        from check_collisions import quaternion_store
        from spatial_storage import QUATERNION, projection
        row = dict(id=QUATERNION, kind='init', path=['Rotation3D', 'init(quaternion:)'],
                   parameters=['simd_quatd'])
        self.assertEqual(projection(row), dict(member='CreateQuaternion', origin='storage', function='storedRotation'))
        for bad in [dict(row, id=QUATERNION.replace('a10quaternion', 'a7SpatialE10quaternion')),
                    dict(row, parameters=['simd_quatf']), dict(row, path=['Rotation3D', 'init(_:)'])]:
            self.assertIsNone(projection(bad))
        body = """bb0(%0 : $simd_quatd):
%2 = alloc_stack [var_decl] $Rotation3D
%3 = unchecked_addr_cast %2 to $*simd_quatd
store %0 to %3
%5 = load %2
dealloc_stack %2
return %5"""
        self.assertTrue(quaternion_store(body))
        for src, dst in [('store %0', 'store %4'), ('to %3', 'to %8'), ('load %2', 'load %7'),
                         ('return %5', 'return %0'), ('quatd', 'quatf'), ('Rotation3D', 'Other')]:
            self.assertFalse(quaternion_store(body.replace(src, dst)))
