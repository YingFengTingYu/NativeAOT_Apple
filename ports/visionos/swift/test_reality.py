"""Check RealityKit's selected event metatypes and per-overload projection."""
import unittest

from emit import Emitter
from reality_components import component_types, event_components, shared_ids
from reality_events import PATHS, emit_path, tokens


class SharedSurfaceTests(unittest.TestCase):
    def test_nested_extension_result_keeps_owner_and_initializer(self):
        from event_audit import signature
        owner = 'AnchoringComponent.AccessoryAnchoringSource.AccessoryType'
        declaration = '{0}.' + owner + '.init(from: Swift.Decoder) throws -> {0}.' + owner
        sdk = signature(declaration.format('RealityFoundation'))
        self.assertEqual(sdk, signature(declaration.format('(extension in RealityFoundation):RealityKit')))
        self.assertNotEqual(sdk, signature(declaration.format('Other')))
        self.assertNotEqual(sdk, signature(declaration.replace('Decoder', 'Encoder').format('RealityKit')))

    def test_texture_requires_applied_typed_vtable_slot(self):
        from mesh_audit import texture_calls, TEXTURE_SLOT
        abi = '$@convention(method) (@guaranteed TextureResource.Drawable) -> @owned any MTLTexture'
        body = ('%2 = class_method %1, #TextureResource.Drawable.texture!getter : '
                '(TextureResource.Drawable) -> () -> any MTLTexture, ' + abi + '\n%3 = apply %2(%1) : ' + abi)
        self.assertEqual([TEXTURE_SLOT], list(texture_calls(body)))
        for wrong in ['apply %4(%1)', 'apply %2(%0)', 'unused']:
            self.assertFalse(list(texture_calls(body.replace('apply %2(%1)', wrong))))

    def test_adapter_types_leave_nested_values_discoverable(self):
        from emit import discover_types
        rows = [dict(name=name, kind='struct', generic=False, view=False, status='available')
                for name in ['Container', 'Container.Child']]
        self.assertEqual(['Container.Child'], discover_types(rows, dict(
            types=[], adapterTypes=['Container'], typeDiscovery='all')))

    def test_discovery_keeps_only_shared_available_overloads(self):
        def row(key, status='available'):
            return dict(id=key, name='Session.run(_:)', status=status)
        device = [row('present'), row('future', 'introduced-later'), row('device'), row('removed')]
        simulator = [row('present'), row('future', 'introduced-later'), row('other'), row('removed', 'unavailable')]
        self.assertEqual({'present', 'future'}, shared_ids([device, simulator]))
        self.assertEqual(4, len(device))


class ViewBodyTests(unittest.TestCase):
    def test_view_body_imports_are_unique_and_checked(self):
        import json
        import adapters
        from emit import HERE
        config = json.loads((HERE / 'platform.json').read_text())
        emitter = Emitter('Bridge', set())
        guards = [dict(name=name, status='available', introduced='1.0.0') for name in
                  ('ImmersionChangeContext.amount', 'WritableDocument', 'FileWrapperDocumentWriter')]
        for (module, name), (signature, symbol, role) in adapters.BODIES.items():
            mapping = {name: config[module]['adapters'][name]}
            row = dict(name=name, id='s:' + name, declaration=signature, kind='property', status='available')
            adapters.append(emitter, module, [row, *guards], mapping, set())
            entry = emitter.report[-1]
            self.assertEqual(entry['imports'], {role: dict(method=symbol, entryPoint='@' + symbol + '@')})
            self.assertEqual(entry['managed'], 'SwiftBindings.' + module + '.' + mapping[name])
            for change in [dict(kind='method'), dict(declaration=signature.replace('get', 'get set')),
                           dict(status='unavailable'), dict(status='introduced-later')]:
                with self.subTest(name=name, change=change), self.assertRaises(ValueError):
                    adapters.append(Emitter('Bridge', set()), module, [{**row, **change}], mapping, set())
        self.assertEqual('\n'.join(emitter.swift).count('public func vsbviewbody('), 1)


class SceneTests(unittest.TestCase):
    def test_entity_path_requires_the_getter_of_the_matching_subscript(self):
        from mesh_audit import mesh_calls
        from unittest.mock import patch
        row = dict(module='RealityKit', name='Entity.subscript(_:)', id='s:17RealityFoundationPathip',
                   status='swift-wrapper', imports={'get': dict(entryPoint='$sLookup')})
        body = '%0 = function_ref @$s17RealityFoundationPathig : impl'
        with patch('mesh_audit.signatures_for', lambda names: {n: n for n in names}):
            proof = mesh_calls({'$sLookup': body}, {'$sLookup'}, [row])
            call = proof['RealityKit:' + row['id']]['sceneCalls']['get']
            self.assertEqual(call['call'], '$s17RealityFoundationPathig')
            with self.assertRaisesRegex(ValueError, 'Unexpected scene dispatch'):
                mesh_calls({'$sLookup': body.replace('Pathig', 'Pathis')}, {'$sLookup'}, [row])

    def test_motion_disambiguates_transform_and_matrix(self):
        from mesh_audit import mesh_calls
        from unittest.mock import patch
        row = dict(module='RealityKit', name='HasTransform.move(to:relativeTo:duration:timingFunction:)',
                   id='s:17RealityFoundationTransform', status='swift-wrapper',
                   imports={'call': dict(entryPoint='$sMove')})
        call = '%0 = function_ref @$s17RealityFoundationTransform : impl'
        with patch('mesh_audit.signatures_for', lambda names: {n: n for n in names}):
            verified = mesh_calls({'$sMove': call}, {'$sMove'}, [row])
            evidence = verified['RealityKit:' + row['id']]['sceneCalls']['call']
            self.assertEqual('$s17RealityFoundationTransform', evidence['call'])
            with self.assertRaisesRegex(ValueError, 'Unexpected scene dispatch'):
                mesh_calls({'$sMove': call.replace('Transform', 'Matrix'), '$sOther': call}, {'$sMove'}, [row])
            with self.assertRaisesRegex(ValueError, 'Missing compiled'):
                mesh_calls({'$sMove': call}, set(), [row])

    def test_query_specializations_require_the_sdk_signature(self):
        from reality_queries import QUERIES, append_queries
        rows = [dict(name=name, kind=kind, declaration=signature, status='available', id='s:' + name)
                for name, (kind, signature, _, _) in QUERIES.items()]
        types = {'Entity', 'EntityQuery', 'Scene'}
        emitter = Emitter('Bridge', set())
        append_queries(emitter, rows, types)
        self.assertEqual(set(QUERIES), {r['name'] for r in emitter.report})
        with self.assertRaises(ValueError):
            append_queries(emitter, rows, types - {'Entity'})
        rows[0]['declaration'] += ' throws'
        with self.assertRaisesRegex(ValueError, 'Unexpected RealityKit'):
            append_queries(emitter, rows, types)


class MetalTests(unittest.TestCase):
    def test_realitykit_borrows_checked_commands_and_adopts_owned_results(self):
        from emit import qualify_platform_types, cs_type, adopt_object
        row = dict(kind='method', name='LowLevelBuffer.read(using:)', parameters=['any MTLCommandBuffer'],
                   result='any MTLBuffer', declaration='final func read(using commandBuffer: any MTLCommandBuffer) -> any MTLBuffer')
        projected = qualify_platform_types(row, 'RealityKit')
        self.assertEqual(cs_type(projected['parameters'][0]), 'global::Metal.IMTLCommandBuffer')
        self.assertEqual(cs_type(projected['result']), 'global::Metal.IMTLBuffer')
        self.assertIn('AdoptMetalBuffer', adopt_object(projected['result']))
        app = qualify_platform_types(row, 'AppSwift')
        self.assertEqual(app['parameters'], row['parameters'])
        self.assertEqual(app['result'], row['result'])
        unsafe = dict(row, name='Contents.Slice.slice(unsafeBuffer:)', parameters=['any MTLBuffer'])
        self.assertEqual(qualify_platform_types(unsafe, 'RealityKit')['parameters'], ['any MTLBuffer'])

    def test_texture_channels_and_optional_protocol_positions(self):
        from emit import qualify_platform_types, cs_type, abi_type
        row = dict(kind='method', name='check', parameters=['(any MTLTexture)?', '(any MTLBuffer)?', 'MTLIndexType'],
                   result='MTLTextureSwizzleChannels', declaration='')
        result = qualify_platform_types(row, 'RealityKit')
        self.assertEqual([cs_type(t) for t in result['parameters']],
                         ['global::Metal.IMTLTexture?', 'global::Metal.IMTLBuffer?', 'global::Metal.MTLIndexType'])
        self.assertEqual(abi_type(result['result']), ('UInt32', 'uint'))
        self.assertEqual(cs_type(result['result']), 'global::Metal.MTLTextureSwizzleChannels')

    def test_only_read_only_results_use_a_retained_protocol_object(self):
        from emit import qualify_platform_types, cs_type, abi_type, adopt_object, retain_object
        row = dict(kind='property', parameters=[], result='(any MTLTexture)?',
                   declaration='var environmentTexture: (any MTLTexture)? { get }')
        result = qualify_platform_types(row, 'ARKit')['result']
        self.assertEqual('global::Metal.IMTLTexture?', cs_type(result))
        self.assertEqual('(value).map { Unmanaged.passRetained($0 as AnyObject).toOpaque() }',
                         retain_object(result, 'value'))
        self.assertEqual('data == 0 ? null : global::Foundation.SwiftFoundation.AdoptMetalTexture(data)',
                         adopt_object(result))
        for change in [dict(parameters=['any MTLBuffer']), dict(kind='method'),
                       dict(declaration='var texture: (any MTLTexture)? { get set }')]:
            self.assertNotIn('metal_result', qualify_platform_types({**row, **change}, 'ARKit'))
        self.assertNotIn('metal_result', qualify_platform_types(row, 'AppSwift'))
        fmt = dict(row, result='MTLVertexFormat', declaration='var format: MTLVertexFormat { get }')
        self.assertEqual(('UInt64', 'ulong'), abi_type(qualify_platform_types(fmt, 'ARKit')['result']))

    def test_getter_must_be_unique_and_linked(self):
        from mesh_audit import mesh_calls
        from unittest.mock import patch
        row = dict(module='ARKit', name='GeometrySource.buffer', metalResult='any MTLBuffer',
                   id='s:5ARKitSourcevp', status='swift-wrapper', imports={'get': dict(entryPoint='$sBridge')})
        call = '%0 = function_ref @$s5ARKitSourcevg : impl'
        with patch('mesh_audit.signatures_for', lambda names: {n: n for n in names}):
            for body in ('', call.replace('Source', 'Element'), call + chr(10) + call):
                with self.assertRaisesRegex(ValueError, 'Unexpected Metal dispatch'):
                    mesh_calls({'$sBridge': body, '$sOther': call}, {'$sBridge'}, [row])
            with self.assertRaisesRegex(ValueError, 'Missing compiled'):
                mesh_calls({'$sBridge': call}, set(), [row])


class MeshTests(unittest.TestCase):
    def test_mesh_types_are_qualified_only_for_the_consumer(self):
        from emit import qualify_platform_types, cs_type
        data = dict(parameters=['Path', 'MeshAnchor', 'PlaneAnchor'], result='Path?')
        projected = qualify_platform_types(data, 'RealityKit')
        self.assertEqual(['SwiftUI.Path', 'ARKit.MeshAnchor', 'ARKit.PlaneAnchor'], projected['parameters'])
        self.assertEqual('global::SwiftBindings.SwiftUI.Path?', cs_type(projected['result']))
        for module in ('SwiftUI', 'ARKit'):
            other = qualify_platform_types(data, module)
            self.assertEqual(data['parameters'], other['parameters'])
            self.assertEqual(data['result'], other['result'])

    def test_expected_overload_must_be_reachable_from_its_own_entry(self):
        from mesh_audit import mesh_calls
        from unittest.mock import patch
        row = dict(module='RealityKit', name='MeshResource.init(extruding:extrusionOptions:)',
                   id='s:17RealityFoundationInit', status='swift-async',
                   imports={'call': dict(entryPoint='$sBridge')})
        functions = {'$sBridge': '%1 = function_ref @$sBridgeJob : impl',
                     '$sBridgeJob': '%2 = function_ref @$s10RealityKitInit : impl',
                     '$sOther': '%3 = function_ref @$s10RealityKitInit : impl'}
        def names(args, **kwargs):
            labels = {'$s17RealityFoundationInit': 'RealityFoundation.MeshResource.init(extruding: SwiftUI.Path) async throws',
                      '$s10RealityKitInit': 'RealityKit.MeshResource.__allocating_init(extruding: SwiftUI.Path) async throws',
                      '$s10RealityKitSync': 'RealityKit.MeshResource.init(extruding: SwiftUI.Path) throws'}
            return chr(10).join(labels[t] for t in args[3:])
        with patch('mesh_audit.subprocess.check_output', names):
            verified = mesh_calls(functions, {'$sBridge'}, [row])
            self.assertEqual('$sBridgeJob', next(iter(verified.values()))['meshCalls']['call']['body'])
            functions['$sBridgeJob'] = '%2 = function_ref @$s10RealityKitSync : impl'
            with self.assertRaisesRegex(ValueError, 'Unexpected mesh dispatch'):
                mesh_calls(functions, {'$sBridge'}, [row])


class RealityEventTests(unittest.TestCase):
    def test_component_selection_and_metatypes(self):
        row = dict(name='Shadow.Light', kind='class', generic=False, component=True,
                   status='introduced-later', introduced='4.2.1')
        rows = [row, dict(row, name='Generic', generic=True), dict(row, name='NotComponent', component=False),
                dict(row, name='Protocol', kind='protocol'), dict(row, name='Unavailable', status='unavailable')]
        self.assertEqual(component_types(rows), {'Shadow.Light'})
        self.assertEqual(event_components(['Z'], {'Z', 'B', 'A'}), ['Z', 'A', 'B'])
        with self.assertRaises(ValueError):
            event_components(['Absent'], component_types(rows))
        swift, cs = tokens(rows, {'components': ['Shadow.Light']}, component_types(rows))
        self.assertIn('type = RealityKit.Shadow.Light.self', swift)
        self.assertIn('ComponentType ShadowLight', cs)
        self.assertIn('Require(4, 2, 1)', cs)

    def test_version_guard_does_not_rewrite_event_factory(self):
        row = dict(name='SceneEvents.Tracking', kind='struct', generic=False,
                   status='introduced-later', introduced='3.2.1')
        swift, cs = tokens([row], {'SceneEvents': ['Tracking']}, {'SceneEvents.Tracking'})
        self.assertIn('#available(visionOS 3.2.1, *)', swift)
        self.assertIn('SupportedOSPlatform("visionos3.2.1")', cs)
        self.assertIn('Require(3, 2, 1); return new(1, static raw => new SceneEventsTracking(raw));', cs)
        for invalid in ([], [row, row], [dict(row, status='unavailable')], [dict(row, generic=True)]):
            with self.assertRaises(ValueError):
                tokens(invalid, {'SceneEvents': ['Tracking']}, {'SceneEvents.Tracking'})

    def test_distinct_dispatch_for_each_overload(self):
        emitter = Emitter('Bridge', set())
        for name, path in PATHS.items():
            emit_path(emitter, dict(name=name, path=name.split('.'), id='test:' + name), path)
            native, cs = emitter.swift[-1], emitter.managed[-1]
            if 'Protocol.' in name:
                self.assertIn('C: RealityViewContentProtocol', native)
                self.assertIn('this IRealityViewContent content', cs)
            elif 'Content.' in name:
                self.assertIn('host.subscribe(', native)
                self.assertNotIn('C: RealityViewContentProtocol', native)
            if 'subscribe(' in name:
                self.assertIn('[weak sink]', native)
                self.assertIn('token.cancel', native)
            self.assertEqual(':on:' in name, 'on: vsbSource(source)' in native)
            self.assertEqual('componentType:' in name, 'componentType: vsbComponent(component)' in native)
            self.assertIn('vsbrk' + path + '(', cs)
        imports = [row['imports']['call']['method'] for row in emitter.report]
        self.assertEqual(len(imports), len(set(imports)))
        self.assertEqual(len(imports), 9)


class ComponentAuditTests(unittest.TestCase):
    def test_component_abi_renames_are_scoped_to_exact_subscript(self):
        from typed_components import abi_signature, TYPED
        for role in ('getter', 'setter'):
            for key, item in TYPED.items():
                head = f'RealityKit.Entity.ComponentSet.subscript.{role} : <A where A: RealityKit.{item.constraint}>'
                original = head + '(A.Type) -> A?'
                if item.abi == 'optimized':
                    optimized = head + '(optimized: A.Type) -> A?'
                    self.assertEqual(abi_signature(key, original), optimized)
                    with self.assertRaises(ValueError):
                        abi_signature(key, optimized)
                elif item.abi == 'componentType':
                    labeled = head + '(componentType: A.Type) -> A?'
                    self.assertEqual(abi_signature(key, labeled), original)
                    with self.assertRaises(ValueError):
                        abi_signature(key, original)
                else:
                    self.assertEqual(abi_signature(key, original), original)

    def test_component_optimized_wrapper_rejects_older_unlabeled_dispatch(self):
        from typed_components import OWNER
        from component_audit import component_calls
        from unittest.mock import patch
        entry = '$sWrapper'
        row = dict(module='RealityKit', name='Entity.ComponentSet.subscript(_:)', status='swift-wrapper',
                   id='s:Genericip', imports={'get': {'entryPoint': entry}}, managed=OWNER + 'GetOptimized')
        functions = {entry: ' %0 = function_ref @$sRealityComponentSet : '}
        head = 'RealityKit.Entity.ComponentSet.subscript.getter : <A where A: RealityKit.Component>'
        names = {'$sGenericig': head + '(A.Type) -> A?', '$sRealityComponentSet': head + '(optimized: A.Type) -> A?'}
        with patch('component_audit.demangle', return_value=names):
            component_calls(functions, {entry}, [row])
            names['$sRealityComponentSet'] = names['$sGenericig']
            with self.assertRaisesRegex(ValueError, 'overload mismatch'):
                component_calls(functions, {entry}, [row])

    def test_same_name_does_not_identify_an_overload(self):
        from reality_components import component_member, ACTOR
        declaration = ACTOR + 'func set<T>(_ component: T) where T : Component'
        row = dict(name='Entity.ComponentSet.set(_:)', declaration=declaration, status='available')
        other = dict(row, declaration=declaration.replace('T : Component', 'T : Other'))
        self.assertEqual(component_member([row, other], 'set(_:)', declaration), row)
        for invalid in ([other], [row, row], [dict(row, status='unavailable')]):
            with self.assertRaises(ValueError):
                component_member(invalid, 'set(_:)', declaration)

    def test_generic_getter_cannot_claim_dynamic_subscript(self):
        from component_audit import component_calls
        from unittest.mock import patch
        entry = '$sWrapper'
        row = dict(module='RealityKit', name='Entity.ComponentSet.subscript(_:)', status='swift-wrapper',
                   id='s:Dynamicip', imports={'get': {'entryPoint': entry}})
        functions = {entry: ' %0 = function_ref @$sRealityComponentSet : '}
        names = {'$sDynamicig': 'subscript(dynamic)', '$sRealityComponentSet': 'subscript(dynamic)'}
        with patch('component_audit.demangle', return_value=names):
            proof = component_calls(functions, {entry}, [row])
            self.assertEqual(proof['RealityKit:s:Dynamicip']['componentCalls']['get']['target'], '$sDynamicig')
            names['$sRealityComponentSet'] = 'subscript(generic)'
            with self.assertRaisesRegex(ValueError, 'overload mismatch'):
                component_calls(functions, {entry}, [row])


class EventAuditTests(unittest.TestCase):
    def test_module_relocation_preserves_the_full_signature(self):
        from event_audit import signature
        scene = 'RealityFoundation.Scene.publisher(for: RealityFoundation.Event.Type)'
        relocated = '(extension in RealityFoundation):RealityKit.Scene.publisher(for: RealityKit.Event.Type)'
        self.assertEqual(signature(scene), signature(relocated))
        self.assertNotEqual(signature(scene), signature(relocated.replace('for:', 'to:')))
        self.assertNotEqual(signature(scene), signature(relocated.replace('RealityKit.', 'OtherKit.')))

    def test_matching_overload_in_an_unrelated_helper_is_rejected(self):
        from event_audit import event_calls
        from unittest.mock import patch
        entry = '$sWrapper'
        row = dict(module='RealityKit', name='Scene.publisher(for:on:)', status='swift-wrapper',
                   id='s:Expected', imports={'call': {'entryPoint': entry}})
        functions = {entry: ' %0 = function_ref @$sWrapperHelper : ',
                     '$sWrapperHelper': ' %1 = function_ref @$s10RealityKitTarget : ',
                     '$sUnrelated': ' %1 = function_ref @$s10RealityKitOther : '}
        with patch('event_audit.demangle', return_value={'$sExpected': 'publisher(for:on:)',
                                                        '$s10RealityKitTarget': 'publisher(for:on:)',
                                                        '$s10RealityKitOther': 'publisher(for:on:componentType:)'}):
            calls = event_calls('', functions, {entry}, [row])
            self.assertEqual(calls['RealityKit:s:Expected']['callee'], '$s10RealityKitTarget')
            functions['$sUnrelated'], functions['$sWrapperHelper'] = functions['$sWrapperHelper'], functions['$sUnrelated']
            with self.assertRaisesRegex(ValueError, 'overload mismatch'):
                event_calls('', functions, {entry}, [row])


class EntityCollectionTests(unittest.TestCase):
    def test_constrained_sequence_avoids_array_overload(self):
        from reality_collections import lower_sequence, CHILDREN
        method = 'append(contentsOf:preservingWorldTransforms:)'
        decl = ('@MainActor @preconcurrency func append<S>(contentsOf sequence: S, preservingWorldTransforms: Bool = false) '
                'where S : Sequence, S.Element : Entity')
        row = dict(generic=True, parameters=['S', 'Bool'], result='()', path=['Entity', 'ChildCollection', method],
                   declaration=decl, name=CHILDREN + '.' + method)
        converted = lower_sequence(row, CHILDREN)
        self.assertEqual(converted['parameters'], ['[Entity]', 'Bool'])
        self.assertTrue(converted['entity_sequence'])
        self.assertFalse(converted['generic'])
        for wrong in (decl.replace('S.Element : Entity', 'S.Element == Entity'), decl.replace('Sequence', 'Collection')):
            with self.assertRaisesRegex(ValueError, 'Unexpected'):
                lower_sequence(dict(row, declaration=wrong), CHILDREN)
        concrete = dict(row, generic=False, parameters=['[Entity]', 'Bool'])
        self.assertIs(lower_sequence(concrete, CHILDREN), concrete)


class RealityAttachmentTests(unittest.TestCase):
    def test_unique_attachment_calls_and_accessor_roles(self):
        from reality_views import VIEWS, append_views
        rows = []
        for name in VIEWS:
            kind = 'init' if '.init(' in name else ('property' if '(' not in name else 'method')
            if name.startswith('Entity.'):
                kind = 'type.method'
            rows.append(dict(name=name, kind=kind, id=name, status='available'))
        emitter = Emitter('Bridge', set())
        append_views(emitter, rows)
        links = {row['name']: row['imports'] for row in emitter.report}
        self.assertEqual(set(links), set(VIEWS))
        self.assertEqual(set(links['Attachment.content']), {'get', 'set'})
        self.assertEqual(set(links['Attachment.id']), {'get', 'set'})
        calls = [link['method'] for methods in links.values() for link in methods.values()]
        self.assertEqual(len(calls), len(set(calls)))
        rows[0]['status'] = 'introduced-later'
        with self.assertRaisesRegex(ValueError, 'availability'):
            append_views(Emitter('Bridge', set()), rows)
