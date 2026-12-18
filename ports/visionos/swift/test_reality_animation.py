import unittest

import reality_animation as animation


class Animations(unittest.TestCase):
    def test_nested_operation_requires_both_constraints(self):
        shapes = {owner: dict(kind='struct', animationValues=['JointTransforms'])
                  for owner in animation.JOINT_BOXES}
        self.assertEqual(animation.joint_owner(animation.MOTION, shapes), 'JointRootMotionOptions')
        for owner in shapes:
            wrong = dict(shapes)
            wrong[owner] = dict(kind='struct', animationValues=['Float', 'JointTransforms'])
            with self.assertRaisesRegex(ValueError, 'Unverified JointTransforms'):
                animation.joint_owner(animation.SKELETAL, wrong)
        self.assertIsNone(animation.joint_scope(dict(name='SampledAnimation.frames')))

    def test_sequence_validates_param_depth_and_precise_element_identity(self):
        for owner, (element, precise) in animation.SEQUENCES.items():
            parameter = dict(name='S', depth=0, index=0)
            eq = dict(kind='sameType', lhs='S.Element', rhs=element, rhsPrecise=precise)
            generic = dict(parameters=[parameter], constraints=[
                dict(kind='conformance', lhs='S', rhs='Sequence', rhsPrecise='s:ST'), eq])
            source = dict(swiftGenerics=generic)
            self.assertEqual(animation.sequence_element(source, owner), element)
            parameter['depth'] = 1
            self.assertIsNone(animation.sequence_element(source, owner))
            parameter['depth'] = 0
            eq['rhsPrecise'] = 's:unrelated'
            self.assertIsNone(animation.sequence_element(source, owner))

    def test_joint_sequence_accepts_only_the_original_transform_module(self):
        key = 's:17RealityFoundation15JointTransformsVyACxcSTRzAA9TransformV7ElementRtzlufc'
        targets = animation.targets('JointTransforms.init(_:)', key)
        self.assertEqual(targets, {'$s17RealityFoundation15JointTransformsVyACxcSTRzAA9TransformV7ElementRtzlufC',
                                   '$s17RealityFoundation15JointTransformsVyACxcSTRz0A3Kit9TransformV7ElementRtzlufC'})

    def test_sequence_declines_a_parameterized_overload(self):
        bad = dict(name='BlendShapeWeights.init(_:)', sequenceElement='Float',
                   path=['BlendShapeWeights', 'init(_:)'], parameters=['S', 'Double'])
        with self.assertRaisesRegex(ValueError, 'Unexpected generic sequence'):
            list(animation.sequences([bad]))

    def test_entity_action_requires_real_conformance_and_exact_associated_type(self):
        params = dict(parameters=[dict(name='ActionType', index=0, depth=0)],
                      constraints=[dict(kind='conformance', lhs='ActionType',
                                        rhs='EntityAction', rhsPrecise=animation.ACTION_ID)])
        self.assertTrue(animation.action_constraint(dict(swiftGenerics=params)))
        params['constraints'][0]['rhsPrecise'] = 's:SomeOtherModule12EntityActionP'
        self.assertFalse(animation.action_constraint(dict(swiftGenerics=params)))
        self.assertFalse(animation.action_constraint(dict(kind={'identifier': 'swift.init'})))
        self.assertFalse(animation.action_constraint(dict(swiftExtension={'constraints': [{}]})))

    def test_only_optional_never_can_default_the_event_parameter(self):
        def item(name, decl, **kwargs):
            return dict(name=name, path=name.split('.'), declaration=decl, status='introduced-later', **kwargs)
        value = animation.ENABLE
        rows = [item(value, 'struct ' + value, id=animation.ENABLE_ID, entityAction=True),
                item(value + '.EventParameterType', 'typealias EventParameterType = Never'),
                item('ActionAnimation.EventDefinitionType',
                     'typealias EventDefinitionType = ActionEventDefinition<ActionType>')]
        for owner in animation.ACTION_OWNERS:
            rows.append(item(owner, 'struct ' + owner + '<ActionType> where ActionType : EntityAction',
                             kind='struct', actionConstraint=True))
        param = 'ActionEventDefinition<ActionType>.EventParameterType?'
        rows += [item('ActionEventDefinition.init(startTime:duration:parameter:)',
                      'init(startTime: TimeInterval, duration: TimeInterval, parameter: ' + param + ' = nil)',
                      kind='init', id='ctor', result='Void', actionConstraint=True,
                      parameters=['TimeInterval', 'TimeInterval', param]),
                 item('ActionEventDefinition.parameter', 'var parameter: ' + param,
                      kind='property', result=param, actionConstraint=True, parameters=[])]
        result, types = animation.actions(rows, [value], value)
        self.assertEqual(result[-2]['id'], 'ctor')
        self.assertEqual(result[-2]['parameters'], ['TimeInterval', 'TimeInterval'])
        self.assertEqual(result[-2]['path'][-1], 'init(startTime:duration:)')
        self.assertIs(result[-1], rows[-1])
        self.assertEqual(len(types), 3)
        rows[1]['declaration'] = 'typealias EventParameterType = String'
        with self.assertRaises(ValueError):
            animation.actions(rows, [value], value)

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

    def test_blend_protocols_keep_identity_and_availability(self):
        from types import SimpleNamespace
        emitter = SimpleNamespace(swift=[], managed=[], wrappers={})
        types = sorted(animation.NODES | {'FloatBlendTreeAnimation', 'AnimationResource'})
        rows = [dict(path=[k], name=k, kind='protocol' if k in animation.PROTOCOLS else 'struct',
                     generic=False, status='available') for k in sorted(set(types) | animation.PROTOCOLS)]
        member = dict(path=['BlendTreeBlendNode', 'sources'], id='original', name='BlendTreeBlendNode.sources',
                      generic=False, parameters=[], result='[any BlendTreeNode]')
        unavailable = dict(member, generic=True)
        projected, owners = animation.blends(emitter, rows + [member, unavailable], types)
        self.assertEqual(set(owners), set(types) | animation.PROTOCOLS)
        self.assertEqual(projected[-2], dict(member, result='[BlendTreeNode]'))
        self.assertEqual(projected[-1], unavailable)
        self.assertEqual({r['name'] for r in projected if r.get('boxedProtocol')}, animation.PROTOCOLS)
        self.assertEqual(len(emitter.wrappers), len(animation.NODES))
        for token, entry, _ in emitter.wrappers.values():
            self.assertIn('/*guard:' + token + '*/', '\\n'.join(emitter.managed))
        for proto in animation.PROTOCOLS:
            decl, = (r for r in rows if r['name'] == proto)
            with self.assertRaises(ValueError):
                animation.blends(emitter, [dict(r, status='unavailable') if r == decl else r for r in rows], types)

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
