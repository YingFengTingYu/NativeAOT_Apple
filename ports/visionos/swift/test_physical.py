import unittest
from types import SimpleNamespace
from unittest.mock import patch

import physical
from emit import HARMONICS, HARMONIC_TYPES, cs_type
from generate import decorate_managed


class DeviceOnlySwift(unittest.TestCase):
    def test_require_exact_physical_member_and_no_simulator_mapping(self):
        pinned = physical.baseline()
        self.assertTrue(pinned)
        self.assertEqual(physical.require_surface(pinned, True), {})
        key = next(iter(pinned))
        with self.assertRaisesRegex(ValueError, 'Missing or renamed'):
            physical.require_surface({**pinned, key: 'Wrong'}, True)
        with self.assertRaisesRegex(ValueError, 'counted for simulator'):
            physical.require_surface(pinned, False)

    def test_only_rejection_path_on_simulator(self):
        row = dict(module='RealityKit', name='GaussianSplatResource.sortingMode', id='s:mode', managed='Resource.SortingMode',
                   status='swift-wrapper', requires='27.0.0', imports={'get': {'method': 'vsbtest'}})
        e = SimpleNamespace(report=[row], specializations=[], wrappers={0: ('vsbtest', row, '27.0.0')},
                            swift=['public func vsbtest() -> Int { return 13 }'],
                            managed=['/*available:vsbtest*/public int Mode { get { /*guard:vsbtest*/return vsbtest(); } }'])
        with patch('physical.baseline', return_value={'RealityKit:s:mode': row['managed']}):
            physical.guard(e, SimpleNamespace(sdk='xrsimulator'), {'deviceOnlyTypes': ['GaussianSplatResource']})
        self.assertEqual(e.report, [])
        self.assertEqual(e.specializations[0]['targetGuardFor'], 'RealityKit:s:mode')
        self.assertNotIn('return 13', e.swift[0])
        cs = decorate_managed(e, {'vsbtest': 'global::VisionOS.Platform.Require(27, 0, 0); '})
        self.assertIn('UnsupportedSimulator("visionos")', cs)
        self.assertLess(cs.index('PhysicalDevice.Require'), cs.index('Platform.Require'))
        self.assertLess(cs.index('Platform.Require'), cs.index('return vsbtest'))

    def test_harmonic_tuple_preserves_field_order(self):
        self.assertEqual(cs_type(HARMONICS), '(GaussianSplatResourceBufferDescriptor, GaussianSplatResourceSphericalHarmonicDegree)')
        self.assertEqual(len(HARMONIC_TYPES), 2)
