"""Per-target regressions must be visible even if the aggregate counts stay equal."""
from copy import deepcopy
import unittest

from check_coverage import compare, new_host_imports


class ImportedHostTests(unittest.TestCase):
    def test_host_addition_requires_new_framework_and_matching_swift_evidence(self):
        old, new = report(), report()
        row = deepcopy(new['members']['Kit:s:frame'])
        row['name'] = 'Frame.extra'
        new['members']['Kit:s:extra'] = row
        new.update(total=2, pending=2)
        absent = dict(members={})
        source = deepcopy(new)
        allowed = new_host_imports(old, new, absent, source, ['Kit'])
        self.assertEqual(allowed, {'Kit:s:extra'})
        compare(old, new, verified_host_imports=allowed)
        self.assertFalse(new_host_imports(old, new, old, source, ['Kit']))
        self.assertFalse(new_host_imports(old, new, absent, source, []))
        for target in source['members']['Kit:s:extra']['targets'].values():
            target['sourceModule'] = 'KitCloth'
        self.assertEqual(new_host_imports(old, new, old, source, ['KitCloth']), {'Kit:s:extra'})
        self.assertFalse(new_host_imports(old, new, old, source, ['Kit']))
        self.assertFalse(new_host_imports(old, new, source, source, ['KitCloth']))
        row['targets']['device']['detail'] = 'unrelated'
        self.assertFalse(new_host_imports(old, new, old, source, ['KitCloth']))
        self.assertFalse(new_host_imports(old, new, absent, source, ['Kit']))
        with self.assertRaises(ValueError):
            compare(old, new)


def report():
    device = dict(status='swift-wrapper', detail='Kit.Frame.Buffer',
                  accessors={'get': '2.0', 'set': '26.0'})
    simulator = dict(status='pending', detail='unsupported-result')
    member = dict(module='Kit', name='Frame.buffer', targets=dict(device=device, simulator=simulator))
    return dict(sdk='sdk', minimum='1.0', members={'Kit:s:frame': member}, total=1, pending=1)


def targets(doc):
    return doc['members']['Kit:s:frame']['targets']


class CoverageTests(unittest.TestCase):
    def test_generic_type_changes_are_not_hidden_by_export_names(self):
        previous = report()
        targets(previous)['device']['specialization'] = {'SelectionValue': 'String'}
        for value in [None, {'SelectionValue': 'Int'}]:
            current = deepcopy(previous)
            targets(current)['device']['specialization'] = value
            with self.assertRaisesRegex(ValueError, 'changed generic specialization'):
                compare(previous, current)

    def test_same_sdk_access_changes_require_review_per_target(self):
        previous = report()
        previous['members']['Kit:s:frame'].update(module='RealityKit', name='Entity.accessibilityCustomActions')
        current = deepcopy(previous)
        targets(current)['device']['access'] = dict(kind='localized-action-keys', message='ASCII keys only')
        for left, right in [(previous, current), (current, previous)]:
            with self.assertRaisesRegex(ValueError, 'device .* changed access restriction'):
                compare(left, right)
        self.assertFalse(compare(current, deepcopy(current)))
        improved = deepcopy(previous)
        improved['pending'] = 0
        targets(improved)['simulator'] = targets(current)['device']
        self.assertEqual(compare(previous, improved), {'RealityKit': 1})

    def test_invalid_initializer_cannot_become_an_ordinary_gap_unnoticed(self):
        key = 'Foundation:c:objc(cs)NSNotification(im)init'
        row = dict(module='Foundation', name='NSNotification.init', targets=dict(device=dict(
            status='pending', detail='invalid-initializer (NSNotification.h)', access=dict(
                kind='invalid-initializer', header='Foundation/NSNotification.h', message='Invalid initializer'))))
        old = dict(sdk='sdk', minimum='1.0', members={key: row}, total=1, pending=1)
        current = deepcopy(old)
        current['members'][key]['targets']['device'] = dict(status='pending', detail='unbound')
        with self.assertRaisesRegex(ValueError, 'changed access restriction'):
            compare(old, current)

    def test_same_managed_export_cannot_hide_retargeted_native_overload(self):
        for field, proof, wrong in (
                ('modifierCall', dict(swiftModifier='$sItem'), dict(swiftModifier='$sBool')),
                ('sceneCalls', dict(call=dict(signature='move(to: Transform)')),
                 dict(call=dict(signature='move(to: Matrix)')))):
            previous = report()
            targets(previous)['device'][field] = proof
            current = deepcopy(previous)
            targets(current)['device'][field]['entryPoint'] = '$sRegenerated'
            self.assertFalse(compare(previous, current))
            for changed in (wrong, {}):
                targets(current)['device'][field] = changed
                with self.assertRaisesRegex(ValueError, 'lost .* dispatch'):
                    compare(previous, current)
            del targets(current)['device'][field]
            with self.assertRaisesRegex(ValueError, 'lost .* dispatch'):
                compare(previous, current)

    def test_scene_indexer_guards_each_native_accessor_independently(self):
        previous = report()
        getter = dict(signature='Entity.subscript.getter : (Path) -> Entity?', entryPoint='$sBridge')
        targets(previous)['device']['sceneCalls'] = dict(get=getter)
        current = deepcopy(previous)
        targets(current)['device']['sceneCalls']['get']['entryPoint'] = '$sRegenerated'
        self.assertFalse(compare(previous, current))
        setter = dict(signature='Entity.subscript.setter : (Path, Entity?) -> ()')
        targets(previous)['device']['sceneCalls']['set'] = setter
        for changed in (dict(get=getter), dict(set=setter), dict(get=setter, set=getter),
                        dict(call=getter, set=setter), dict(get={}, set=setter)):
            targets(current)['device']['sceneCalls'] = changed
            with self.assertRaisesRegex(ValueError, 'lost RealityKit scene dispatch'):
                compare(previous, current)
        self.assertFalse(compare(previous, deepcopy(previous)))

    def test_ray_correction_preserves_the_normalized_api_and_requires_both_proofs(self):
        raw = 'Spatial:s:So7SPRay3Da6origin9directionABSo9SPPoint3Da_So10SPVector3Datcfc'
        peer = raw.replace('a6origin', 'a7SpatialE6origin')
        name = 'Ray3D.init(origin:direction:)'
        original = dict(status='swift-wrapper', detail='SwiftBindings.Spatial.Ray3D.CreateOriginDirection')
        pending = dict(status='pending', detail='name-collision')
        old = dict(sdk='sdk', minimum='1.0', total=2, pending=1, members={
            raw: dict(module='Spatial', name=name, targets=dict(device=original)),
            peer: dict(module='Spatial', name=name, targets=dict(device=pending))})
        new = dict(deepcopy(old), pending=0)
        new['members'][raw]['targets']['device'].update(
            detail='SwiftBindings.Spatial.Ray3D.CreateStored',
            spatialCall=dict(origin='storage', peer=peer, entryPoint='$sStorageBridge', target='$sStored',
                             storage=dict(symbol=raw, outcome='memberwise')))
        new['members'][peer]['targets']['device'] = dict(
            original, spatialCall=dict(origin='overlay', peer=raw, entryPoint='$sOverlayBridge',
                                       target='$s' + peer.split(':', 2)[2][:-1] + 'C'))
        self.assertEqual(compare(old, new), {'Spatial': 1})
        for key in (raw, peer):
            for change in (dict(detail='renamed'), dict(spatialCall={}), dict(requires='2.0')):
                broken = deepcopy(new)
                broken['members'][key]['targets']['device'].update(change)
                reason = 'initializer pair' if 'spatialCall' in change else 'regressions'
                with self.assertRaisesRegex(ValueError, reason):
                    compare(old, broken)
        for change in (dict(entryPoint='$sOverlayBridge'), dict(peer=raw), dict(origin='overlay'),
                       dict(storage=dict(symbol=peer, outcome='memberwise'))):
            broken = deepcopy(new)
            broken['members'][raw]['targets']['device']['spatialCall'].update(change)
            with self.assertRaisesRegex(ValueError, 'initializer pair'):
                compare(old, broken)

    def test_swift_reexport_opt_in_is_scoped_to_new_graphs_on_all_targets(self):
        old = dict(report(), scope='swift')
        new = deepcopy(old)
        extra = dict(status='swift-wrapper', detail='Kit.Glow', sourceModule='Effects')
        new['members']['Kit:s:glow'] = dict(module='Kit', name='Glow', targets={'device': extra})
        new['total'] += 1
        allow = dict(allow_new_swift_frameworks=['Effects'])
        self.assertEqual(compare(old, new, **allow), {'Kit': 1})
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new, allow_new_swift_frameworks=['Kit'])
        expanded = deepcopy(new)
        expanded['members']['Kit:s:next'] = deepcopy(new['members']['Kit:s:glow'])
        expanded['total'] += 1
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(new, expanded, **allow)
        for source in ('Kit', 'Different', None):
            new['members']['Kit:s:glow']['targets']['sim'] = dict(extra, sourceModule=source)
            with self.assertRaisesRegex(ValueError, 'same SDK'):
                compare(old, new, **allow)

    def test_swift_framework_expansion_does_not_allow_other_ids_or_later_availability(self):
        from catalog import render
        old = dict(report(), scope='swift')
        new = deepcopy(old)
        new['members']['Symbols:s:pulse'] = dict(module='Symbols', name='PulseSymbolEffect.pulse',
                                                  targets={'device': dict(status='swift-wrapper', detail='Pulse')})
        new['total'] += 1
        allow = dict(allow_new_swift_frameworks=['Symbols'])
        self.assertEqual(compare(old, new, **allow), {'Symbols': 1})
        self.assertIn('"added":["Symbols:s:pulse"]', render(new, old, **allow))
        for options in ({}, dict(allow_new_swift_frameworks=['Other']), dict(allow_new_header_frameworks=True)):
            with self.assertRaisesRegex(ValueError, 'same SDK'):
                compare(old, new, **options)
        for scope in ('headers', 'host'):
            with self.assertRaisesRegex(ValueError, 'same SDK'):
                compare(dict(old, scope=scope), dict(new, scope=scope), **allow)
        changed = deepcopy(new)
        targets(changed)['device']['accessors']['get'] = '26.0'
        with self.assertRaisesRegex(ValueError, 'later OS'):
            compare(old, changed, **allow)
        changed = deepcopy(new)
        changed['members']['Symbols:s:other'] = changed['members']['Symbols:s:pulse']
        changed['total'] += 1
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(new, changed, **allow)
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(new, old, **allow)

    def test_compositor_depth_requires_the_native_setter(self):
        key = 'CompositorServices:c:@F@cp_drawable_get_depth_range'
        target = dict(detail='SwiftBindings.CompositorServices.LayerDrawable.DepthRange', status='swift-wrapper',
                      declaration='var depthRange: simd_float2 { get nonmutating set }',
                      compositorCalls={role: dict(entryPoint='$s' + role, target='cp_drawable_' + role + '_depth_range')
                                       for role in ('get', 'set')})
        row = dict(module='CompositorServices', name='LayerRenderer.Drawable.depthRange', targets={'device': target})
        doc = dict(members={key: row}, sdk='sdk', minimum='1.0', total=1, pending=0)
        self.assertFalse(compare(doc, deepcopy(doc)))
        changed = deepcopy(doc)
        updated = changed['members'][key]['targets']['device']
        updated['compositorCalls']['set']['target'] = 'cp_drawable_get_depth_range'
        with self.assertRaisesRegex(ValueError, 'Invalid compositor dispatch'):
            compare(doc, changed)
        del updated['compositorCalls']
        with self.assertRaisesRegex(ValueError, 'lost Compositor Services dispatch'):
            compare(doc, changed)

    def test_host_expansion_is_limited_to_a_whole_named_framework(self):
        from catalog import render
        before = report()
        after = deepcopy(before)
        key = 'CompositorServices:c:@F@cp_view_get_transform'
        after['members'][key] = dict(module='CompositorServices', name='LayerRenderer.Drawable.View.transform',
                                     targets={'device': dict(status='swift-wrapper', detail='LayerView.Transform')})
        after['total'] += 1
        options = dict(allow_new_host_frameworks=['CompositorServices'])
        self.assertEqual(compare(before, after, **options), {'CompositorServices': 1})
        self.assertIn(key, render(after, before, **options))
        for scope in ('swift', 'headers'):
            with self.assertRaisesRegex(ValueError, 'same SDK'):
                compare(dict(before, scope=scope), dict(after, scope=scope), **options)
        for flags in ({}, dict(allow_new_swift_frameworks=['CompositorServices']),
                      dict(allow_new_host_frameworks=['Other'])):
            with self.assertRaisesRegex(ValueError, 'same SDK'):
                compare(before, after, **flags)
        changed = deepcopy(after)
        changed['members']['CompositorServices:extra'] = after['members'][key]
        changed['total'] += 1
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(after, changed, **options)
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(after, before, **options)
        targets(after)['device']['status'] = 'pending'
        with self.assertRaisesRegex(ValueError, 'became pending'):
            compare(before, after, **options)

    def test_known_umbrella_requires_a_new_exact_header_source(self):
        old = dict(report(), scope='headers')
        old['members']['Kit:s:frame']['kind'] = 'method'
        new = deepcopy(old)
        key = 'Kit:c:@S@Point'
        item = dict(module='Kit', name='Point', kind='struct',
                    targets={'device': dict(status='bgen', detail=['Kit.Point'], sourceModule='_Geometry')})
        new['members'][key] = item
        new['total'] += 1
        for name in ('Kit', 'Other:_Geometry', 'Kit:Geometry'):
            with self.assertRaisesRegex(ValueError, 'same SDK'):
                compare(old, new, allow_new_header_members=[name])
        allow = dict(allow_new_header_members=['Kit:_Geometry'])
        self.assertEqual(compare(old, new, **allow), {'Kit': 1})
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(new, old, **allow)
        repeated = deepcopy(new)
        repeated['members']['Kit:c:@S@Size'] = dict(item, name='Size')
        repeated['total'] += 1
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(new, repeated, **allow)
        item['targets']['simulator'] = dict(status='bgen', detail=['Kit.Point'])
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new, **allow)

    def test_first_full_header_scan_preserves_every_previous_target(self):
        old = dict(report(), scope='headers')
        old['members']['Kit:s:frame']['kind'] = 'enum'
        new = deepcopy(old)
        new['members']['Kit:c:objc(cs)View'] = dict(module='Kit', name='View', kind='class',
                                                   targets={'device': dict(status='bgen', detail=['Kit.View'])})
        new['total'] += 1
        for options in ({}, dict(allow_new_header_frameworks=True), dict(allow_new_header_fields=['Kit']),
                        dict(allow_new_header_members=['Other'])):
            with self.assertRaisesRegex(ValueError, 'same SDK'):
                compare(old, new, **options)
        allow = dict(allow_new_header_members=['Kit'])
        self.assertEqual(compare(old, new, **allow), {'Kit': 1})
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(new, old, **allow)
        old['members']['Kit:s:frame']['kind'] = 'method'
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new, **allow)

    def test_c_functions_do_not_prevent_first_full_scan(self):
        old = dict(report(), scope='headers')
        data = old['members'].pop('Kit:s:frame')
        key = 'Kit:c:@F@MIDI1UPNoteOn'
        old['members'][key] = dict(data, kind='func')
        new = deepcopy(old)
        new['members']['Kit:c:objc(cs)Host'] = dict(module='Kit', name='Host', kind='class',
                                                   targets={'device': dict(status='bgen', detail=['Kit.Host'])})
        new['total'] += 1
        allow = dict(allow_new_header_members=['Kit'])
        self.assertEqual(compare(old, new, **allow), {'Kit': 1})
        dropped = deepcopy(new)
        del dropped['members'][key]
        dropped.update(total=1, pending=0)
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, dropped, **allow)
        for inventory in (old, new):
            members = inventory['members']
            members['Kit:c:objc(cs)Host(im)call'] = members.pop(key)
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new, **allow)

    def test_c_fields_do_not_prevent_first_full_scan(self):
        old = dict(report(), scope='headers')
        data = old['members'].pop('Kit:s:frame')
        old['members']['Kit:c:@S@Frame@FI@buffer'] = dict(data, kind='property')
        new = deepcopy(old)
        new['members']['Kit:c:objc(cs)View'] = dict(module='Kit', name='View', kind='class',
                                                   targets={'device': dict(status='bgen', detail=['Kit.View'])})
        new['total'] += 1
        allow = dict(allow_new_header_members=['Kit'])
        self.assertEqual(compare(old, new, **allow), {'Kit': 1})
        for inventory in (old, new):
            members = inventory['members']
            members['Kit:c:objc(cs)Frame(py)buffer'] = members.pop('Kit:c:@S@Frame@FI@buffer')
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new, **allow)

    def test_new_nested_enums_must_be_whole_and_explicit(self):
        old = dict(report(), scope='headers')
        original = old['members'].pop('Kit:s:frame')
        original.update(kind='enum', name='Existing')
        old['members']['Kit:c:@E@Existing'] = original
        new = deepcopy(old)
        new['members']['Kit:c:@E@Stage'] = dict(original, name='Stage')
        new['members']['Kit:c:@E@Stage@Small'] = dict(original, kind='enum.case', name='Stage.Small')
        new['total'] += 2
        new['pending'] += 2
        allow = dict(allow_new_header_members=['Kit'])
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new)
        compare(old, new, **allow)
        anonymous = deepcopy(new)
        for suffix in ('Stage', 'Stage@Small'):
            anonymous['members']['Kit:c:@EA@' + suffix] = anonymous['members'].pop('Kit:c:@E@' + suffix)
        compare(old, anonymous, **allow)
        new['members']['Kit:c:@E@Existing@Small'] = new['members'].pop('Kit:c:@E@Stage@Small')
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new, **allow)

    def test_first_header_fields_require_exact_enum_only_framework(self):
        old = dict(report(), scope='headers')
        old['members']['Kit:s:frame']['kind'] = 'enum'
        new = deepcopy(old)
        new['members']['Kit:c:@Key'] = dict(module='Kit', name='Key', kind='var',
                                            targets={'device': dict(status='bgen', detail=['Kit.Key'])})
        new['total'] += 1
        for options in ({}, dict(allow_new_header_frameworks=True), dict(allow_new_header_fields=['Other'])):
            with self.assertRaisesRegex(ValueError, 'same SDK'):
                compare(old, new, **options)
        allow = dict(allow_new_header_fields=['Kit'])
        self.assertEqual(compare(old, new, **allow), {'Kit': 1})
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(new, old, **allow)
        for kind in ('property', 'func', 'enum'):
            broken = deepcopy(new)
            broken['members']['Kit:c:@Key']['kind'] = kind
            with self.assertRaisesRegex(ValueError, 'same SDK'):
                compare(old, broken, **allow)
        old['members']['Kit:s:frame']['kind'] = 'var'
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new, **allow)

    def test_allow_only_whole_new_header_frameworks(self):
        from catalog import render
        old = dict(report(), scope='headers')
        new = deepcopy(old)
        target = dict(status='bgen', detail=['Input.Controller'])
        new['members']['Input:controller'] = dict(module='Input', name='Controller', targets={'device': target})
        new['total'] += 1
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new)
        self.assertEqual(compare(old, new, allow_new_header_frameworks=True), {'Input': 1})
        self.assertIn('"added":["Input:controller"]', render(new, old, allow_new_header_frameworks=True))
        for scope in ('host', 'swift'):
            with self.assertRaisesRegex(ValueError, 'same SDK'):
                compare(dict(old, scope=scope), dict(new, scope=scope), allow_new_header_frameworks=True)
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(new, old, allow_new_header_frameworks=True)
        changed = deepcopy(new)
        targets(changed)['device']['accessors']['set'] = '27.0'
        with self.assertRaisesRegex(ValueError, 'later OS'):
            compare(old, changed, allow_new_header_frameworks=True)
        changed = deepcopy(new)
        del targets(changed)['device']
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, changed, allow_new_header_frameworks=True)
        member = new['members'].pop('Input:controller')
        new['members']['Kit:other'] = dict(member, module='Kit')
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new, allow_new_header_frameworks=True)

    def test_a_swap_between_targets_cannot_hide_a_loss(self):
        old = report()
        new = deepcopy(old)
        d = targets(new)
        d['device'], d['simulator'] = d['simulator'], d['device']
        with self.assertRaisesRegex(ValueError, 'device Kit:s:frame became pending'):
            compare(old, new)

    def test_increment_only_after_the_last_target_is_mapped(self):
        old = report()
        new = deepcopy(old)
        targets(new)['simulator'] = deepcopy(targets(new)['device'])
        new['pending'] = 0
        self.assertEqual(compare(old, new), {'Kit': 1})
        self.assertFalse(compare(new, new))

    def test_retain_all_managed_names_on_partial_targets(self):
        old = report()
        targets(old)['device'].update(status='bgen', detail=['A', 'B'], accessors={})
        new = deepcopy(old)
        targets(new)['device']['detail'] = ['B', 'C']
        with self.assertRaisesRegex(ValueError, 'lost exports'):
            compare(old, new)
        targets(new)['device']['detail'].append('A')
        self.assertFalse(compare(old, new))

    def test_getter_and_setter_can_have_different_requirements(self):
        old = report()
        new = deepcopy(old)
        floors = targets(new)['device']['accessors']
        floors.update(get='2.0.0', set='3.0')
        self.assertFalse(compare(old, new))
        floors['get'] = '2.0.1'
        with self.assertRaisesRegex(ValueError, 'later OS for get'):
            compare(old, new)
        floors['get'] = '2.0'
        del floors['set']
        with self.assertRaisesRegex(ValueError, 'lost set'):
            compare(old, new)

    def test_an_sdk_change_requires_a_new_inventory_review(self):
        old = report()
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, dict(old, sdk='new'))
        new = deepcopy(old)
        del targets(new)['device']
        with self.assertRaisesRegex(ValueError, 'same SDK'):
            compare(old, new)
