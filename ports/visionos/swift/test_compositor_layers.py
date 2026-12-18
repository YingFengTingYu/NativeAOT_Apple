import unittest
from copy import deepcopy

from compositor_layers import ADD_CONTEXT, CONTEXT, DEPENDENCIES, DRAW, MEMBERS, append_drawables, audit, native_target
from emit import Emitter


class LayerTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(id='s:fixture' + str(i), name=name, declaration=info[0], status='available')
                     for i, (name, info) in enumerate(MEMBERS.items())]
        for row in self.rows:
            if row['name'] == ADD_CONTEXT or row['name'].startswith(CONTEXT):
                row.update(status='introduced-later', introduced='26.0.0')
        self.emitter = Emitter('Test', set())

    def test_provider_requires_applied_inout_witness(self):
        from compositor_layers import calls_provider
        body = ('%8 = witness_method $T, #CompositorLayerConfiguration.makeConfiguration : '
                '<Self> (Self) -> (LayerRenderer.Capabilities, inout LayerRenderer.Configuration) -> ()\n'
                '%9 = apply %8<T>(%1, %7, %6)')
        self.assertTrue(calls_provider(body))
        self.assertFalse(calls_provider(body.replace('inout ', '')))
        self.assertFalse(calls_provider(body.replace('apply %8', 'apply %88')))
        self.assertFalse(calls_provider(body.replace('witness_method', 'function_ref')))

    def test_device_only_metal4_overload_is_distinct(self):
        mask = next(row for row in self.rows if row['name'] == CONTEXT + 'drawMaskOnStencilAttachment(commandEncoder:value:)')
        metal4 = dict(mask, id='c:@F@cp_drawable_render_context_mtl4_draw_mask_on_stencil_attachment',
                      declaration=mask['declaration'].replace('MTLRenderCommandEncoder', 'MTL4RenderCommandEncoder'))
        append_drawables(self.emitter, self.rows + [metal4], DEPENDENCIES)
        actual, = [entry for entry in self.emitter.report if entry['name'] == mask['name']]
        self.assertEqual(actual['id'], mask['id'])
        self.assertIn('@available(visionOS 26.0.0, *)', '\n'.join(self.emitter.swift))
        self.assertNotIn('@contextFloor@', '\n'.join(self.emitter.swift))
        with self.assertRaisesRegex(ValueError, 'Expected one public compositor'):
            append_drawables(Emitter('Test', set()), [r for r in self.rows if r != mask] + [metal4], DEPENDENCIES)

    def test_explicit_submission_selects_buffer_presentation_and_guards_acquisition(self):
        query = next(r for r in self.rows if r['name'] == 'LayerRenderer.Frame.queryDrawables()')
        query.update(status='introduced-later', introduced='26.0.0')
        present = next(r for r in self.rows if r['name'] == DRAW + 'encodePresent(commandBuffer:)')
        present.update(id='c:@F@cp_drawable_encode_present')
        other = dict(present, id='c:@F@cp_drawable_mtl4_encode_present', name=DRAW + 'encodePresent()',
                     declaration='func encodePresent()')
        append_drawables(self.emitter, self.rows + [other], DEPENDENCIES)
        row, = [r for r in self.emitter.report if r['name'].startswith(DRAW + 'encodePresent(')]
        self.assertEqual(present['id'], row['id'])
        self.assertEqual('SwiftBindings.CompositorServices.LayerSubmission.EncodePresent', row['managed'])
        self.assertEqual(['26.0.0'], [floor for token, _, floor in self.emitter.wrappers.values()
                                      if token == 'vsbquerydrawables'])
        self.assertEqual(native_target(present['id'], 'call'), 'cp_drawable_encode_present')
        self.assertEqual(native_target(other['id'], 'call'), 'cp_drawable_mtl4_encode_present')
        with self.assertRaisesRegex(ValueError, 'Unsupported compositor projection'):
            native_target('c:@F@cp_drawable_mtl5_encode_present', 'call')

    def test_signature_and_roles(self):
        append_drawables(self.emitter, self.rows, DEPENDENCIES)
        self.assertEqual(len(self.emitter.report), len(MEMBERS))
        self.assertEqual(len(self.emitter.wrappers), len(MEMBERS) + 4)
        for record in self.emitter.report:
            roles = set(record['imports'])
            name = record['name']
            self.assertEqual(roles, {'get', 'set'} if name in (
                DRAW + 'depthRange', DRAW + 'deviceAnchor', 'LayerRenderer.minimumFrameRepeatCount',
                'LayerRenderer.renderQuality') else {'call'} if name.endswith(')') else {'get'})

    def test_reject_missing_and_overloaded_members(self):
        with self.assertRaisesRegex(ValueError, 'Missing compositor'):
            append_drawables(self.emitter, self.rows, DEPENDENCIES - {'LayerRenderer.Clock.Instant'})
        for rows in (self.rows[1:], self.rows + [self.rows[0]],
                     [dict(r, declaration=r['declaration'].replace('nonmutating set', '')) for r in self.rows]):
            with self.assertRaisesRegex(ValueError, 'Expected one public compositor'):
                append_drawables(Emitter('Test', set()), rows, DEPENDENCIES)

    def test_swift_entry_and_clang_accessor_must_both_match(self):
        append_drawables(self.emitter, self.rows, DEPENDENCIES)
        row, = [r for r in self.emitter.report if r['name'] == DRAW + 'depthRange']
        row['id'] = 'c:@F@cp_drawable_get_depth_range'
        functions = {}
        sil = ''
        for role, link in row['imports'].items():
            target = native_target(row['id'], role)
            link['entryPoint'] = entry = '$s' + role
            functions[entry] = '%0 = function_ref @$sSo' + role + ' : impl'
            sil += f'sil [available 1.0] [asmname "{target}"] @$sSo{role} : $@convention(c)\n'
        checked = audit(sil, functions, set(functions), [row])
        self.assertEqual(len(checked['CompositorServices:' + row['id']]['compositorCalls']), 2)
        for evidence, active in [(sil.replace('_set_', '_get_'), set(functions)), (sil, {'$sget'})]:
            with self.assertRaisesRegex(ValueError, 'Unexpected compositor dispatch'):
                audit(evidence, functions, active, [row])
        incomplete = deepcopy(row)
        del incomplete['imports']['set']
        with self.assertRaisesRegex(ValueError, 'Incomplete compositor'):
            audit(sil, functions, set(functions), [incomplete])
        self.assertEqual(native_target('s:drawvp', 'get'), '$sdrawvg')
        self.assertEqual(native_target('s:drawF', 'call'), '$sdrawF')
        self.assertEqual(native_target('s:drawvp', 'set'), '$sdrawvs')

    def test_clang_selector_is_not_the_linker_name(self):
        append_drawables(self.emitter, self.rows, DEPENDENCIES)
        row, = [r for r in self.emitter.report if r['name'] == 'LayerRenderer.waitUntilRunning()']
        row['id'] = 'c:@F@cp_layer_renderer_wait_until_running'
        row['imports']['call']['entryPoint'] = '$swait'
        functions = {'$swait': '%18 = function_ref @$sWaitTo : $@convention(c) (LayerRenderer) -> ()'}
        sil = ('sil [available 1.0] [asmname "cp_layer_renderer_wait_until_running"] '
               '[clang LayerRenderer.waitUntilRunning] @$sWaitTo : $@convention(c) (LayerRenderer) -> ()')
        self.assertTrue(audit(sil, functions, set(functions), [row]))
        with self.assertRaisesRegex(ValueError, 'Unexpected compositor dispatch'):
            audit(sil.replace('wait_until_running', 'get_state'), functions, set(functions), [row])

    def test_tracking_and_live_quality_guard_native_preconditions(self):
        append_drawables(self.emitter, self.rows, DEPENDENCIES)
        tracking = next(s for s in self.emitter.swift if 'func vsbpropertytracking(' in s)
        quality = next(s for s in self.emitter.swift if 'func vsbsetrenderquality(' in s)
        self.assertLess(tracking.index('guard owner.config.trackingAreasFormat != .invalid'),
                        tracking.index('owner.value.trackingAreasMaxValue'))
        self.assertLess(quality.index('guard config.isFoveationEnabled'), quality.index('renderer.renderQuality ='))
        self.assertEqual(native_target('s:fixturecfc', 'call'), '$sfixturecfC')

    def test_configuration_uses_own_copy_before_committing(self):
        append_drawables(self.emitter, self.rows, DEPENDENCIES)
        swift = next(s for s in self.emitter.swift if 'struct VSBConfiguredLayer:' in s)
        self.assertLess(swift.index('let copy = VSBStorage(configuration)'), swift.index('guard callbacks.invoke'))
        self.assertLess(swift.index('try LayerRenderer.Properties(configuration: copy.value)'),
                        swift.index('configuration = copy.value'))
        self.assertEqual(native_target('s:defaultvpZ', 'get'), '$sdefaultvgZ')

    def test_culling_checks_view_count_before_native_matrix_call(self):
        append_drawables(self.emitter, self.rows, DEPENDENCIES)
        for mode, guard in [('monocular', 'index < frame.drawableTargetViewCount(target: display)'),
                            ('binocular', 'frame.drawableTargetViewCount(target: display) > 1')]:
            code = next(s for s in self.emitter.swift if 'func vsbupdate' + mode + '(' in s)
            self.assertLess(code.index(guard), code.index('frame.' + mode + 'FrustumMatrixForDrawableTarget'))
            self.assertIn('vsbCopyLayerMatrix(matrix, output)', code)
        key = 'cp_frame_get_drawable_target_view_count'
        self.assertEqual(native_target('c:@F@' + key, 'call'), key)

    def test_tracking_requires_unique_ids_capacity_and_one_effect(self):
        append_drawables(self.emitter, self.rows, DEPENDENCIES)
        create = next(s for s in self.emitter.swift if 'func vsbaddarea(' in s)
        hover = next(s for s in self.emitter.swift if 'func vsbareahover(' in s)
        for guard in ('identifier != .invalid', 'trackingAreas[identifier.rawValue] == nil',
                      'trackingAreas.count < owner.trackingLimit', '!owner.drawable.trackingAreasTextures.isEmpty'):
            self.assertLess(create.index(guard), create.index('owner.drawable.addTrackingArea'))
        self.assertLess(hover.index('guard !entry.hasEffect'), hover.index('entry.area.addHoverEffect'))
        self.assertEqual(native_target('c:@F@cp_drawable_add_tracking_area', 'call'), 'cp_drawable_add_tracking_area')
        with self.assertRaises(ValueError):
            native_target('c:@F@cp_drawable_add_tracking_area', 'set')

    def test_flipped_maps_require_opt_in(self):
        append_drawables(self.emitter, self.rows, DEPENDENCIES)
        source = next(code for code in self.emitter.swift if 'func vsblistflipped' in code)
        self.assertLess(source.index('guard owner.flippedMapsEnabled'), source.index('owner.drawable.flipped'))
