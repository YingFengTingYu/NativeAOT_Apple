import unittest
from copy import deepcopy

from compositor_layers import DEPENDENCIES, DRAW, MEMBERS, append_drawables, audit, native_target
from emit import Emitter


class LayerTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(id='s:fixture' + str(i), name=name, declaration=info[0], status='available')
                     for i, (name, info) in enumerate(MEMBERS.items())]
        self.emitter = Emitter('Test', set())

    def test_signature_and_roles(self):
        append_drawables(self.emitter, self.rows, DEPENDENCIES)
        self.assertEqual(len(self.emitter.report), len(MEMBERS))
        self.assertEqual(len(self.emitter.wrappers), len(MEMBERS) + 2)
        for record in self.emitter.report:
            roles = set(record['imports'])
            name = record['name']
            self.assertEqual(roles, {'get', 'set'} if name in (DRAW + 'depthRange', DRAW + 'deviceAnchor') else
                             {'call'} if '.computeProjection(' in name else {'get'})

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

    def test_flipped_maps_require_opt_in(self):
        append_drawables(self.emitter, self.rows, DEPENDENCIES)
        source = next(code for code in self.emitter.swift if 'func vsblistflipped' in code)
        self.assertLess(source.index('guard owner.flippedMapsEnabled'), source.index('owner.drawable.flipped'))
