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
        owners = [dict(name=t, kind='struct', generic=True, animationValues=['Float'], path=[t], status='available',
                       declaration=f'struct {t}<Value> where Value : AnimatableData') for t in animation.OWNERS]
        row = dict(path=['SampledAnimation', 'init(frames:)'], name='SampledAnimation.init(frames:)',
                   id='symbol', kind='init', generic=True, animationValues=['Float'], status='available',
                   parameters=['[Value]', 'Value?'], result='Void')
        unknown = dict(row, animationValues=[])
        result, types = animation.project(owners + [row, unknown], ['Other'])
        self.assertIn('FloatSampledAnimation', types)
        self.assertEqual(result[-2]['parameters'], ['[Float]', 'Float?'])
        self.assertEqual(result[-2]['id'], 'symbol')
        self.assertEqual(result[-2]['swift_result'], 'SampledAnimation<Float>')
        self.assertEqual(result[-1], unknown)
        with self.assertRaises(ValueError):
            animation.project(owners[:-1], [])

    def test_precise_identity_and_nominal_simd_lanes(self):
        for value, (precise, _) in animation.VALUES.items():
            c = dict(lhs='Value', kind='sameType', rhs=value, rhsPrecise=precise)
            symbol = dict(swiftExtension=dict(constraints=[c]))
            self.assertEqual([v for v in animation.VALUES if animation.constraints(symbol, v)], [value])
            c['rhsPrecise'] = 's:s5SIMD5V'
            self.assertFalse(any(animation.constraints(symbol, v) for v in animation.VALUES))
        with self.assertRaises(ValueError):
            animation.project([], [], ['Float', 'Float'])

    def test_shared_constructor_is_a_helper_and_specific_getter_keeps_its_id(self):
        values = ['Float', 'Double']
        owners = [dict(name=t, kind='struct', generic=True, animationValues=values, path=[t], status='available',
                       declaration=f'struct {t}<Value> where Value : AnimatableData') for t in animation.OWNERS]
        constructor = dict(path=['SampledAnimation', 'init(frames:)'], name='SampledAnimation.init(frames:)',
                           id='generic', kind='init', generic=True, animationValues=values, status='available',
                           parameters=['[Value]'], result='Void')
        frames = dict(constructor, name='SampledAnimation.frames', path=['SampledAnimation', 'frames'],
                      id='constrained', animationValues=['Double'], kind='property', parameters=[], result='[Double]')
        helpers = set()
        result, types = animation.project(owners + [constructor, frames], [], values, helpers)
        self.assertIn('DoubleSampledAnimation', types)
        self.assertNotIn('DoubleFromToByAction', types)
        self.assertEqual(helpers, {'DoubleSampledAnimation.init(frames:)'})
        self.assertEqual(result[-2]['parameters'], ['[Double]'])
        self.assertEqual(result[-1]['id'], 'constrained')
        self.assertEqual(result[-1]['animationValue'], 'Double')
        self.assertEqual([row['id'] for row in result if row['kind'] == 'init' and row['id'] not in helpers], ['generic'])

    def test_joint_timing_alias_requires_matching_initializer_and_tail(self):
        symbol = 's:17RealityFoundation17FromToByAnimationVAA0F14TimingFunctionVSdSgA13_A13_S2dSftcfc'
        expected = '$s17RealityFoundation17FromToByAnimationV0A3Kit0F14TimingFunctionVSdSgA14_A14_S2dSftcfC'
        self.assertIn(expected, animation.targets('FromToByAnimation.init(jointNames:)', symbol))
        self.assertNotIn(expected, animation.targets('FromToByAnimation.init(weightNames:)', symbol))

    def test_timing_alias_preserves_optional_and_labels(self):
        symbol = 's:17RealityFoundation14FromToByActionV4from2by6timing10isAdditiveACyxGxSg_xAA23AnimationTimingFunctionVSbtcfc'
        legacy = '$s17RealityFoundation14FromToByActionV4from2by6timing10isAdditiveACyxGxSg_x0A3Kit23AnimationTimingFunctionVSbtcfC'
        targets = animation.targets('FromToByAction.init(from:by:timing:isAdditive:)', symbol)
        self.assertIn(legacy, targets)
        self.assertNotIn(legacy.replace('2by', '2to'), targets)
        self.assertNotIn(legacy.replace('xSg', 'x'), targets)
