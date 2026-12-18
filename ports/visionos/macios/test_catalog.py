"""Checks for the offline macios host index."""
import json
import unittest

import catalog


def inventory(status='pending', rid='device'):
    target = {'status': status, 'detail': 'sample', 'declaration': '</script><script>bad()</script>'}
    row = {'module': 'Example', 'name': 'Type.value', 'targets': {rid: target}}
    return dict(members={'test': row}, pending=int(status == 'pending'), total=1, sdk='test', minimum='1.0')


def decode(html):
    return json.loads(html.split('id="data">', 1)[1].split('</script>', 1)[0])


class CatalogTests(unittest.TestCase):
    def test_delegate_main_must_reach_exact_uikit_extension(self):
        doc = inventory('swift-wrapper')
        row = doc['members'].pop('test')
        symbol = 'So21UIApplicationDelegateP5UIKitE4mainyyFZ'
        doc['members']['UIKit:s:' + symbol] = row
        row.update(module='UIKit', name='UIApplicationDelegate.main()')
        target = row['targets']['device']
        target.update(detail='SwiftBindings.UIKit.ApplicationEntry.Main',
                      declaration='@MainActor @preconcurrency static func main()',
                      applicationCall=dict(entryPoint='$sWrapper', target='$s' + symbol))
        catalog.validate(doc)
        target['applicationCall']['target'] = '$sDifferentMain'
        with self.assertRaisesRegex(ValueError, 'UIApplicationDelegate'):
            catalog.validate(doc)
        del target['applicationCall']
        with self.assertRaisesRegex(ValueError, 'UIApplicationDelegate'):
            catalog.validate(doc)

    def test_layer_context_end_identifies_which_encoder_overload(self):
        name = 'LayerRenderer.Drawable.RenderContext.endEncoding(commandEncoder:)'
        native = 'cp_drawable_render_context_mtl4_end_encoding'
        target = dict(status='swift-wrapper', detail='SwiftBindings.CompositorServices.LayerMetal4RenderContext.EndEncoding',
                      declaration='func endEncoding(commandEncoder command_encoder: any MTL4RenderCommandEncoder)',
                      compositorCalls={'call': dict(entryPoint='entry', target=native)})
        row = dict(module='CompositorServices', name=name, targets={'visionos-arm64': target})
        doc = dict(members={'CompositorServices:c:@F@' + native: row}, pending=0, total=1, sdk='test', minimum='1.0')
        catalog.validate(doc)
        row['targets']['visionossimulator-arm64'] = target
        with self.assertRaisesRegex(ValueError, 'Physical compositor'):
            catalog.validate(doc)
        del row['targets']['visionossimulator-arm64']
        target['compositorCalls']['call']['target'] = native.replace('_mtl4_', '_')
        with self.assertRaisesRegex(ValueError, 'Invalid compositor'):
            catalog.validate(doc)

    def test_layer_command_queue_requires_device_and_exact_dispatch(self):
        target = dict(status='swift-wrapper', detail='SwiftBindings.CompositorServices.LayerRenderer.CommandQueue',
                      declaration='var commandQueue: any MTL4CommandQueue { get }',
                      compositorCalls={'get': dict(entryPoint='entry', target='cp_layer_renderer_get_mtl4_command_queue')})
        row = dict(module='CompositorServices', name='LayerRenderer.commandQueue', targets={'visionos-arm64': target})
        key = 'CompositorServices:c:@F@cp_layer_renderer_get_mtl4_command_queue'
        doc = dict(members={key: row}, pending=0, total=1, sdk='test', minimum='1.0')
        catalog.validate(doc)
        row['targets']['visionossimulator-arm64'] = target
        with self.assertRaisesRegex(ValueError, 'Physical compositor'):
            catalog.validate(doc)
        del row['targets']['visionossimulator-arm64']
        target['compositorCalls']['get']['target'] = 'cp_layer_renderer_get_device'
        with self.assertRaisesRegex(ValueError, 'Invalid compositor'):
            catalog.validate(doc)

    def test_mapped_member_can_lack_a_public_receiver(self):
        doc = inventory('swift-wrapper')
        row = doc['members']['test']
        row.update(module='RealityKit', name='Scene.AnchorCollection.startIndex')
        target = row['targets']['device']
        target['access'] = dict(kind='no-public-collection', message='No public getter', floors=['1.0', 'test'],
                                diagnostics=['unavailable', 'no public initializer'])
        page = catalog.render(doc)
        exported = decode(page)['members']['test']['targets']['device']
        self.assertEqual(exported['access'], target['access'])
        self.assertEqual(exported['status'], 'swift-wrapper')
        self.assertIn('value="restricted"', page)
        target['access']['floors'].pop()
        with self.assertRaisesRegex(ValueError, 'compiler evidence'):
            catalog.validate(doc)

    def test_access_counts_must_agree_with_target_evidence(self):
        doc = inventory('pending')
        summary = decode(catalog.render(doc))['accessSummary']
        self.assertEqual(summary['unmapped'], 1)
        self.assertEqual(summary['invalidInitializers'], 0)
        doc['accessSummary'] = dict(summary, invalidInitializers=1, unmapped=0)
        with self.assertRaisesRegex(ValueError, 'Access summary'):
            catalog.validate(doc)

    def test_custom_action_limit_only_applies_to_its_own_property(self):
        doc = inventory('swift-wrapper')
        row = doc['members']['test']
        row.update(module='RealityKit', name='Entity.accessibilityCustomActions')
        target = row['targets']['device']
        target['access'] = dict(kind='localized-action-keys', message='ASCII keys only')
        exported = decode(catalog.render(doc))['members']['test']['targets']['device']
        self.assertEqual(exported['access'], target['access'])
        counts = decode(catalog.render(doc))['accessSummary']
        self.assertEqual(counts['mappedWithoutPublicReceiver'], 0)
        self.assertEqual(counts['mappedWithInputRestriction'], 1)
        row['name'] = 'Entity.accessibilityValue'
        with self.assertRaisesRegex(ValueError, 'custom action input'):
            catalog.validate(doc)

    def test_single_storage_binding_has_no_fictitious_peer(self):
        key = 'Spatial:s:So12SPRotation3Da10quaternionABSo10simd_quatda_tcfc'
        proof = dict(origin='storage', entryPoint='entry', function='storedRotation',
                     target='$sSo14storedRotationySo12SPRotation3DaSo10simd_quatdaFTo',
                     storage=dict(symbol=key, outcome='quaternion-store',
                                  call='$sSo12SPRotation3Da10quaternionABSo10simd_quatda_tcfC'))
        target = dict(status='swift-wrapper', detail='SwiftBindings.Spatial.Rotation3D.CreateQuaternion',
                      declaration='init(quaternion: simd_quatd)', spatialCall=proof)
        row = dict(module='Spatial', name='Rotation3D.init(quaternion:)', targets=dict(device=target))
        doc = dict(members={key: row}, pending=0, total=1, sdk='test', minimum='1.0')
        catalog.validate(doc)
        del target['spatialCall']
        with self.assertRaisesRegex(ValueError, 'Missing Spatial'):
            catalog.validate(doc)
        for override in [dict(peer='fake'), dict(target='wrong'), dict(origin='overlay'), dict(storage={})]:
            target['spatialCall'] = dict(proof, **override)
            with self.assertRaisesRegex(ValueError, 'Spatial'):
                catalog.validate(doc)

    def test_only_new_mappings_are_highlighted_and_html_is_inert(self):
        mapped = inventory('bgen')
        html = catalog.render(mapped, inventory())
        self.assertNotIn('<script>bad()', html)
        data = decode(html)
        self.assertEqual(data['members'], mapped['members'])
        self.assertEqual(data['added'], ['test'])
        self.assertEqual(decode(catalog.render(mapped, mapped))['added'], [])
        self.assertIsNone(decode(catalog.render(mapped))['added'])

    def test_one_missing_target_keeps_the_whole_member_pending(self):
        current = inventory()
        current['members']['test']['targets']['sim'] = dict(status='adapter', detail='binding')
        self.assertTrue(catalog.pending(current['members']['test']))
        catalog.validate(current)
        current['pending'] = 0
        with self.assertRaises(ValueError):
            catalog.render(current)

    def test_swift_setter_only_evidence_is_not_a_general_escape(self):
        name = 'UIScrollView.scrollIndicatorInsets'
        links = dict(set=dict(method='set', entryPoint='$sSet'))
        value = dict(status='swift-wrapper', module='UIKit', name=name, writeOnly=True,
                     imports=links, id='c:objc(cs)UIScrollView(py)scrollIndicatorInsets')
        self.assertTrue(catalog.valid_imports('UIKit', name, value, links))
        for change in [dict(id='wrong'), dict(writeOnly=False), dict(name='unexpected')]:
            self.assertFalse(catalog.valid_imports('UIKit', name, {**value, **change}, links))
        self.assertFalse(catalog.valid_imports('UIKit', name, value, dict(get=links['set'])))

    def test_label_difference_needs_two_opposing_pending_reports(self):
        key = 'Kit:c:selector'

        def make(rid, other, a, b):
            left, right = [f'func go({s}: Int)' for s in (a, b)]
            row = dict(name=f'Thing.go({a}:)', declaration=left, introduced=None, framework='Kit',
                       reason='different-target-declaration', status='available')
            proof = dict(reason='signature', current=[left], other=[right])
            pair = dict(current=rid, other=other, declarations={'c:selector': proof})
            return dict(sdk='one', minimum='1.0', frameworks={'Kit': dict(public=1, bound=0, missing=1)},
                        bound={}, boundDeclarations={}, requires={}, notGenerated={key: row},
                        targetComparison={'Kit': pair})
        docs = dict(device=make('device', 'sim', 'from', 'source'), sim=make('sim', 'device', 'source', 'from'))
        data = catalog.swift_inventory(docs)
        self.assertEqual((data['pending'], data['total']), (1, 1))
        self.assertEqual(data['members'][key]['targets']['sim']['name'], 'Thing.go(source:)')
        docs['sim']['targetComparison']['Kit']['declarations']['c:selector']['other'] = []
        with self.assertRaisesRegex(ValueError, 'Inconsistent Swift names'):
            catalog.swift_inventory(docs)

    def test_swift_index_uses_target_union_and_checked_declarations(self):
        from copy import deepcopy
        row = dict(declaration='func go()', name='Thing.go()', introduced=None)
        key = 'Kit:s:id'
        live = dict(sdk='one', minimum='1.0', frameworks={'Kit': dict(public=1, bound=1, missing=0)},
                    bound={key: dict(name=row['name'], status='swift-wrapper', managed='Managed.Go',
                                    imports={'call': dict(method='go', entryPoint='$sGo')})},
                    boundDeclarations={key: row}, notGenerated={}, requires={})
        gap = dict(live, bound={}, boundDeclarations={}, frameworks={'Kit': dict(public=1, bound=0, missing=1)},
                   notGenerated={key: dict(row, framework='Kit', reason='generic', status='available')})
        before = catalog.swift_inventory({'device': live, 'simulator': gap})
        self.assertEqual((before['pending'], before['total']), (1, 1))
        after = catalog.swift_inventory({'device': live, 'simulator': live})
        data = decode(catalog.render(after, before))
        self.assertEqual((data['scope'], data['added']), ('swift', [key]))
        other = deepcopy(gap)
        other['notGenerated'] = {'Kit:s:other': dict(other['notGenerated'][key], name='Another.go()')}
        union = catalog.swift_inventory({'device': live, 'simulator': other})
        self.assertEqual((union['pending'], union['total']), (1, 2))
        self.assertEqual(list(union['members'][key]['targets']), ['device'])

    def test_anchor_event_requires_the_same_specialization(self):
        key = 'ARKit:s:added'
        name = 'AnchorUpdate.Event.added'
        row = dict(declaration='case added', name=name, introduced='1.0.0',
                   specialization={'AnchorType': 'WorldAnchor'})
        doc = dict(sdk='one', minimum='1.0', frameworks={'ARKit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=name, status='swift-wrapper', managed='WorldAnchorUpdateEvent.Added',
                                    anchorType='WorldAnchor',
                                    imports={'get': dict(method='wrapper', entryPoint='$sBridge')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        catalog.swift_inventory({'device': doc})
        row['specialization'] = {'AnchorType': 'HandAnchor'}
        with self.assertRaisesRegex(ValueError, 'generic specialization'):
            catalog.swift_inventory({'device': doc})

    def test_sequence_uses_concrete_array_element(self):
        key = 'RealityKit:s:init'
        name = 'JointTransforms.init(_:)'
        row = dict(declaration='init<S>(_ transforms: S) where S : Sequence, S.Element == Transform',
                   name=name, introduced='1.0.0', specialization={'S': '[Transform]'})
        doc = dict(sdk='one', minimum='1.0', frameworks={'RealityKit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=name, status='swift-wrapper', managed='JointTransforms.Create',
                                    sequenceElement='Transform',
                                    imports={'call': dict(method='wrapper', entryPoint='$sBridge')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        catalog.swift_inventory({'device': doc})
        row['specialization'] = {'S': '[Float]'}
        with self.assertRaisesRegex(ValueError, 'generic specialization'):
            catalog.swift_inventory({'device': doc})

    def test_action_type_is_distinct_from_an_animation_value(self):
        key = 'RealityKit:s:duration'
        row = dict(declaration='var duration: TimeInterval', name='ActionAnimation.duration', introduced='2.0.0',
                   specialization={'ActionType': 'SetEntityEnabledAction'})
        doc = dict(sdk='one', minimum='1.0', frameworks={'RealityKit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=row['name'], status='swift-wrapper', managed='Animation.Duration',
                                    animationValue='SetEntityEnabledAction',
                                    imports={'get': dict(method='wrapper', entryPoint='$sBridge')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        catalog.swift_inventory({'device': doc})
        row['specialization'] = {'Value': 'SetEntityEnabledAction'}
        with self.assertRaisesRegex(ValueError, 'generic specialization'):
            catalog.swift_inventory({'device': doc})

    def test_modifier_evidence_must_belong_to_the_bound_wrapper(self):
        key = 'SwiftUI:s:modifier'
        proof = dict(entryPoint='$sBridge', body='$sBridgeClosure', swiftModifier='$smodifier')
        row = dict(declaration='func demo()', name='View.demo()', introduced=None, modifierCall=proof)
        doc = dict(sdk='one', minimum='1.0', frameworks={'SwiftUI': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=row['name'], status='swift-wrapper', managed='AnyView.Demo',
                                    imports={'call': dict(method='wrapper', entryPoint='$sBridge')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        index = catalog.swift_inventory({'device': doc})
        target = decode(catalog.render(index))['members'][key]['targets']['device']
        self.assertEqual(target['modifierCall'], proof)
        for field in (dict(entryPoint='$sOther'), dict(body='$sOtherClosure'), dict(swiftModifier='')):
            row['modifierCall'] = dict(proof, **field)
            with self.assertRaisesRegex(ValueError, 'modifier call evidence'):
                catalog.swift_inventory({'device': doc})

    def test_camera_pixels_require_the_specific_getter(self):
        key = 'ARKit:s:regionvp'
        proof = dict(entryPoint='$sB', body='$sB', pixelGetter='$sregionvg')
        row = dict(declaration='var pixelBuffer: CVReadOnlyPixelBuffer? { get }',
                   name='CameraRegionAnchor.pixelBuffer', introduced=None, pixelBufferCall=proof)
        doc = dict(sdk='one', minimum='1.0', frameworks={'ARKit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=row['name'], status='swift-wrapper', managed='CameraRegionAnchor.PixelBuffer',
                                    imports={'get': dict(method='wrapper', entryPoint='$sB')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        data = decode(catalog.render(catalog.swift_inventory({'device': doc})))
        self.assertEqual(data['members'][key]['targets']['device']['pixelBufferCall'], proof)
        for field in proof:
            row['pixelBufferCall'] = dict(proof, **{field: '$sOther'})
            with self.assertRaisesRegex(ValueError, 'Core Video getter evidence'):
                catalog.swift_inventory({'device': doc})

    def test_mesh_indexer_requires_distinct_complete_typed_pairs(self):
        name = 'MeshResource.Part.subscript(_:)'
        value = dict(status='swift-wrapper', managed='SwiftBindings.RealityKit.MeshResourcePart.Item')
        imports = {}
        for suffix in ('Positions', 'Normals', 'Tangents', 'TriangleIndices', 'TextureCoordinates',
                       'UVs', 'BlendShapeOffsets', 'JointInfluences'):
            for role in ('get', 'set'):
                method = 'vsbmesh0' + role + suffix.lower()
                imports[role + suffix] = dict(method=method, entryPoint='$sBridge' + method)
        self.assertTrue(catalog.valid_imports('RealityKit', name, value, imports))
        self.assertFalse(catalog.valid_imports('RealityKit', 'MeshDescriptor.subscript(_:)', value, imports))
        self.assertFalse(catalog.valid_imports('RealityKit', name, value, dict(imports, setUVs=imports['getUVs'])))
        self.assertFalse(catalog.valid_imports('RealityKit', name, value, {'get': imports['getUVs']}))
        del imports['setNormals']
        self.assertFalse(catalog.valid_imports('RealityKit', name, value, imports))

    def test_component_accessor_requires_its_own_target(self):
        key = 'RealityKit:s:Typedip'
        proof = dict(entryPoint='$sBridge', body='$sBridge', callee='$sOptimized', target='$sTypedig',
                     signature='RealityKit.Entity.ComponentSet.subscript.getter : <A>(optimized: A.Type) -> A?')
        row = dict(name='Entity.ComponentSet.subscript(_:)', declaration='subscript<T>(type: T.Type) -> T?',
                   introduced=None, componentCalls=dict(get=proof))
        doc = dict(sdk='one', minimum='1.0', frameworks={'RealityKit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=row['name'], status='swift-wrapper', managed='EntityComponentSet.GetOptimized',
                                    imports={'get': dict(method='wrapper', entryPoint='$sBridge')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        catalog.swift_inventory({'device': doc})
        row['name'] = doc['bound'][key]['name'] = 'Entity.Observable.Components.subscript(_:)'
        proof['signature'] = proof['signature'].replace('.ComponentSet.', '.Observable.Components.')
        catalog.swift_inventory({'device': doc})
        for change in (dict(entryPoint='$sOther'), dict(target='$sTypedis'), dict(callee=''),
                       dict(signature=proof['signature'].replace('getter', 'setter'))):
            row['componentCalls'] = dict(get=dict(proof, **change))
            with self.assertRaisesRegex(ValueError, 'RealityKit component evidence'):
                catalog.swift_inventory({'device': doc})

    def test_mesh_constructor_requires_correct_overload_and_entry(self):
        key = 'RealityKit:s:extrude'
        proof = dict(entryPoint='$sBridge', body='$sBridge', call='$sAsync',
                     signature='RealityKit.MeshResource.init(extruding: Foundation.AttributedString) async throws')
        row = dict(name='MeshResource.init(extruding:)', declaration='init(extruding: AttributedString) async throws',
                   introduced=None, meshCalls=dict(call=proof))
        doc = dict(sdk='one', minimum='1.0', frameworks={'RealityKit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=row['name'], status='swift-async', managed='MeshResource.CreateExtrudingAsync',
                                    imports={'call': dict(method='wrapper', entryPoint='$sBridge')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        catalog.swift_inventory({'device': doc})
        for change in (dict(entryPoint='$sOther'), dict(signature=proof['signature'].replace(' async', '')),
                       dict(signature='RealityKit.MeshResource.generate() async throws')):
            row['meshCalls'] = dict(call=dict(proof, **change))
            with self.assertRaisesRegex(ValueError, 'RealityKit mesh evidence'):
                catalog.swift_inventory({'device': doc})

    def test_entity_indexer_must_use_the_path_getter(self):
        key = 'RealityKit:s:Entityip'
        proof = dict(entryPoint='$sBridge', body='$sBridge', call='$sPath',
                     signature='RealityKit.Entity.subscript.getter : (RealityKit.BindTarget.EntityPath) -> RealityKit.Entity?')
        row = dict(name='Entity.subscript(_:)', declaration='subscript(entityPath: BindTarget.EntityPath) -> Entity?',
                   introduced=None, sceneCalls=dict(get=proof))
        doc = dict(sdk='one', minimum='1.0', frameworks={'RealityKit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=row['name'], status='swift-wrapper', managed='Entity.Item',
                                    imports={'get': dict(method='wrapper', entryPoint='$sBridge')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        catalog.swift_inventory({'device': doc})
        proof['signature'] = proof['signature'].replace('RealityKit.BindTarget.EntityPath', 'Swift.Int')
        with self.assertRaisesRegex(ValueError, 'RealityKit scene evidence'):
            catalog.swift_inventory({'device': doc})

    def test_scene_accessors_require_separate_calls_and_typed_slots(self):
        key = 'RealityKit:s:Servicevp'
        name = 'Scene.synchronizationService'
        imports = {role: dict(method=role, entryPoint='$s' + role) for role in ('get', 'set')}
        value = '(any SynchronizationService)?'
        calls = {role: dict(entryPoint='$s' + role, body='$s' + role,
                            signature='RealityKit.' + name + '.' + role + 'ter : RealityKit.SynchronizationService?',
                            call='#' + name + '!' + role + 'ter', methodType='(Scene) -> ' + method)
                 for role, method in [('get', '() -> ' + value), ('set', '(' + value + ') -> ()')]}
        row = dict(name=name, declaration='var synchronizationService: ' + value + ' { get set }',
                   introduced=None, sceneCalls=calls)
        doc = dict(sdk='one', minimum='1.0', frameworks={'RealityKit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=name, status='swift-wrapper', managed='Scene.SynchronizationService',
                                    imports=imports)}, boundDeclarations={key: row}, notGenerated={}, requires={})
        catalog.swift_inventory({'device': doc})
        for bad in (dict(get=calls['get']), dict(calls, set=calls['get']),
                    dict(calls, set=dict(calls['set'], methodType='(Scene) -> () -> ()')),
                    dict(calls, get=dict(calls['get'], call='#Scene.timebase!getter'))):
            row['sceneCalls'] = bad
            with self.assertRaisesRegex(ValueError, 'RealityKit scene evidence'):
                catalog.swift_inventory({'device': doc})

    def test_scene_proof_is_scoped_to_the_same_method_and_entry(self):
        key = 'RealityKit:s:iterator'
        proof = dict(entryPoint='$sBridge', body='$sBridge', call='$sNext',
                     signature='RealityKit.QueryResult.Iterator.next() -> A?')
        row = dict(name='QueryResult.Iterator.next()', declaration='mutating func next() -> Element?',
                   introduced=None, sceneCalls=dict(call=proof))
        doc = dict(sdk='one', minimum='1.0', frameworks={'RealityKit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=row['name'], status='swift-wrapper', managed='EntityQueryIterator.Next',
                                    imports={'call': dict(method='next', entryPoint='$sBridge')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        data = decode(catalog.render(catalog.swift_inventory({'device': doc})))
        self.assertEqual(data['members'][key]['targets']['device']['sceneCalls']['call'], proof)
        for field in (dict(entryPoint='$sOther'), dict(body='$sOther'), dict(call=''),
                      dict(signature='RealityKit.QueryResult.Iterator.nextOther() -> A?')):
            row['sceneCalls'] = dict(call=dict(proof, **field))
            with self.assertRaisesRegex(ValueError, 'RealityKit scene evidence'):
                catalog.swift_inventory({'device': doc})

    def test_metal_evidence_belongs_to_the_bound_property(self):
        key = 'ARKit:s:source'
        proof = dict(entryPoint='$sBridge', body='$sBridge', call='$sSource',
                     signature='ARKit.GeometrySource.buffer.getter : __C.MTLBuffer')
        row = dict(declaration='var buffer: any MTLBuffer { get }', name='GeometrySource.buffer',
                   introduced=None, metalCalls=dict(get=proof))
        doc = dict(sdk='one', minimum='1.0', frameworks={'ARKit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=row['name'], status='swift-wrapper', managed='GeometrySource.Buffer',
                                    imports={'get': dict(method='wrapper', entryPoint='$sBridge')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        data = decode(catalog.render(catalog.swift_inventory({'device': doc})))
        self.assertEqual(data['members'][key]['targets']['device']['metalCalls']['get'], proof)
        for field in (dict(entryPoint='$sOther'), dict(body='$sOther'), dict(call=''), dict(signature='other')):
            row['metalCalls'] = dict(get=dict(proof, **field))
            with self.assertRaisesRegex(ValueError, 'Metal getter evidence'):
                catalog.swift_inventory({'device': doc})

    def test_generic_arguments_survive_rendering(self):
        key = 'SwiftUI:s:picker'
        spec = {'SelectionValue': 'String'}
        name = 'Picker.init(selection:content:label:)'
        row = dict(declaration='init(selection: Binding<SelectionValue>)', name=name,
                   introduced=None, specialization=spec)
        doc = dict(sdk='one', minimum='1.0', frameworks={'SwiftUI': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=name, status='swift-wrapper', managed='ViewFactory.CreatePicker',
                                    builderSpecialization=spec,
                                    imports={'call': dict(method='wrapper', entryPoint='$sBridge')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        data = decode(catalog.render(catalog.swift_inventory({'device': doc})))
        self.assertEqual(data['members'][key]['targets']['device']['specialization'], spec)
        row['specialization'] = {'SelectionValue': 'Int'}
        with self.assertRaisesRegex(ValueError, 'generic specialization'):
            catalog.swift_inventory({'device': doc})

    def test_metal_vtable_proof_is_exact(self):
        key = 'RealityKit:s:17RealityFoundation15TextureResourceC8DrawableC7textureSo10MTLTexture_pvp'
        name = 'TextureResource.Drawable.texture'
        proof = dict(entryPoint='$sBridge', body='$sBridge', call='#' + name + '!getter',
                     methodType='(TextureResource.Drawable) -> () -> any MTLTexture',
                     signature='RealityKit.' + name + '.getter : __C.MTLTexture')
        row = dict(declaration='var texture: any MTLTexture { get }', name=name,
                   introduced=None, metalCalls=dict(get=proof))
        doc = dict(sdk='one', minimum='1.0', frameworks={'RealityKit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=name, status='swift-wrapper', managed='Drawable.Texture',
                                    imports={'get': dict(method='wrapper', entryPoint='$sBridge')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        catalog.swift_inventory({'device': doc})
        for field in (dict(methodType='other'), dict(call='#Other!getter'), dict(body='$sOther')):
            row['metalCalls'] = dict(get=dict(proof, **field))
            with self.assertRaisesRegex(ValueError, 'Metal getter evidence'):
                catalog.swift_inventory({'device': doc})

    def test_inconsistent_swift_reports_are_rejected(self):
        key = 'Kit:s:precise'
        row = dict(declaration='func go()', name='Thing.go()', introduced=None)
        doc = dict(sdk='one', minimum='1.0', frameworks={'Kit': dict(public=1, bound=1, missing=0)},
                   bound={key: dict(name=row['name'], status='swift-wrapper', managed='Managed.Go',
                                    imports={'call': dict(method='go', entryPoint='$sGo')})},
                   boundDeclarations={key: row}, notGenerated={}, requires={})
        for invalid in [dict(doc, sdk='two'), dict(doc, bound={key: dict(doc['bound'][key], imports={})}),
                        dict(doc, boundDeclarations={}), dict(doc, notGenerated={key: row}),
                        dict(doc, frameworks={'Kit': dict(public=2, bound=1, missing=1)}),
                        dict(doc, requires={key: '2.0.0'}), dict(doc, boundDeclarations={key: dict(row, name='Other')})]:
            with self.assertRaises(ValueError):
                catalog.swift_inventory({'device': doc, 'simulator': invalid})

    def test_bgen_index_excludes_deprecated_reference_types_and_keeps_missing_members(self):
        row = dict(framework='Kit', name='Delegate', kind='class', id='clang', status='available',
                   declaration='@interface Delegate', minimum=[1, 0, 0], exports=['Kit.Delegate'])
        legacy = dict(row, status='deprecated', id='old')
        missing = dict(row, name='Delegate.onEvent', kind='method', id='member', status='introduced-later')
        del missing['exports']
        doc = dict(sdk='one', minimum='1.0', counts={'exported': 2, 'introduced-later': 1},
                   symbols=[row, legacy, missing])
        result = catalog.header_inventory({'device': doc, 'simulator': doc})
        self.assertEqual((result['total'], result['pending']), (2, 1))
        self.assertEqual(set(result['members']), {'Kit:clang', 'Kit:member'})
        self.assertEqual(decode(catalog.render(result))['scope'], 'headers')
        for bad in [dict(doc, counts={}), dict(doc, symbols=[row, row, missing]),
                    dict(doc, symbols=[row, dict(legacy, status='unavailable'), missing]),
                    dict(doc, symbols=[row, dict(legacy, status='available', exports=[]), missing])]:
            with self.assertRaises(ValueError):
                catalog.header_inventory({'device': bad})

    def test_unrelated_baselines_and_unknown_states_are_rejected(self):
        for before in (inventory(rid='sim'), dict(inventory(), sdk='other'),
                       dict(inventory(), minimum='other'), inventory('not-generated')):
            with self.assertRaises(ValueError):
                catalog.render(inventory('adapter'), before)


if __name__ == '__main__':
    unittest.main()
