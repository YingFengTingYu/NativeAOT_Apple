import unittest

import spatial_simd as simd


class SimdProjectionTests(unittest.TestCase):
    def test_precision_is_part_of_the_symbol(self):
        row = dict(status='available', name='SIMD3.init(_:)', kind='init', declaration='init(_ point: Point3D)',
                   parameters=['Point3D'], id='s:s5SIMD3V7SpatialSfRszrlEyABySfGSo9SPPoint3Dacfc')
        self.assertEqual(simd.shape(row), ('convert', 'Point3D', 'SIMD3<Float>'))
        self.assertIsNone(simd.shape(dict(row, id=row['id'].replace('SfRsz', 'SiRsz'))))
        self.assertIsNone(simd.shape(dict(row, status='unavailable')))

    def test_packed_input_and_axis_are_distinct(self):
        row = dict(status='introduced-later', name='RotationAxis3DFloat.init(_:)', kind='init',
                   declaration='init(_ source: simd_packed_float4)', parameters=['simd_packed_float4'])
        self.assertEqual(simd.shape(row), ('packed', 'RotationAxis3DFloat', 'simd_float4'))
        prop = dict(row, kind='property', name='RotationAxis3DFloat.x', declaration='var x: Float { get set }')
        self.assertEqual(simd.shape(prop), ('axis', 'RotationAxis3DFloat', 'x'))
        self.assertIsNone(simd.shape(dict(prop, kind='type.property')))

    def test_wrong_precision_and_missing_symbol_fail_closed(self):
        row = dict(module='Spatial', status='swift-wrapper', id='s:s5SIMD3V7SpatialSfRszrlEyABySfGSo9SPPoint3Dacfc',
                   imports={'call': dict(entryPoint='entry', method='vsbspatialvalue1')})
        call = 'function_ref @$s' + row['id'][2:-1] + 'C '
        simd.verify_calls({'entry': call}, {'entry'}, [row])
        for body in (call.replace('SfRsz', 'SdRsz'), call + call, ''):
            with self.assertRaisesRegex(ValueError, 'Spatial conversion'):
                simd.verify_calls({'entry': body}, {'entry'}, [row])
