"""Keep layout effects, visibility IDs and exact constructor checks separate."""
import unittest

import modifier_audit
from test_projection import item
import visual_effects as ui


class VisualEffectTests(unittest.TestCase):
    def test_sendable_geometry_callbacks_are_not_interchangeable(self):
        signature = '@Sendable (EmptyVisualEffect, GeometryProxy) -> some VisualEffect'
        row = item(['View', 'visualEffect(_:)'], 'method',
                   f'nonisolated func visualEffect(_ effect: @escaping {signature}) -> some View',
                   'some View', [signature])
        row['generic'] = True
        lowered = ui.lower(row)
        self.assertEqual(lowered['effect'], ('Func<GeometryProxy, VisualEffectValues>', 1))
        for other in (dict(row, parameters=[signature.replace('GeometryProxy', 'GeometryProxy3D')]),
                      dict(row, declaration=row['declaration'].replace('@escaping ', '')),
                      dict(row, parameters=[signature.removeprefix('@Sendable ')]),
                      dict(row, declaration=row['declaration'] + ' where Self : Equatable')):
            self.assertIs(ui.lower(other), other)

    def test_visibility_ids_require_hashable_and_an_array(self):
        row = item(['View', 'onScrollTargetVisibilityChange(idType:threshold:_:)'], 'method',
                   'nonisolated func onScrollTargetVisibilityChange<ID>(idType: ID.Type, threshold: Double = 0.5, '
                   '_ action: @escaping ([ID]) -> Void) -> some View where ID : Hashable',
                   'some View', ['ID.Type', 'Double', '([ID]) -> Void'])
        row['generic'] = True
        self.assertTrue(ui.lower(row)['visible_ids'])
        for other in (dict(row, parameters=['ID.Type', 'Double', '(ID) -> Void']),
                      dict(row, declaration=row['declaration'].replace('Hashable', 'Codable'))):
            self.assertIs(ui.lower(other), other)

    def test_foreach_accepts_only_the_unconstrained_extension_spelling(self):
        identifier = 's:7SwiftUI7ForEachV_2id7contentACyxq_q0_Gx_s7KeyPathCy7ElementQzq_Gq0_AJctcfc'
        extension = '$s7SwiftUI7ForEachVAAE_2id7contentACyxq_q0_Gx_s7KeyPathCy7ElementQzq_Gq0_AJctcfC'
        self.assertEqual(modifier_audit.constructor_targets('ForEach.init(_:id:content:)', identifier),
                         {'$s' + identifier[2:-1] + 'C', extension})
        self.assertNotIn(extension, modifier_audit.constructor_targets('ForEach.init(_:content:)', identifier))
        with self.assertRaises(ValueError):
            modifier_audit.constructor_targets('ForEach.init(_:id:content:)', identifier.removesuffix('fc'))
