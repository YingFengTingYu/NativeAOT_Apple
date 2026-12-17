import unittest

from spatial_input import verify, target, audit


class SpatialInputTests(unittest.TestCase):
    def setUp(self):
        self.symbol = 's:7SwiftUI22SpatialEventCollectionVyAC0D0VAC5IndexVcip'
        self.key = 'SwiftUI:' + self.symbol
        self.row = dict(module='SwiftUI', id=self.symbol, name='SpatialEventCollection.subscript(_:)',
                        managed='SwiftBindings.SwiftUI.SpatialEventCollection.Item', status='swift-wrapper',
                        imports={'get': dict(method='vsbspatialposition', entryPoint='$sPosition')})
        self.decl = {'declaration': 'subscript(position: SpatialEventCollection.Index) -> SpatialEventCollection.Event { get }'}

    def test_indexer_needs_the_correct_subscript_not_just_a_getter(self):
        getter = '$s7SwiftUI22SpatialEventCollectionVyAC0D0VAC5IndexVcig'
        sil = {'$sPosition': '  %0 = function_ref @' + getter + ' : function'}
        proof = audit(sil, {'$sPosition'}, [self.row])
        decl = {**self.decl, **proof[self.key]}
        verify({self.key: self.row}, {self.key: decl})
        with self.assertRaises(ValueError):
            audit(sil, set(), [self.row])
        with self.assertRaises(ValueError):
            audit({'$sPosition': sil['$sPosition'].replace('5IndexVcig', '2IDVcig')}, {'$sPosition'}, [self.row])
        decl['declaration'] = 'subscript(index: SpatialEventCollection.Event.ID) -> SpatialEventCollection.Event? { get }'
        with self.assertRaises(ValueError):
            verify({self.key: self.row}, {self.key: decl})

    def test_targeted_entity_needs_both_accessors(self):
        symbol = 's:7SwiftUI22SpatialEventCollectionV0D0V14targetedEntity17RealityFoundation0G0CSgvp'
        for token, role, suffix in [('vsbspatialtarget', 'get', 'vg'), ('vsbsetspatialtarget', 'set', 'vs')]:
            self.assertEqual(target(symbol, token, role),
                             '$s7SwiftUI22SpatialEventCollectionV0D0V14targetedEntity10RealityKit0G0CSg' + suffix)
        with self.assertRaises(ValueError):
            target(symbol, 'vsbspatialtarget', 'call')
