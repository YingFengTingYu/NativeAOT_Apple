import unittest

import reality_animation as animation


class Animations(unittest.TestCase):
    def test_constraints_are_not_inferred_from_overload_names(self):
        def accepts(name, precise):
            c = dict(lhs='Value', kind='sameType', rhs=name, rhsPrecise=precise)
            return animation.constraints(dict(swiftExtension=dict(constraints=[c])))
        self.assertTrue(accepts('Float', 's:Sf'))
        self.assertFalse(accepts('Float', 's:Sd'))
        self.assertFalse(accepts('Double', 's:Sd'))
        self.assertFalse(accepts('JointTransforms', 's:17RealityFoundation15JointTransformsV'))
        extra = dict(name='Other', index=1, depth=0)
        self.assertFalse(animation.constraints(dict(swiftGenerics=dict(parameters=[extra]))))

    def test_specialize_only_supported_members(self):
        owners = [dict(name=t, kind='struct', generic=True, floatAnimation=True, path=[t], status='available',
                       declaration=f'struct {t}<Value> where Value : AnimatableData') for t in animation.OWNERS]
        row = dict(path=['SampledAnimation', 'init(frames:)'], name='SampledAnimation.init(frames:)',
                   id='symbol', kind='init', generic=True, floatAnimation=True, status='available',
                   parameters=['[Value]', 'Value?'], result='Void')
        unknown = dict(row, floatAnimation=False)
        result, types = animation.project(owners + [row, unknown], ['Other'])
        self.assertIn('FloatSampledAnimation', types)
        self.assertEqual(result[-2]['parameters'], ['[Float]', 'Float?'])
        self.assertEqual(result[-2]['id'], 'symbol')
        self.assertEqual(result[-2]['swift_result'], 'SampledAnimation<Float>')
        self.assertEqual(result[-1], unknown)
        with self.assertRaises(ValueError):
            animation.project(owners[:-1], [])

    def test_timing_alias_preserves_optional_and_labels(self):
        symbol = 's:17RealityFoundation14FromToByActionV4from2by6timing10isAdditiveACyxGxSg_xAA23AnimationTimingFunctionVSbtcfc'
        legacy = '$s17RealityFoundation14FromToByActionV4from2by6timing10isAdditiveACyxGxSg_x0A3Kit23AnimationTimingFunctionVSbtcfC'
        targets = animation.targets('FromToByAction.init(from:by:timing:isAdditive:)', symbol)
        self.assertIn(legacy, targets)
        self.assertNotIn(legacy.replace('2by', '2to'), targets)
        self.assertNotIn(legacy.replace('xSg', 'x'), targets)
