"""Generator contracts that don't need a live simulator or physical sensors."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from availability import guard_platform
from emit import Emitter
from generate import decorate_managed
from symbols import concrete_self, inventory


def item(path, kind, decl, result='Void', args=(), minimum=None):
    name = '.'.join(path)
    return dict(name=name, path=path, id='test:' + name, kind=kind, declaration=decl,
                parameters=list(args), result=result, provider=False, view=False, generic=False,
                introduced=minimum, status='introduced-later' if minimum else 'available')


class OptionMapTests(unittest.TestCase):
    def test_option_keys_and_hashable_keys_follow_distinct_paths(self):
        emitter = Emitter('Bridge', set())
        emitter.module('MetalKit', [
            item(['Loader'], 'class', 'class Loader'),
            item(['Loader', 'settings'], 'property', 'var settings: [MTKTextureLoader.Option : Any]? { get set }',
                 '[MTKTextureLoader.Option : Any]?'),
            item(['Loader', 'load(_:)'], 'method',
                 'func load(_ opts: [MTKTextureLoader.Option : Any]) async throws -> [AnyHashable : Any]?',
                 '[AnyHashable : Any]?', ['[MTKTextureLoader.Option : Any]']),
            item(['Loader', 'userInfo'], 'property', 'var userInfo: [AnyHashable : Any]? { get set }', '[AnyHashable : Any]?'),
        ], ['Loader'])
        native, cs = '\n'.join(emitter.swift), '\n'.join(emitter.managed)
        self.assertIn('vsbUnpackOptions($0, MTKTextureLoader.Option.init(rawValue:))', native)
        self.assertIn('let map0 = vsbUnpackOptions(a0, MTKTextureLoader.Option.init(rawValue:))', native)
        self.assertIn('vsbPackOptions($0)', native)
        self.assertIn('source as? [AnyHashable: Any]', native)
        self.assertIn('vsbBorrow($0, [AnyHashable: Any].self).value', native)
        self.assertIn('SwiftAny.HashableMap(value)', cs)
        self.assertIn('IReadOnlyDictionary<string, SwiftAny>? Settings', cs)
        self.assertIn('Task<global::Foundation.NSDictionary?>', cs)
        self.assertIn('SwiftFoundation.AdoptDictionary(data)', cs)

    def test_no_raw_string_assumption_for_other_key_types(self):
        from emit import qualify_platform_types
        for key in ('NSNumber', 'MLParameterKey', 'UnknownOption'):
            typ = '[' + key + ' : Any]'
            row = item(['Example', 'read()'], 'method', 'func read()', typ, [typ])
            self.assertEqual(qualify_platform_types(row, 'CoreML')['parameters'], [typ])


class ObjectArrayTests(unittest.TestCase):
    def test_bridge_macios_arrays_and_copy_values_before_suspension(self):
        emitter = Emitter('Bridge', set())
        emitter.module('CoreML', [
            item(['Tensor'], 'class', 'class Tensor'),
            item(['Tensor', 'shape'], 'property', 'var shape: [NSNumber]? { get set }', '[NSNumber]?'),
            item(['Tensor', 'map(_:)'], 'method', 'func map(_ values: [NSValue]) async throws -> [NSNumber]',
                 '[NSNumber]', ['[NSValue]']),
        ], ['Tensor'])
        native, cs = '\n'.join(emitter.swift), '\n'.join(emitter.managed)
        self.assertIn('global::Foundation.NSNumber[]? Shape', cs)
        self.assertIn('SwiftFoundation.PackArray(value)', cs)
        self.assertIn('data == 0 ? null : global::Foundation.SwiftFoundation.AdoptArray<global::Foundation.NSNumber>(data)', cs)
        self.assertIn('Unmanaged.passRetained($0 as Foundation.NSArray)', native)
        self.assertIn('let object0 = Unmanaged<Foundation.NSArray>.fromOpaque(a0).takeUnretainedValue() as! [Foundation.NSValue]', native)
        self.assertNotIn('vsbUnpackArray(a0, CoreML.NSValue.self)', native)

    def test_foundation_keeps_its_existing_local_wrappers(self):
        from emit import qualify_platform_types
        row = item(['Foo', 'all'], 'property', 'var all: [NSNumber] { get }', '[NSNumber]')
        self.assertEqual(qualify_platform_types(row, 'Foundation')['result'], '[NSNumber]')
        self.assertEqual(qualify_platform_types(row, 'CoreML')['result'], '[Foundation.NSNumber]')


class SwiftAnyTests(unittest.TestCase):
    def test_keep_dynamic_values_in_swift_storage_across_optional_and_collection_calls(self):
        emitter = Emitter('Bridge', set())
        emitter.module('Foundation', [
            item(['Container'], 'class', 'class Container'),
            item(['Container', 'value'], 'property', 'var value: Any? { get set }', 'Any?'),
            item(['Container', 'objects'], 'property', 'var objects: [Any] { get set }', '[Any]'),
            item(['Container', 'values'], 'property', 'var values: [String : Any]? { get set }', '[String : Any]?'),
            item(['Container', 'copy(_:)'], 'method', 'func copy(_ value: Any) async throws -> Any?', 'Any?', ['Any']),
        ], ['Container'])
        native, cs = '\n'.join(emitter.swift), '\n'.join(emitter.managed)
        self.assertEqual(native.count('private typealias SwiftAny = Any'), 1)
        self.assertIn('vsbUnpackArray(a0, SwiftAny.self)', native)
        self.assertIn('vsbUnpackMap($0, SwiftAny.self)', native)
        self.assertIn('let input0 = vsbBorrow(a0, SwiftAny.self).value', native)
        self.assertNotIn('Foundation.SwiftAny.self', native)
        self.assertIn('global::SwiftBindings.SwiftAny?', cs)
        self.assertIn('UnpackMap(data, static item => new SwiftAny(item))', cs)
        self.assertIn('Unpack(data, static item => new SwiftAny(item))', cs)
        self.assertIn('data == 0 ? null : new SwiftAny(data)', cs)
        self.assertEqual(cs.count('public sealed class SwiftAny : IDisposable'), 1)
        self.assertLess(cs.index('public sealed class SwiftAny'), cs.index('namespace SwiftBindings.Foundation {'))


class MetalProtocolTests(unittest.TestCase):
    def test_nullable_getter_uses_owned_registrar_result_and_setter_checks_conformance(self):
        emitter = Emitter('Bridge', set())
        emitter.module('MetalKit', [
            item(['View'], 'class', 'class View'),
            item(['View', 'delegate'], 'property', 'weak var delegate: (any MTKViewDelegate)? { get set }',
                 '(any MTKViewDelegate)?'),
            item(['View', 'device'], 'property', 'var device: (any MTLDevice)? { get set }', '(any MTLDevice)?'),
            item(['View', 'encode(_:)'], 'method', 'func encode(_ buffer: any MTLCommandBuffer)',
                 'Void', ['any MTLCommandBuffer']),
        ], ['View'])
        native, cs = '\n'.join(emitter.swift), '\n'.join(emitter.managed)
        for framework, protocol in [('Metal', 'MTLDevice'), ('MetalKit', 'MTKViewDelegate')]:
            self.assertIn(f'as! any {framework}.{protocol}', native)
            self.assertIn(f'BorrowProtocol(value, "{protocol}")', cs)
            self.assertIn(f'GetINativeObject<global::{framework}.I{protocol}>(data, owns: true)', cs)
        self.assertIn('Unmanaged.passRetained($0 as AnyObject)', native)
        self.assertIn('global::Foundation.ObjCHandle.Nil', cs)
        self.assertIn('BorrowProtocol(arg0, "MTLCommandBuffer")', cs)

    def test_raw_mipmap_and_slice_memory_stays_pending(self):
        from emit import qualify_platform_types
        for method in ('Slice.slice', 'MipmapLevel.mip'):
            row = item(['TextureResource', 'Contents', method + '(unsafeBuffer:offset:size:bytesPerRow:)'],
                       'type.method', '', 'Void', ['any MTLBuffer', 'Int', 'Int', 'Int'])
            self.assertEqual(qualify_platform_types(row, 'RealityKit')['parameters'], row['parameters'])

    def test_unregistered_protocol_is_not_a_pointer_fallback(self):
        from emit import qualify_platform_types, external_value
        row = item(['View', 'render()'], 'method', 'func render()', 'any MTL4CommandQueue')
        self.assertFalse(external_value(qualify_platform_types(row, 'MetalKit')['result']))


class NativeRangeTests(unittest.TestCase):
    def test_native_integer_fields_optional_tag_and_array_stride(self):
        emitter = Emitter('Bridge', set())
        emitter.module('UIKit', [
            item(['Selection'], 'class', 'class Selection'),
            item(['Selection', 'range'], 'property', 'var range: NSRange? { get set }', 'NSRange?'),
            item(['Selection', 'slices(_:)'], 'method', 'func slices(_ xs: [NSRange]) -> [NSRange]',
                 '[NSRange]', ['[NSRange]']),
        ], ['Selection'])
        swift = '\n'.join(emitter.swift)
        managed = '\n'.join(emitter.managed)
        self.assertIn('Foundation.NSRange(location: a0[0], length: a0[1])', swift)
        self.assertIn('output[0] = value.location; output[1] = value.length', swift)
        self.assertIn('UnsafeMutablePointer<Int>', swift)
        self.assertIn(', 16) { item, p in', swift)
        self.assertIn('global::Foundation.NSRange?', managed)
        self.assertIn('MemoryMarshal.Cast<global::Foundation.NSRange, nint>', managed)
        self.assertIn('data == 0 ? null : lanes', managed)
        self.assertIn('SwiftHandle.ReadValues<global::Foundation.NSRange>', managed)


class MediaTimeTests(unittest.TestCase):
    def test_shared_time_boxes_optional_result_and_capture_before_suspension(self):
        emitter = Emitter('Bridge', set())
        emitter.module('AVFoundation', [
            item(['Track'], 'class', 'class Track'),
            item(['Track', 'span'], 'property', 'var span: CMTimeRange? { get set }', 'CMTimeRange?'),
            item(['Track', 'sample(at:)'], 'method', 'func sample(at time: CMTime) async throws -> CMTime?',
                 'CMTime?', ['CMTime']),
        ], ['Track'])
        swift = '\n'.join(emitter.swift)
        managed = '\n'.join(emitter.managed)
        self.assertIn('vsbBorrow($0, CoreMedia.CMTimeRange.self).value', swift)
        self.assertIn('let input0 = vsbBorrow(a0, CoreMedia.CMTime.self).value', swift)
        self.assertIn('Task<global::SwiftBindings.CoreMedia.CMTime?>', managed)
        self.assertIn('data == 0 ? null : new global::SwiftBindings.CoreMedia.CMTime(data)', managed)
        self.assertNotIn('new CoreMediaCMTime', managed)

    def test_fixed_width_aliases_and_module_identity(self):
        from emit import qualify_platform_types
        row = item(['Time', 'init()'], 'init', 'init()', 'CMTime', ['CMTimeValue', 'CMTimeScale', 'CMTimeEpoch'])
        local = qualify_platform_types(row, 'CoreMedia')
        self.assertEqual(local['parameters'], ['Int64', 'Int32', 'Int64'])
        self.assertEqual(local['result'], 'CMTime')
        self.assertEqual(qualify_platform_types(row, 'Speech')['result'], 'CoreMedia.CMTime')


class AppGeneratorTests(unittest.TestCase):
    def test_staged_app_generation_does_not_import_platform_audits(self):
        from generate import generate
        class ReachedBridge(Exception):
            pass

        def compile_app(target, module, sources, work, emit_module=False):
            if emit_module:
                return work / 'App.o'
            self.assertEqual(module, 'AppSwiftBridge')
            self.assertTrue(sources[0].is_file())
            raise ReachedBridge

        target = SimpleNamespace(inspect=lambda module, work: [])
        with tempfile.TemporaryDirectory() as root, patch.dict('sys.modules', {'paired_swift': None}), \
                patch('generate.compile_swift', side_effect=compile_app), patch('generate.exported', return_value=set()):
            with self.assertRaises(ReachedBridge):
                generate(target, Path(root), 'Sample', [Path(root) / 'Sample.swift'], {}, 'AppSwiftBridge')


class ViewPropertyTests(unittest.TestCase):
    def test_specializations_require_the_exact_balanced_tuple_and_both_loading_initializers(self):
        import view_wrappers as vw
        rows = [item(name.split('.'), 'init' if decl.startswith('init') else 'method', decl)
                for name, (_, decl) in vw.MEMBERS.items()]
        emitter = Emitter('Bridge', set())
        vw.append(emitter, rows)
        self.assertEqual(len({r['id'] for r in emitter.report}), 14)
        source = '\n'.join(emitter.swift)
        self.assertEqual(source.count('@UIView.Invalidating('), 10)
        self.assertEqual(source.count('@UIViewController.ViewLoading '), 2)
        self.assertIn('defer { view.notify = previous }', source)
        managed = '\n'.join(emitter.managed)
        self.assertEqual(managed.count('InvalidatingView Create('), 10)
        self.assertIn('handle.Free()', managed)
        self.assertIn('call.Failure?.Throw()', managed)
        for bad in [rows[:-1], rows + rows[:1], [dict(rows[0], status='introduced-later'), *rows[1:]],
                    [dict(rows[9], declaration=rows[9]['declaration'].replace('Type10', 'Type9')), *rows[:9], *rows[10:]]]:
            with self.assertRaisesRegex(ValueError, 'property wrapper'):
                vw.append(Emitter('Bridge', set()), bad)


class TraitChangeTests(unittest.TestCase):
    def test_handler_specializations_validate_each_owner_and_overload(self):
        import trait_changes as tc
        rows = [item([owner, name], 'method', signature.format(owner=owner))
                for owner in tc.OWNERS for name, (_, signature) in tc.METHODS.items()]
        emitter = Emitter('Bridge', set())
        tc.append(emitter, rows)
        self.assertEqual(len(set(r['managed'] for r in emitter.report)), 12)
        self.assertEqual({r['name'] for r in emitter.report}, tc.NAMES)
        self.assertTrue(all(r['status'] == 'adapter' for r in emitter.report))
        code = '\n'.join(emitter.managed)
        self.assertEqual(code.count('observer.UnregisterForTraitChanges(token)'), 3)
        self.assertIn('Action<global::UIKit.UIWindowScene, global::UIKit.UITraitCollection>', code)
        for bad in [rows[:-1], rows + rows[:1], [dict(rows[0], status='introduced-later'), *rows[1:]],
                    [dict(rows[0], declaration='unknown signature'), *rows[1:]]]:
            with self.assertRaisesRegex(ValueError, 'trait overload'):
                tc.append(Emitter('Bridge', set()), bad)


class WebReplyTests(unittest.TestCase):
    def test_completion_inputs_are_borrowed_before_starting_the_task(self):
        import web_calls
        emitter = Emitter('Bridge', set())
        types = ['WKWebView', 'WKFrameInfo', 'WKContentWorld', 'WKFindResult', 'WKFindConfiguration', 'WKPDFConfiguration']
        rows = [item([t], 'class', '@MainActor class ' + t) for t in types]
        for name, (_, args, result, _) in web_calls.CALLS.items():
            effects = ' async throws' if result == 'Any?' else ''
            row = item(['WKWebView', name], 'method', '@MainActor func ' + name + effects, result, args)
            self.assertNotIn('web_call', web_calls.lower(dict(row, result='Int')))
            self.assertNotIn('web_call', web_calls.lower(dict(row, parameters=[*args, 'Int'])))
            rows.append(row)
        emitter.module('WebKit', rows, types)
        cs = '\n'.join(emitter.managed)
        self.assertEqual(sum(r['status'] == 'swift-async' for r in emitter.report), 8)
        self.assertEqual(cs.count(' FromNative('), 3)
        self.assertIn('Task<global::Foundation.NSObject?> CallJavaScriptWithCompletionAsync', cs)
        self.assertIn('Task<global::Foundation.NSData> CreatePdfWithCompletionAsync', cs)
        self.assertIn('Task<WKFindResult> FindWithCompletionAsync', cs)
        self.assertEqual(emitter.swift.count(web_calls.SUPPORT), 1)
        calls = [s for s in emitter.swift if 'await receiver.' in s]
        self.assertEqual(len(calls), 8)
        for call in calls:
            before, task = call.split('Task {')
            self.assertIn('let receiver = vsbBorrow', before)
            self.assertNotIn('vsbBorrow', task)
            self.assertNotIn('fromOpaque', task)


class SDKScalarTests(unittest.TestCase):
    def test_sdk_aliases_check_argument_and_return_identity(self):
        from emit import sdk_scalars, check_sdk_scalars
        rows = [
            item(['Meter', 'measure(_:)'], 'method', 'func measure(_ t: AVAudioNodeBus) -> Float32',
                 'Float32', ['AVAudioNodeBus']),
            item(['Meter', 'token'], 'property', 'var token: CFTypeID? { get }', 'CFTypeID?'),
            item(['Meter', 'sample'], 'property', 'var sample: AudioUnitSampleType', 'AudioUnitSampleType'),
        ]
        aliases = sdk_scalars(rows, set())
        self.assertEqual(aliases['AudioUnitSampleType'], 'Int32')
        self.assertEqual(aliases['AVAudioNodeBus'], 'Int')
        self.assertEqual(aliases['CFTypeID?'], 'UInt?')
        self.assertNotIn('Float32', sdk_scalars(rows, {'Float32'}))
        checks = check_sdk_scalars(aliases)
        self.assertEqual(len(checks), 4)
        self.assertTrue(all(' { (x, y) }' in line for line in checks))
        self.assertIn('private func _checkSDKAVAudioNodeBus(_ x: AVAudioNodeBus, _ y: Int) -> (Int, AVAudioNodeBus) { (x, y) }', checks)
        emitter = Emitter('Bridge', set())
        emitter.module('Audio', [item(['Meter'], 'struct', 'struct Meter'), *rows], ['Meter'])
        self.assertIn('float Measure(nint ', '\n'.join(emitter.managed))

    def test_sdk_scalar_names_are_not_inferred_from_app_types(self):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Float32'], 'struct', 'struct Float32'),
            item(['Float32', 'copy()'], 'method', 'func copy() -> Float32', 'Float32'),
        ])
        self.assertEqual(emitter.verified_scalars, {})
        self.assertIn('Float32 Copy(', '\n'.join(emitter.managed))


class ConstantTests(unittest.TestCase):
    def test_scalar_aliases_use_direct_returns(self):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['kStatus'], 'var', 'var kStatus: OSStatus { get }', 'OSStatus'),
            item(['kFormat'], 'var', 'let kFormat: CMVideoCodecType', 'CMVideoCodecType'),
            item(['kDevice'], 'var', 'let kDevice: MIDICIDeviceID', 'MIDICIDeviceID'),
            item(['kOther'], 'var', 'let kOther: SomeOtherID', 'SomeOtherID'),
        ], [])
        cs = '\n'.join(emitter.managed)
        self.assertIn('static int KStatus', cs)
        self.assertIn('static uint KFormat', cs)
        self.assertIn('static byte KDevice', cs)
        self.assertNotIn('KOther', cs)
        self.assertIn('-> UInt8 { Example.`kDevice` }', '\n'.join(emitter.swift))

    def test_get_only_platform_globals_use_the_native_reference(self):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['kTitle'], 'var', 'let kTitle: CFString', 'CFString'),
            item(['capacity'], 'var', 'var capacity: UInt32 { get }', 'UInt32', minimum='2.0'),
            item(['mutable'], 'var', 'var mutable: Int { get set }', 'Int'),
            item(['stored'], 'var', 'var stored: String', 'String'),
            item(['buffer'], 'var', 'let buffer: UnsafeRawPointer', 'UnsafeRawPointer'),
        ], [])
        swift = '\n'.join(emitter.swift)
        cs = '\n'.join(emitter.managed)
        self.assertIn('Example.`kTitle` as String', swift)
        self.assertIn('static string KTitle', cs)
        self.assertIn('static uint Capacity', cs)
        self.assertEqual({r['name'] for r in emitter.report if 'managed' in r}, {'kTitle', 'capacity'})

    def test_dispatch_time_now_is_the_native_sentinel(self):
        from paired_swift import bridge_target
        key = 'DISPATCH_TIME_NOW'
        row = item([key], 'var', 'var DISPATCH_TIME_NOW: UInt64 { get }', 'UInt64')
        emitter = Emitter('Bridge', set())
        emitter.module('Dispatch', [dict(row, id='c:@macro@' + key)], [])
        self.assertIn('VSBSDKConstants.vsb_DISPATCH_TIME_NOW()', '\n'.join(emitter.swift))
        with tempfile.TemporaryDirectory() as folder:
            target = SimpleNamespace(flags=[])
            result = bridge_target(target, Path(folder), emitter.report)
            self.assertEqual(target.flags, [])
            header = (result.flags[-1] / 'Macros.h').read_text()
            self.assertIn('return (uint64_t)(DISPATCH_TIME_NOW);', header)
            self.assertIn('_Static_assert', header)
            with self.assertRaisesRegex(ValueError, 'Unexpected Dispatch macro'):
                bridge_target(target, Path(folder), [dict(emitter.report[0], name='DISPATCH_X();')])

    def test_same_named_foundation_sentinels_have_distinct_getters(self):
        from paired_swift import bridge_target
        key = 'NSNotFound'
        native = item([key], 'var', 'var NSNotFound: Int { get }', 'Int')
        overlay = item([key], 'var', 'let NSNotFound: Int', 'Int')
        emitter = Emitter('Bridge', set())
        emitter.module('Foundation', [dict(native, id='c:@NSNotFound'), overlay], [])
        swift = '\n'.join(emitter.swift)
        self.assertIn('VSBSDKConstants.vsb_NSNotFound()', swift)
        self.assertIn('Foundation.`NSNotFound`', swift)
        self.assertEqual([r['managed'].split('.')[-1] for r in emitter.report],
                         ['NSNotFoundNative', 'NSNotFound'])
        with tempfile.TemporaryDirectory() as folder:
            result = bridge_target(SimpleNamespace(flags=[]), Path(folder), emitter.report)
            self.assertIn('return NSNotFound;', (result.flags[-1] / 'Macros.h').read_text())

    def test_metal_sentinel_keeps_the_header_unsigned_width(self):
        from paired_swift import bridge_target
        key = 'MTLAttributeStrideStatic'
        row = item([key], 'var', 'var MTLAttributeStrideStatic: Int { get }', 'Int')
        emitter = Emitter('Bridge', set())
        emitter.module('Metal', [dict(row, id='c:@' + key)], [])
        self.assertIn('static nuint MTLAttributeStrideStatic', '\n'.join(emitter.managed))
        with tempfile.TemporaryDirectory() as folder:
            result = bridge_target(SimpleNamespace(flags=[]), Path(folder), emitter.report)
            header = (result.flags[-1] / 'Macros.h').read_text()
            self.assertIn('MTLAttributeStrideStatic == UINTPTR_MAX', header)

    def test_print_error_uses_the_swift_replacement(self):
        emitter = Emitter('Bridge', set())
        emitter.module('UIKit', [item(['UIPrintJobFailedError'], 'var',
                                     'var UIPrintJobFailedError: Int { get }', 'Int')], [])
        self.assertIn('UIKit.UIPrintError.Code.jobFailed.rawValue', '\n'.join(emitter.swift))


class SetTests(unittest.TestCase):
    def test_optional_sets_keep_nil_separate_from_empty(self):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Account'], 'class', 'class Account'),
            item(['Key'], 'struct', 'struct Key'),
            item(['Account', 'peers'], 'property', 'var peers: Set<Key>? { get set }', 'Set<Key>?'),
            item(['Account', 'words'], 'property', 'var words: Set<String>? { get set }', 'Set<String>?'),
        ], ['Account', 'Key'])
        swift, cs = '\n'.join(emitter.swift), '\n'.join(emitter.managed)
        self.assertEqual(swift.count('map { Swift.Array($0) }'), 2)
        self.assertEqual(swift.count('map { Swift.Set($0) }'), 2)
        self.assertIn('vsbUnpackArray($0, Example.Key.self)', swift)
        self.assertIn('string[]? Words', cs)
        self.assertIn('Key[]? Peers', cs)
        self.assertIn('data == 0 ? null :', cs)
        self.assertIn('list0 ?? SwiftHandle.Nil', cs)

    def test_async_uses_owned_values_and_awaits_before_converting(self):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Book'], 'struct', 'struct Book'),
            item(['Book', 'select(_:)'], 'method',
                 'func select(_ names: Set<String>) async throws -> Set<String>',
                 'Set<String>', ['Set<String>']),
        ], ['Book'])
        swift = '\n'.join(emitter.swift)
        self.assertIn('let input0 = vsbBorrow(a0, [String].self).value', swift)
        self.assertIn('Swift.Array(try await receiver.'+chr(96)+'select'+chr(96)+'(Swift.Set(input0)))', swift)
        self.assertIn('Task<string[]> SelectAsync(string[] arg0)', '\n'.join(emitter.managed))

    def test_unknown_and_generic_sets_remain_pending(self):
        from emit import lower_sets
        row = item(['Book', 'keys'], 'property', 'var keys: Set<Value>', 'Set<Value>')
        self.assertEqual(lower_sets(row, set()), row)
        self.assertEqual(lower_sets(dict(row, generic=True), {'Value'})['result'], 'Set<Value>')


class UIKitOperatorTests(unittest.TestCase):
    def test_concrete_raw_value_is_local_to_each_owner(self):
        from emit import raw_operands, concrete_operands
        level = item(['Level', 'init(rawValue:)'], 'init', 'init(rawValue: CGFloat)', args=['CGFloat'])
        priority = item(['Priority', 'init(rawValue:)'], 'init', 'init(rawValue: Float)', args=['Float'])
        raw = raw_operands([level, priority], {'Level', 'Priority'})
        self.assertEqual(raw, {'Level': 'CGFloat', 'Priority': 'Float'})
        conflict = dict(priority, path=level['path'])
        self.assertNotIn('Level', raw_operands([conflict, level], {'Level'}))
        add = item(['Level', '+(_:_:)'], 'func.op', 'static func + (lhs: Self, rhs: Self.RawValue) -> Self',
                   'Self', ['Self', 'Self.RawValue'])
        self.assertEqual(concrete_operands(add, 'Level', raw)['parameters'], ['Level', 'CGFloat'])
        self.assertEqual(concrete_operands(add, 'Level', raw)['result'], 'Level')
        self.assertEqual(concrete_operands(add, 'Missing', raw), add)
        self.assertEqual(concrete_operands(dict(add, generic=True), 'Level', raw)['result'], 'Self')

    def test_imported_unspecified_strings_and_vectors_keep_their_shape(self):
        from emit import qualify_platform_types
        row = item(['Field', 'set'], 'method', 'func set()', 'String!',
                   args=['[String]!', 'String', 'CGVector', 'CGVector?', '(String!) -> Void'])
        projected = qualify_platform_types(row, 'UIKit')
        self.assertEqual(projected['result'], 'String?')
        self.assertEqual(projected['parameters'], ['[String]?', 'String', 'CoreGraphics.CGVector',
                                                   'CoreGraphics.CGVector?', '(String!) -> Void'])


class FoundationObjectTests(unittest.TestCase):
    def test_platform_parameters_use_macios_types_and_convert_optional_values(self):
        from emit import qualify_platform_types, cs_type
        row = item(['Task', 'write()'], 'method', 'func write()', 'NSUserActivity?',
                   args=['NSCoder', 'URLRequest', 'IndexPath', 'NSPredicate?', 'DateComponents?'])
        projected = qualify_platform_types(row, 'UIKit')
        self.assertEqual([cs_type(t) for t in projected['parameters']],
                         ['global::Foundation.' + t for t in
                          ['NSCoder', 'NSUrlRequest', 'NSIndexPath', 'NSPredicate?', 'NSDateComponents?']])
        self.assertEqual(cs_type(projected['result']), 'global::Foundation.NSUserActivity?')
        local = qualify_platform_types(row, 'Foundation')
        self.assertEqual(row['parameters'], local['parameters'])
        self.assertEqual('NSUserActivity?', local['result'])

    def test_retained_number_is_optional_and_coder_is_borrowed(self):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Record'], 'class', 'class Record'),
            item(['Record', 'init(coder:)'], 'init', 'init?(coder: NSCoder)', args=['NSCoder']),
            item(['Record', 'count'], 'property', 'var count: NSNumber? { get set }', 'NSNumber?'),
        ], ['Record'])
        swift = '\n'.join(emitter.swift)
        managed = '\n'.join(emitter.managed)
        self.assertIn('Unmanaged<Foundation.NSCoder>.fromOpaque(a0).takeUnretainedValue()', swift)
        self.assertIn('Unmanaged.passRetained($0 as Foundation.NSNumber)', swift)
        self.assertIn('data == 0 ? null : global::Foundation.SwiftFoundation.AdoptNumber(data)', managed)
        self.assertIn('global::Foundation.SwiftFoundation.Borrow(value)', managed)


class ActorTests(unittest.TestCase):
    def test_only_isolated_actor_instances_cross_a_task_boundary(self):
        from emit import actor_calls
        rows = actor_calls([
            item(['Model'], 'class', 'final actor Model'),
            item(['Model', 'title'], 'property', 'final var title: String? { get }', 'String?'),
            item(['Model', 'reset()'], 'method', 'final func reset() throws'),
            item(['Model', 'label'], 'property', 'nonisolated final var label: String { get }', 'String'),
            item(['Model', 'count'], 'type.property', 'static var count: Int { get }', 'Int'),
            item(['Model', 'level'], 'property', 'final var level: Int { get set }', 'Int'),
        ])
        self.assertEqual([r['name'] for r in rows if r.get('actor_call')], ['Model.title', 'Model.reset()'])
        emitter = Emitter('Bridge', set())
        emitter.module('Example', rows, ['Model'])
        swift = '\n'.join(emitter.swift)
        managed = '\n'.join(emitter.managed)
        self.assertIn('Task<string?> GetTitleAsync()', managed)
        self.assertIn('Task ResetAsync()', managed)
        self.assertIn('data == 0 ? null : SwiftHandle.Read(data)', managed)
        self.assertIn('result.map { vsbCopy($0) }', swift)
        self.assertIn('try await ', swift)
        self.assertNotIn(' Level', managed)
        self.assertEqual(next(r['status'] for r in emitter.report if r['name'] == 'Model.level'),
                         'actor-isolated-setter')

    @patch('availability.subprocess.run')
    def test_literal_only_initializer_stays_pending(self, run):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Size'], 'struct', 'struct Size'),
            item(['Size', 'init(min:)'], 'init', 'init(min: Int)', args=['Int']),
            item(['Size', 'init()'], 'init', 'init()'),
        ], ['Size'])
        at = next(i for i, (_, entry, _) in emitter.wrappers.items() if entry['name'].endswith('init(min:)'))
        line = 1 + sum(chunk.count('\n') + 1 for chunk in emitter.swift[:at])
        run.return_value = SimpleNamespace(stderr=f'Bindings.swift:{line}:1: error: expect a compile-time constant literal')
        with tempfile.TemporaryDirectory() as folder:
            guard_platform(SimpleNamespace(flags=[]), 'Bridge', Path(folder) / 'Bindings.swift', emitter)
        first, = [r for r in emitter.report if r['name'] == 'Size.init(min:)']
        self.assertEqual(first['status'], 'compile-time-literal-required')
        self.assertNotIn('managed', first)
        self.assertNotIn('imports', first)
        self.assertEqual(len(emitter.wrappers), 1)


class StringListTests(unittest.TestCase):
    def test_realitykit_string_lists_use_retained_swift_arrays_only_in_the_sdk(self):
        owner = item(['SkeletalPose'], 'struct', 'struct SkeletalPose')
        names = item(['SkeletalPose', 'jointNames'], 'property', 'var jointNames: [String]', '[String]')
        emitter = Emitter('Bridge', set())
        emitter.module('RealityKit', [owner, names], ['SkeletalPose'])
        managed = '\n'.join(emitter.managed)
        self.assertIn('StringLabels.Pack(value)', managed)
        self.assertIn('StringLabels.Read(data)', managed)
        self.assertIn('vsbRetain(', '\n'.join(emitter.swift))
        app = Emitter('Bridge', set())
        app.module('AppSwift', [owner, names])
        self.assertNotIn('StringLabels', '\n'.join(app.managed))


    def test_nullable_string_list_preserves_empty_and_absent_values(self):
        rows = [item(['Tags'], 'struct', 'struct Tags'),
                item(['Tags', 'names'], 'property', 'var names: [String]? { get set }', '[String]?')]
        e = Emitter('Bridge', set())
        e.module('Foundation', rows, ['Tags'])
        swift, cs = '\n'.join(e.swift), '\n'.join(e.managed)
        self.assertIn('string[]? Names', cs)
        self.assertIn('value is null ? null : global::SwiftBindings.SwiftUI.StringLabels.Pack(value)', cs)
        self.assertIn('list0 ?? SwiftHandle.Nil', cs)
        self.assertIn('data == 0 ? null : global::SwiftBindings.SwiftUI.StringLabels.Read(data)', cs)
        self.assertIn('a0.map { vsbBorrow($0, [String].self).value }', swift)
        self.assertIn('.map { vsbRetain($0) }', swift)
        self.assertNotIn('vsbPackArray', swift.rsplit('import Foundation', 1)[1])

    def test_async_string_arrays_leave_no_borrow_in_the_task(self):
        for typ in ('[String]', '[String]?'):
            with self.subTest(typ=typ):
                rows = [item(['Tags'], 'class', 'class Tags'),
                        item(['Tags', 'load(_:)'], 'method',
                             f'func load(_ keys: {typ}) async throws -> {typ}', typ, [typ])]
                e = Emitter('Bridge', set())
                e.module('CloudKit', rows, ['Tags'])
                swift, cs = '\n'.join(e.swift), '\n'.join(e.managed)
                before, task = swift.split('Task {')
                self.assertIn('let input0 = ', before)
                self.assertIn('[String].self', before)
                self.assertNotIn('vsbBorrow', task)
                self.assertIn('vsbRetain(', task)
                self.assertIn('StringLabels.Read(data)', cs)
                self.assertNotIn('vsbPackArray', task)
                self.assertIn('LoadAsync', cs)


class FocusTests(unittest.TestCase):
    def test_focus_state_and_accessibility_state_do_not_mix(self):
        import focus
        for prefix, method in [('', 'focused'), ('Accessibility', 'accessibilityFocused')]:
            native = prefix + 'FocusState'
            flag = native + '<Bool>.Binding'
            boolean = item(['View', method + '(_:)'], 'method',
                           f'nonisolated func {method}(_ condition: {flag}) -> some View', 'some View', [flag])
            lowered = focus.lower(boolean)
            self.assertEqual(prefix + 'BoolFocusBinding', focus.BINDINGS[lowered['focus_binding']])
            selection = native + '<Value>.Binding'
            decl = (f'nonisolated func {method}<Value>(_ binding: {selection}, equals value: Value) '
                    '-> some View where Value : Hashable')
            row = dict(item(['View', method + '(_:equals:)'], 'method', decl, 'some View',
                            [selection, 'Value']), generic=True)
            lowered = focus.lower(row)
            self.assertEqual([native + '<String?>.Binding', 'String?'], lowered['parameters'])
            self.assertEqual(prefix + 'StringFocusBinding', focus.BINDINGS[lowered['focus_binding']])
            self.assertFalse(lowered['generic'])
            for bad in (dict(row, declaration=decl + ', Value : Codable'),
                        dict(row, parameters=['Binding<Value>', 'Value']), dict(row, result='some Scene')):
                self.assertIs(focus.lower(bad), bad)

    def test_focus_values_are_limited_to_supported_modifiers(self):
        import focus
        native = 'FocusState<Bool>.Binding'
        wrong = item(['AnyView', 'accept(_:)'], 'method', f'func accept(_ arg: {native}) -> some View',
                     'some View', [native])
        self.assertIs(focus.lower(wrong), wrong)
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [item(['AnyView'], 'struct', 'struct AnyView'), wrong])
        self.assertEqual('unsupported-parameter', emitter.report[-1]['status'])

    def test_focus_value_projection_preserves_distinct_keyed_overloads(self):
        import focus
        for scope, t in [('focusedValue', 'Value'), ('focusedSceneValue', 'T')]:
            key = f'WritableKeyPath<FocusedValues, {t}?>'
            owner = item(['AnyView'], 'struct', 'struct AnyView')
            rows = []
            for value in (t, t + '?'):
                decl = f'nonisolated func {scope}<{t}>(_ keyPath: {key}, _ value: {value}) -> some View'
                row = dict(item(['View', scope + '(_:_:)'], 'method', decl, 'some View', [key, value]),
                           generic=True, id='test:' + value)
                rows.append(row)
                self.assertTrue(focus.lower_value(row)['focus_key'])
                for bad in [dict(row, parameters=['KeyPath', value]),
                            dict(row, declaration=decl + ' where T : Hashable'), dict(row, result='some Scene')]:
                    self.assertIs(focus.lower_value(bad), bad)
            emitter = Emitter('Bridge', set())
            emitter.module('SwiftUI', [owner, *rows], ['AnyView'], modifiers={'View': 'AnyView'})
            self.assertEqual(2, '\n'.join(emitter.swift).count(r'(\.vsbText, '))
            prefix = 'FocusedScene' if 'Scene' in scope else 'Focused'
            methods = {r['managed'].split('.')[-1] for r in emitter.report if r['status'] == 'swift-wrapper'}
            self.assertEqual({prefix + 'Text', prefix + 'OptionalText'}, methods)

    def test_app_defined_focus_types_are_not_projected_as_platform_objects(self):
        from emit import cs_type
        for name in ('FocusObject', 'FocusObject?', 'FocusModel', 'FocusModel?'):
            self.assertEqual(name, cs_type(name))

    def test_focus_value_projection_does_not_confuse_observation_and_observable_object(self):
        import focus
        for scope, param, constraint, projected in [
            ('focusedObject', 'T', 'ObservableObject', '@FocusObject'),
            ('focusedSceneObject', 'T?', 'ObservableObject', '@FocusObject?'),
            ('focusedSceneValue', 'T?', 'AnyObject, T : Observable', '@FocusModel?'),
            ('focusedValue', 'T?', 'AnyObject, T : Observable', '@FocusModel?')]:
            decl = f'nonisolated func {scope}<T>(_ object: {param}) -> some View where T : {constraint}'
            row = dict(item(['View', scope + '(_:)'], 'method', decl, 'some View', [param]), generic=True)
            lowered = focus.lower_value(row)
            self.assertEqual(lowered['parameters'], [projected])
            self.assertFalse(lowered['focus_key'])
            wrong = dict(row, declaration=decl.replace(constraint, 'AnyObject'))
            self.assertIs(focus.lower_value(wrong), wrong)

    def test_focus_readers_project_the_mounted_dynamic_property(self):
        import focus
        emitter = Emitter('Bridge', set())
        focus.append(emitter)
        swift, managed = '\n'.join(emitter.swift), '\n'.join(emitter.managed)
        for native, name in focus.BINDINGS.items():
            self.assertIn('SwiftUI.' + native + '.self', swift)
            self.assertIn('Func<' + name + ', View> content', managed)
            self.assertIn('using var binding = new ' + name + '(data);', managed)
        self.assertEqual(4, swift.count('factory.buildDynamicValue($focus)'))
        self.assertEqual(4, managed.count('Duplicate(Handle)'))
        self.assertIn('count < 0 ? nil : vsbString(data, count)', swift)
        self.assertEqual(4, managed.count('Write(Handle, '))


class EntityInputTests(unittest.TestCase):
    def test_isolated_case_and_default_do_not_hide_isolation_effects(self):
        from emit import lower_case, reason
        owner = item(['Space'], 'enum', 'enum Space')
        case = item(['Space', 'isolated'], 'enum.case', 'case isolated', 'Space')
        method = item(['Space', 'choose(_:)'], 'method', 'func choose(_ mode: Space = .isolated)', args=['Space'])
        for row in [lower_case(case, 'Space'), method]:
            self.assertIsNone(reason(row, owner, {'Space'}))
        for arg in ['isolated any Actor', '@isolated(any) () -> Void', 'inout Space']:
            bad = dict(method, declaration=f'func choose(_ mode: {arg} = .isolated)')
            self.assertEqual('unsupported-effects', reason(bad, owner, {'Space'}))

    def test_entity_initializers_respect_parameter_pack_and_array_signatures(self):
        from emit import lower_entity
        actor = '@MainActor @preconcurrency convenience init'
        for param, declaration, flag in [
                ('[any Component]', '(components: [any Component])', 'component_list'),
                ('repeat each T', '<each T>(components: repeat each T) where repeat each T : Component', 'component_pair')]:
            row = dict(item(['Entity', 'init(components:)'], 'init', actor + declaration, args=[param]),
                       generic=flag == 'component_pair')
            self.assertTrue(lower_entity(row)[flag])
            for bad in (dict(row, parameters=['[Component]']), dict(row, declaration=actor + declaration + ' throws')):
                self.assertIs(lower_entity(bad), bad)

    def test_accessibility_only_binds_writable_single_resource_fields_and_traits(self):
        from emit import lower_entity
        for name in ('accessibilityLabelKey', 'accessibilityValue', 'accessibilityTraits', 'accessibilityCustomActions'):
            result = ('UIAccessibilityTraits' if name == 'accessibilityTraits' else
                      '[LocalizedStringResource]' if name == 'accessibilityCustomActions' else 'LocalizedStringResource?')
            decl = f'@MainActor @preconcurrency var {name}: {result} {{ get set }}'
            row = item(['Entity', name], 'property', decl, result)
            if name == 'accessibilityCustomActions':
                self.assertIs(lower_entity(row), row)
            else:
                mapped = lower_entity(row)
                self.assertTrue(mapped['accessibility_traits' if name == 'accessibilityTraits' else 'entity_resource'])
            readonly = dict(row, declaration=decl.replace('get set', 'get'))
            self.assertIs(lower_entity(readonly), readonly)


class DocumentTests(unittest.TestCase):
    def test_navigation_preview_shapes_never_swap_icon_and_image(self):
        from emit import lower_text_document
        for key, generic, labels, member in [
                ('', 'D', [], ''),
                ('Never, Never', 'D', ['title'], ''),
                ('I, Never', 'D, I', ['title', 'image'], 'WithImage'),
                ('Never, I', 'D, I', ['title', 'icon'], 'WithIcon'),
                ('I1, I2', 'D, I1, I2', ['title', 'image', 'icon'], 'WithImageAndIcon')]:
            name = 'navigationDocument(_:preview:)' if key else 'navigationDocument(_:)'
            args = ['D'] + ([f'SharePreview<{key}>'] if key else [])
            preview = ', preview: ' + args[1] if key else ''
            bound = ', '.join(t + ' : Transferable' for t in generic.split(', '))
            decl = f'nonisolated func navigationDocument<{generic}>(_ document: D{preview}) -> some View where {bound}'
            row = dict(item(['View', name], 'method', decl, 'some View', args), generic=True)
            for bad in (dict(row, parameters=['URL']), dict(row, declaration=decl.replace('Transferable', 'Sendable')),
                        dict(row, parameters=['D', 'SharePreview<I, I>'])):
                self.assertIs(lower_text_document(bad), bad)
            owner = item(['AnyView'], 'struct', 'struct AnyView')
            image = item(['Image'], 'struct', 'struct Image')
            emitter = Emitter('Bridge', set())
            emitter.module('SwiftUI', [owner, image, row], ['AnyView', 'Image'], modifiers={'View': 'AnyView'})
            self.assertIn('NavigationTextDocument' + member + '(string arg0', '\n'.join(emitter.managed))
            body, = [s for s in emitter.swift if 'navigationDocument' in s]
            self.assertEqual('SwiftUI.SharePreview(' in body, bool(key))
            for label in ('icon', 'image'):
                self.assertEqual(label + ': ' in body, label in labels)

    def test_export_capture_happens_before_binding_escapes(self):
        from emit import lower_text_document
        for label, generic, payload, type_field, bound in [
                ('item', 'T', 'T?', 'contentTypes', 'T : Transferable'),
                ('items', 'C, T', 'C', 'contentTypes', 'C : Collection, T : Transferable, T == C.Element'),
                ('document', 'D', 'D?', 'contentType', 'D : WritableDocument, D.Writer.Destination == URL'),
                ('documents', 'C', 'C', 'contentTypes', 'C : Collection, C.Element : WritableDocument, C.Element.Writer.Destination == URL')]:
            single = payload.endswith('?')
            document = label.startswith('document')
            result = '(Result<URL, any Error>) -> Void' if single else '(Result<[URL], any Error>) -> Void'
            types = 'UTType?' if type_field == 'contentType' else '[UTType]'
            cancel = '(() -> Void)?' if document else '() -> Void'
            parameters = ['Binding<Bool>', payload, types] + (['String?'] if single else []) + [result, cancel]
            fields = ['isPresented: Binding<Bool>', f'{label}: {payload}',
                      f'{type_field}: {types} = ' + ('nil' if single and document else '[]')]
            if single:
                fields.append('defaultFilename: String? = nil')
            fields += ['onCompletion: @escaping ' + result,
                       'onCancellation: ' + ('(() -> Void)? = nil' if document else '@escaping () -> Void = { }')]
            name = 'fileExporter(' + ''.join(s.split(':')[0] + ':' for s in fields) + ')'
            decl = f'nonisolated func fileExporter<{generic}>({", ".join(fields)}) -> some View where {bound}'
            row = dict(item(['View', name], 'method', decl, 'some View', parameters,
                            minimum='27.0.0' if document else None), generic=True)
            for bad in (dict(row, parameters=parameters[:-1]), dict(row, declaration=decl.replace('URL', 'Data')),
                        dict(row, declaration=decl.replace(bound, 'T : Hashable'))):
                self.assertIs(lower_text_document(bad), bad)
            emitter = Emitter('Bridge', set())
            owner = item(['AnyView'], 'struct', 'struct AnyView')
            emitter.module('SwiftUI', [owner, row], ['AnyView'], modifiers={'View': 'AnyView'})
            body, = [s for s in emitter.swift if 'fileExporter' in s]
            capture, call = body.split('return vsbRetain(')
            self.assertIn('VSBBoundContent', call)
            self.assertNotIn('vsbBorrow(', call)
            self.assertNotIn('vsbString(', call)
            self.assertIn(label + ': input1', call)
            self.assertEqual('VSBTextDocument.init' in capture, document)
            self.assertIn('value.fileResult;' if single else 'value.fileResults;', capture)
            self.assertIn('Action? arg' if document else 'Action arg', '\n'.join(emitter.managed))


class TextDragTests(unittest.TestCase):
    def test_escaping_string_and_preview_are_copied_while_pinned(self):
        from emit import lower_drag_text
        for selector, sig, args, prefix in (
                ('draggable(_:)', '<T>(_ payload: @autoclosure @escaping () -> T)', ['() -> T'], ''),
                ('draggable(_:preview:)', '<V, T>(_ payload: @autoclosure @escaping () -> T, @ContentBuilder preview: () -> V)',
                 ['() -> T', '() -> V'], 'V : View, ')):
            view = item(['AnyView'], 'struct', 'struct AnyView')
            decl = 'nonisolated func draggable' + sig + ' -> some View where ' + prefix + 'T : Transferable'
            row = dict(item(['View', selector], 'method', decl, 'some View', args), generic=True)
            for invalid in (dict(row, parameters=['T']), dict(row, declaration=decl + ', T : Codable'),
                            dict(row, declaration=decl.replace('@escaping ', ''))):
                self.assertIs(lower_drag_text(invalid), invalid)
            emitter = Emitter('Bridge', set())
            emitter.module('SwiftUI', [view, row], ['AnyView'], modifiers={'View': 'AnyView'})
            wrapper, = [s for s in emitter.swift if '`draggable`(' in s]
            copies, call = wrapper.split('return vsbRetain(')
            self.assertIn('let drag0 = vsbString(a0, n0)', copies)
            self.assertNotIn('a0', call)
            self.assertIn('`draggable`(drag0', call)
            if len(args) == 2:
                self.assertIn('let drag1 = vsbBorrow(a1, SwiftUI.AnyView.self).value', copies)
                self.assertIn('preview: { drag1 }', call)
                self.assertNotIn('a1', call)
            self.assertIn('DraggableText(string arg0', chr(10).join(emitter.managed))

    def test_text_drag_item_exact_constraints_and_escaping_factory(self):
        from emit import lower_drag_item
        for keyed in (True, False):
            for auto in (True, False):
                signature = 'draggable(_:' + ('id:' if keyed else '') + (
                    'item:containerNamespace:)' if auto else 'containerNamespace:_:)')
                params = ['Item.Type'] + (['KeyPath<Item, ItemID>'] if keyed else [])
                params += ['() -> Item?', 'Namespace.ID?'] if auto else ['Namespace.ID?', '() -> Item?']
                key = 'id: KeyPath<Item, ItemID>, ' if keyed else ''
                start = 'Item, ItemID' if keyed else 'Item'
                namespace = 'containerNamespace: Namespace.ID? = nil'
                source = ('item: @autoclosure @escaping () -> Item?, ' + namespace if auto else
                          namespace + ', _ ' + ('payload' if keyed else 'item') + ': @escaping () -> Item?')
                decl = (f'nonisolated func draggable<{start}>(_ itemType: Item.Type = Item.self, {key}{source})'
                        ' -> some View where Item : Transferable, ' +
                        ('ItemID : Hashable, ItemID : Sendable' if keyed else 'Item : Identifiable, Item.ID : Sendable'))
                row = dict(item(['View', signature], 'method', decl, 'some View', params, minimum='27.0.0'),
                           generic=True)
                for invalid in (dict(row, parameters=params[:-1]), dict(row, declaration=decl.replace('Item?', 'Item')),
                                dict(row, declaration=decl.replace('Sendable', 'Codable'))):
                    self.assertIs(lower_drag_item(invalid), invalid)
                view = item(['AnyView'], 'struct', 'struct AnyView')
                owner = item(['Namespace'], 'struct', 'struct Namespace')
                scope = item(['Namespace', 'ID'], 'struct', 'struct ID')
                emitter = Emitter('Bridge', set())
                emitter.module('SwiftUI', [view, owner, scope, row], ['AnyView', 'Namespace', 'Namespace.ID'], modifiers={'View': 'AnyView'})
                wrapper, = [s for s in emitter.swift if 'VSBTextDragItem.self,' in s]
                capture, call = wrapper.split('return vsbRetain(')
                self.assertNotIn('a0', call)
                self.assertIn('let value = a0.map' if auto else 'let handler = vsbBorrow(a0, VSBTrigger.self).value', capture)
                self.assertIn('item: value' if auto else '[weak handler] in handler?.dragItem()', call)
                self.assertEqual(r'id: \.text' in call, keyed)
                name = ('DraggableTextItem' if auto else 'DraggableTextSource') + ('ByText' if keyed else '')
                self.assertIn(name + '(', chr(10).join(emitter.managed))

    def test_container_uses_exact_item_key_and_callback_arity(self):
        from emit import lower_text_transfer
        for keyed in (False, True):
            for multiple in (False, True):
                name = 'dragContainer(for:itemID:in:_:)' if keyed else 'dragContainer(for:in:_:)'
                item_id = 'ItemID' if keyed else 'Item.ID'
                arg = f'Array<{item_id}>' if multiple else item_id
                closure = f'({arg}) -> Data'
                generic = '<ItemID, Item, Data>' if keyed else '<Item, Data>'
                inputs = 'for itemType: Item.Type = Item.self, '
                params = ['Item.Type']
                if keyed:
                    inputs += 'itemID: KeyPath<Item, ItemID>, '
                    params.append('KeyPath<Item, ItemID>')
                params.extend(['Namespace.ID?', closure])
                constraints = ('ItemID : Hashable, ItemID : Sendable, Item : Transferable, Item == Data.Element, Data : Collection'
                               if keyed else 'Item : Transferable, Item : Identifiable, Item == Data.Element, Data : Collection, Item.ID : Sendable')
                decl = (f'nonisolated func dragContainer{generic}({inputs}in namespace: Namespace.ID? = nil, '
                        f'_ payload: @escaping {closure}) -> some View where {constraints}')
                row = dict(item(['View', name], 'method', decl, 'some View', params, minimum='27.0.0'), generic=True)
                for bad in (dict(row, parameters=params[:-1]), dict(row, declaration=decl.replace('Sendable', 'Codable')),
                            dict(row, declaration=decl.replace('@escaping ', '')), dict(row, name='View.dragContainer(for:_:)')):
                    self.assertIs(lower_text_transfer(bad), bad)
                emitter = Emitter('Bridge', set())
                rows = [item(['AnyView'], 'struct', 'struct AnyView'), item(['Namespace'], 'struct', 'struct Namespace'),
                        item(['Namespace', 'ID'], 'struct', 'struct ID'), row]
                emitter.module('SwiftUI', rows, ['AnyView', 'Namespace', 'Namespace.ID'], modifiers={'View': 'AnyView'})
                call, = [s for s in emitter.swift if 'for: VSBTextDragItem.self' in s]
                self.assertEqual(r'itemID: \.text' in call, keyed)
                self.assertIn('.value.dragSelection' if multiple else '.value.dragSingle', call)
                self.assertIn('in: a1.map', call)
                member = ('DragTextSelection' if multiple else 'DragTextContainer') + ('ByText' if keyed else '')
                self.assertIn(member + '(TextDragContainer arg0, NamespaceID? arg1)', '\n'.join(emitter.managed))

    def test_reorder_keys_and_collection_arity(self):
        from emit import lower_text_transfer
        for keyed in (False, True):
            for grouped in (False, True):
                name = 'reorderContainer(for:' + 'itemID:' * keyed + 'in:' * grouped + 'isEnabled:move:)'
                ids = 'ItemID' if keyed else 'Item.ID'
                scope = 'CollectionID' if grouped else 'ReorderableSingleCollectionIdentifier'
                move = f'(ReorderDifference<{ids}, {scope}>) -> ()'
                params = ['Item.Type'] + ['KeyPath<Item, ItemID>'] * keyed + ['CollectionID.Type'] * grouped + ['Bool', move]
                generics = 'Item' + ', ItemID' * keyed + ', CollectionID' * grouped
                key = 'itemID: KeyPath<Item, ItemID>, ' * keyed
                collection = 'in collectionID: CollectionID.Type, ' * grouped
                rules = ('ItemID : Hashable, ItemID : Sendable' if keyed else 'Item : Identifiable')
                rules += ', CollectionID : Hashable, CollectionID : Sendable' * grouped + ', Item.ID : Sendable' * (not keyed)
                decl = (f'nonisolated func reorderContainer<{generics}>(for item: Item.Type, {key}{collection}'
                        f'isEnabled: Bool = true, move: @escaping {move}) -> some View where {rules}')
                row = dict(item(['View', name], 'method', decl, 'some View', params, minimum='27.0.0'), generic=True)
                for bad in (dict(row, declaration=decl.replace('Sendable', 'Codable')),
                            dict(row, declaration=decl.replace('-> ()', '-> Bool')),
                            dict(row, parameters=params[:-1]), dict(row, name='View.reorderContainer(for:move:)')):
                    self.assertIs(lower_text_transfer(bad), bad)
                emitter = Emitter('Bridge', set())
                emitter.module('SwiftUI', [item(['AnyView'], 'struct', 'struct AnyView'), row],
                               ['AnyView'], modifiers={'View': 'AnyView'})
                call, = [s for s in emitter.swift if 'for: VSBTextDragItem.self' in s]
                self.assertEqual(r'itemID: \.text' in call, keyed)
                self.assertEqual('in: String.self' in call, grouped)
                self.assertIn('VSBActionLifetime(handler: handler, content:', call)
                self.assertIn('move: { [weak handler] in handler?.reorder', call)
                self.assertEqual('handler?.reorderGroup' in call, grouped)
                self.assertIn('bool arg0, Action<TextReorderChange> arg1', '\n'.join(emitter.managed))

    def test_escaping_selection_and_nullable_primary_action(self):
        from emit import lower_text_transfer
        selection = item(['View', 'dragContainerSelection(_:containerNamespace:)'], 'method',
                         'nonisolated func dragContainerSelection<ItemID>(_ selection: @autoclosure @escaping () -> Array<ItemID>, '
                         'containerNamespace: Namespace.ID? = nil) -> some View where ItemID : Hashable, ItemID : Sendable',
                         'some View', ['() -> Array<ItemID>', 'Namespace.ID?'], minimum='27.0.0')
        menu = item(['View', 'contextMenu(forSelectionType:menu:primaryAction:)'], 'method',
                    'nonisolated func contextMenu<I, M>(forSelectionType itemType: I.Type = I.self, '
                    '@ContentBuilder menu: @escaping (Set<I>) -> M, primaryAction: ((Set<I>) -> Void)? = nil) '
                    '-> some View where I : Hashable, M : View', 'some View',
                    ['I.Type', '(Set<I>) -> M', '((Set<I>) -> Void)?'])
        config = item(['View', 'dropConfiguration(_:)'], 'method',
                      'nonisolated func dropConfiguration(_ configuration: @escaping (DropSession) -> DropConfiguration) -> some View',
                      'some View', ['(DropSession) -> DropConfiguration'], minimum='27.0.0')
        for row in (selection, menu, config):
            row['generic'] = row is not config
            for bad in (dict(row, declaration=row['declaration'].replace('@escaping ', '')),
                        dict(row, parameters=row['parameters'][:-1])):
                self.assertIs(lower_text_transfer(bad), bad)
        emitter = Emitter('Bridge', set())
        rows = [item(['AnyView'], 'struct', 'struct AnyView'), item(['Namespace'], 'struct', 'struct Namespace'),
                item(['Namespace', 'ID'], 'struct', 'struct ID'), selection, menu, config]
        emitter.module('SwiftUI', rows, ['AnyView', 'Namespace', 'Namespace.ID'], modifiers={'View': 'AnyView'})
        swift = '\n'.join(emitter.swift)
        self.assertIn('let selection = vsbBorrow(a0, VSBTrigger.self).value.dragIDs;', swift)
        self.assertIn('(selection(), containerNamespace:', swift)
        self.assertIn('primaryAction: a1.map { vsbBorrow($0, VSBTrigger.self).value.selectionPrimary }', swift)
        self.assertIn('Func<string[], View> arg0, Action<string[]>? arg1', '\n'.join(emitter.managed))
        self.assertIn('[weak handler] in handler?.configureDrop($0) ?? SwiftUI.DropConfiguration(operation: .cancel)', swift)
        self.assertIn('Func<DropSession, DropConfiguration> arg0', '\n'.join(emitter.managed))

    def test_drop_point_decision_and_scoped_session_stay_distinct(self):
        from emit import lower_text_transfer
        for session in (False, True):
            if session:
                name = 'dropDestination(for:isEnabled:action:)'
                params = ['T.Type', 'Bool', '([T], DropSession) -> Void']
                inputs = 'for type: T.Type = T.self, isEnabled: Bool = true, action: @escaping ([T], DropSession) -> Void'
            else:
                name = 'dropDestination(for:action:isTargeted:)'
                params = ['T.Type', '([T], CGPoint) -> Bool', '(Bool) -> Void']
                inputs = ('for payloadType: T.Type = T.self, action: @escaping ([T], CGPoint) -> Bool, '
                          'isTargeted: @escaping (Bool) -> Void = { _ in }')
            decl = f'nonisolated func dropDestination<T>({inputs}) -> some View where T : Transferable'
            row = dict(item(['View', name], 'method', decl, 'some View', params, minimum='26.0.0' if session else None),
                       generic=True)
            for bad in (dict(row, parameters=params[:-1]), dict(row, declaration=decl.replace('Transferable', 'Sendable')),
                        dict(row, declaration=decl.replace('[T]', 'T')), dict(row, name='View.dropDestination(for:_:)')):
                self.assertIs(lower_text_transfer(bad), bad)
            emitter = Emitter('Bridge', set())
            emitter.module('SwiftUI', [item(['AnyView'], 'struct', 'struct AnyView'), row],
                           ['AnyView'], modifiers={'View': 'AnyView'})
            call, = [s for s in emitter.swift if 'for: VSBTextDrop.self' in s]
            self.assertEqual('.value.dropTargeted' in call, not session)
            self.assertIn('[weak handler] in handler?.dropInSession($0, $1)' if session else '.value.dropAtPoint', call)
            self.assertIn('bool arg0, Action<string[], DropSession>' if session else
                          'Func<string[], global::CoreGraphics.CGPoint, bool> arg0, Action<bool>', '\n'.join(emitter.managed))


class TrackingTests(unittest.TestCase):
    def test_only_discovered_input_signatures_are_specialized(self):
        from emit import tracking_inputs
        for label, native in [('cgimage', 'CGImage'), ('pixelBuffer', 'CVPixelBuffer')]:
            row = item(['ReferenceImage', f'init({label}:physicalSize:orientation:)'], 'init',
                       f'init({label}: {native}, physicalSize: CGSize, orientation: CGImagePropertyOrientation = .up)',
                       args=[native, 'CGSize', 'CGImagePropertyOrientation'])
            self.assertEqual(tracking_inputs(row)['tracking'], 'image')
            changed = dict(row, declaration=row['declaration'].replace('.up', '.down'))
            self.assertIs(tracking_inputs(changed), changed)
        case = item(['Accessory', 'Source', 'device(_:)'], 'enum.case', 'case device(any GCDevice)')
        self.assertEqual(tracking_inputs(case)['tracking'], 'source')
        init = item(['Accessory', 'init(device:)'], 'init', 'init(device: any GCDevice) async throws',
                    args=['any GCDevice'])
        self.assertEqual(tracking_inputs(init)['tracking'], 'accessory')
        for row in (case, init):
            changed = dict(row, declaration=row['declaration'].replace('GCDevice', 'GCController'))
            self.assertIs(tracking_inputs(changed), changed)

    def test_tracking_calls_need_reachable_compiled_evidence(self):
        from constructor_audit import check_calls
        for kind, instruction, target in (
                ('source', 'inject_enum_addr %1, #Accessory.Source.device!enumelt // id: %2',
                 '#Accessory.Source.device!enumelt'),
                ('image', '%0 = function_ref @$sImagecfC : $@convention(method) () -> ()', '$sImagecfC')):
            row = dict(module='ARKit', id='s:Imagecfc', imports={'call': {'entryPoint': '$sWrapper'}},
                       trackingInput=kind, name='test', status='swift-wrapper')
            body = ("sil [ossa] @$sWrapper : $@convention(thin) () -> () {\n"
                    "  " + instruction + "\n} // end sil function '$sWrapper'\n")
            result = check_calls(body, {'$sWrapper'}, [row])
            self.assertEqual(result['ARKit:s:Imagecfc']['trackingTarget'], target)
            with self.assertRaisesRegex(ValueError, 'overload mismatch'):
                check_calls(body.replace(target, 'wrong'), {'$sWrapper'}, [row])
            with self.assertRaisesRegex(ValueError, 'Missing compiled'):
                check_calls(body, set(), [row])


class CameraPixelTests(unittest.TestCase):
    def test_only_sdk_getters_use_the_discovered_core_video_floor(self):
        anchor = item(['CameraRegionAnchor'], 'struct', 'struct CameraRegionAnchor')
        getter = item(['CameraRegionAnchor', 'pixelBuffer'], 'property',
                      'var pixelBuffer: CVReadOnlyPixelBuffer? { get }', 'CVReadOnlyPixelBuffer?', minimum='2.0.0')
        def emit_one(row, floor=None):
            emitter = Emitter('Bridge', set())
            emitter.pixel_minimum = floor
            emitter.module('ARKit', [anchor, row], ['CameraRegionAnchor'])
            return emitter
        for prop, minimum in ((getter, None), (dict(getter, declaration='var x: CVReadOnlyPixelBuffer?'), '3.1.2')):
            self.assertNotIn('pixelBuffer', emit_one(prop, minimum).report[-1])
        emitter = emit_one(getter, '3.1.2')
        entry, = [e for e in emitter.report if e.get('pixelBuffer')]
        declared, = [floor for _, member, floor in emitter.wrappers.values() if member is entry]
        self.assertEqual('3.1.2', declared)
        managed = chr(10).join(emitter.managed)
        self.assertIn('global::SwiftBindings.CoreVideo.CVReadOnlyPixelBuffer? PixelBuffer', managed)
        self.assertIn('data == 0 ? null : new global::SwiftBindings.CoreVideo.CVReadOnlyPixelBuffer', managed)
        self.assertIn('Platform.Require(3, 1, 2)', managed)
        self.assertIn('@available(visionOS 3.1.2, *)', chr(10).join(emitter.swift))

    def test_pixel_getter_needs_an_exact_linked_call(self):
        from constructor_audit import check_calls
        row = dict(module='ARKit', name='CameraRegionAnchor.pixelBuffer', status='swift-wrapper',
                   id='s:Pixelsvp', imports={'get': {'entryPoint': '$sWrapper'}}, pixelBuffer=True)
        body = ("sil [ossa] @$sWrapper : $@convention(thin) () -> () {\n"
                "  %0 = function_ref @$sPixelsvg : $@convention(method) () -> ()\n"
                "} // end sil function '$sWrapper'\n")
        result = check_calls(body, {'$sWrapper'}, [row])
        self.assertEqual(result['ARKit:s:Pixelsvp']['pixelGetter'], '$sPixelsvg')
        with self.assertRaisesRegex(ValueError, 'overload mismatch'):
            check_calls(body.replace('$sPixelsvg', '$sOther'), {'$sWrapper'}, [row])
        with self.assertRaisesRegex(ValueError, 'Missing compiled'):
            check_calls(body, set(), [row])


class ToolbarTests(unittest.TestCase):
    def test_variadic_calls_follow_discovered_placements(self):
        view = item(['AnyView'], 'struct', 'struct AnyView')
        visible = item(['Visibility'], 'enum', 'enum Visibility')
        placement = item(['ToolbarPlacement'], 'struct', 'struct ToolbarPlacement')
        bars = [item(['ToolbarPlacement', name], 'type.property', f'static var {name}: ToolbarPlacement {{ get }}',
                     'ToolbarPlacement') for name in ['automatic', 'bottomOrnament']]
        bars.append(dict(bars[-1], status='unavailable', name='ToolbarPlacement.removed', id='removed'))
        method = item(['View', 'toolbarVisibility(_:for:)'], 'method',
                      'nonisolated func toolbarVisibility(_ visibility: Visibility, for bars: ToolbarPlacement...) -> some View',
                      'some View', ['Visibility', 'ToolbarPlacement...'], '2.0.0')
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', [view, visible, placement, *bars, method],
                       ['AnyView', 'Visibility', 'ToolbarPlacement'], modifiers={'View': 'AnyView'})
        swift, managed = '\n'.join(emitter.swift), '\n'.join(emitter.managed)
        self.assertIn('ToolbarVisibility(Visibility arg0, params ToolbarPlacement[] arg1)', managed)
        self.assertIn('if (arg1.Length > 2)', managed)
        self.assertEqual(swift.count('.`toolbarVisibility`('), 3)
        self.assertIn('for: bars[0], bars[1]', swift)
        self.assertNotIn('bars[2]', swift)
        entry, = [e for e in emitter.report if e['id'] == method['id']]
        self.assertEqual(entry['toolbarArity'], 2)
        from emit import lower_toolbar
        for other in (dict(method, parameters=['Visibility', 'ToolbarPlacement']),
                      dict(method, name='View.title(_:for:)'), dict(method, generic=True),
                      dict(method, declaration=method['declaration'].replace('for bars:', 'in bars:'))):
            self.assertIs(lower_toolbar(other, 2), other)

    def test_every_variadic_arm_requires_the_same_compiled_overload(self):
        from constructor_audit import check_calls
        row = dict(module='SwiftUI', name='View.toolbar(_:for:)', status='swift-wrapper',
                   id='s:Toolbar', imports={'call': {'entryPoint': '$sWrapper'}}, toolbarArity=2)
        def body(*symbols):
            lines = ''.join(f'  %{i} = function_ref @{s} : $@convention(method) () -> ()\n' for i, s in enumerate(symbols))
            return ("sil [ossa] @$sWrapper : $@convention(thin) () -> () {\n" + lines +
                    "} // end sil function '$sWrapper'\n")
        target = '$sToolbar'
        result = check_calls(body(target, target, target), {'$sWrapper'}, [row])
        self.assertEqual(result['SwiftUI:s:Toolbar']['swiftModifier'], target)
        with self.assertRaisesRegex(ValueError, 'overload mismatch'):
            check_calls(body(target, '$sOtherToolbar', target), {'$sWrapper'}, [row])

    def test_range_specialization_checks_the_bound(self):
        from emit import lower_size_range
        for size in ('ControlSize', 'DynamicTypeSize'):
            method = size[0].lower() + size[1:]
            declaration = (f'nonisolated func {method}<T>(_ range: T) -> some View '
                           f'where T : RangeExpression, T.Bound == {size}')
            row = dict(item(['View', method + '(_:)'], 'method', declaration, 'some View', ['T']), generic=True)
            self.assertEqual(lower_size_range(row)['parameters'], [size, size])
            for bad in (dict(row, parameters=['T?']), dict(row, result='Void'),
                        dict(row, declaration=declaration.replace(size, 'Int'))):
                self.assertIs(lower_size_range(bad), bad)


class TaskTests(unittest.TestCase):
    def test_task_only_suspends_inside_the_callback(self):
        from view_tasks import lower
        decl = ('nonisolated func task<T>(id: T, name: String? = nil, executorPreference taskExecutor: any TaskExecutor, '
                'priority: TaskPriority = .userInitiated, file: String = #fileID, line: Int = #line, '
                '_ action: sending @escaping @isolated(any) () async -> Void) -> some View where T : Equatable')
        args = ['T', 'String?', 'any TaskExecutor', 'TaskPriority', 'String', 'Int', '@isolated(any) () async -> Void']
        selector = 'task(id:name:executorPreference:priority:file:line:_:)'
        method = dict(item(['View', selector], 'method', decl, 'some View', args), generic=True)
        projected = lower(method)
        self.assertFalse(projected['generic'])
        self.assertEqual(['String', 'String?', 'ViewTaskExecutor', 'ViewTaskPriority', 'String', 'Int', 'ViewAsyncAction'],
                         projected['parameters'])
        for old, new in [('Equatable', 'Hashable'), ('@isolated(any)', '@MainActor'), ('async', 'async throws'),
                         (') -> some View', ') async -> some View')]:
            bad = dict(method, declaration=decl.replace(old, new))
            self.assertIs(lower(bad), bad)
        for bad in (dict(method, parameters=args[:-1]), dict(method, name=method['name'].replace('_:', 'action:'))):
            self.assertIs(lower(bad), bad)

    def test_refresh_action_must_match_exactly(self):
        from view_tasks import lower
        decl = 'nonisolated func refreshable(action: @escaping @Sendable () async -> Void) -> some View'
        method = item(['View', 'refreshable(action:)'], 'method', decl, 'some View', ['@Sendable () async -> Void'])
        self.assertEqual(['ViewAsyncAction'], lower(method)['parameters'])
        for bad in (dict(method, parameters=['() async -> Void']), dict(method, result='Void'),
                    dict(method, declaration=decl.replace('@escaping ', ''))):
            self.assertIs(lower(bad), bad)


class PreferenceTests(unittest.TestCase):
    def test_preference_specializations_preserve_roles_and_constraints(self):
        from preferences import MODIFIERS, lower
        for selector, (types, declaration, role) in MODIFIERS.items():
            row = dict(item(['View', selector], 'method', 'nonisolated func ' + declaration, 'some View', types),
                       generic=True)
            self.assertEqual(lower(row)['preference'], role)
            for malformed in (dict(row, result='Void'), dict(row, parameters=types[:-1]),
                              dict(row, declaration=row['declaration'].replace(' : PreferenceKey', ' : Equatable')),
                              dict(row, path=['Scene', selector])):
                self.assertIs(lower(malformed), malformed)
            if 'inout' in declaration:
                copy = dict(row, declaration=row['declaration'].replace('inout ', ''))
                self.assertIs(lower(copy), copy)

    def test_preference_builders_use_the_shared_dynamic_value_factory(self):
        from preferences import MODIFIERS
        owner = item(['AnyView'], 'struct', 'struct AnyView')
        adapter = (Path(__file__).parent / 'adapters/Geometry.swift').read_text()
        self.assertIn('func buildDynamicValue<Value>(_ value: Value)', adapter)
        for name in ('backgroundPreferenceValue(_:_:)', 'overlayPreferenceValue(_:_:)'):
            types, declaration, _ = MODIFIERS[name]
            row = dict(item(['View', name], 'method', 'nonisolated func ' + declaration, 'some View', types),
                       generic=True)
            emitter = Emitter('Bridge', set())
            emitter.module('SwiftUI', [owner, row], ['AnyView'], modifiers={'View': 'AnyView'})
            self.assertIn('factory.buildDynamicValue($0)', '\n'.join(emitter.swift))

    def test_preference_builders_force_the_unaligned_overload(self):
        from preferences import apply
        for name in ('backgroundPreferenceValue', 'overlayPreferenceValue'):
            implicit = apply('view.' + name, ['builder'], 'PreferenceBuilder')
            explicit = apply('view.' + name, ['center', 'builder'], 'PreferenceBuilder')
            self.assertIn(name + '(_:_:)(VSBPreferences.self, builder)', implicit)
            self.assertIn(name + '(VSBPreferences.self, alignment: center, builder)', explicit)


class EnvironmentTests(unittest.TestCase):
    def test_environment_objects_preserve_constraints_and_scene_capture(self):
        from environment import lower
        rows = [item(['AnyView'], 'struct', 'struct AnyView'), item(['Scene'], 'protocol', 'protocol Scene')]
        for parent in ('View', 'Scene'):
            for name, arg, protocol, box in (
                    ('environment', 'T?', 'AnyObject, T : Observable', '@FocusModel?'),
                    ('environmentObject', 'T', 'ObservableObject', '@FocusObject')):
                decl = f'nonisolated func {name}<T>(_ object: {arg}) -> some {parent} where T : {protocol}'
                row = dict(item([parent, name + '(_:)'], 'method', decl, 'some ' + parent, [arg]), generic=True)
                rows.append(row)
                self.assertEqual(lower(row)['parameters'], [box])
                for bad in (dict(row, parameters=['T' if arg == 'T?' else 'T?']),
                            dict(row, generic=False), dict(row, result='Void'),
                            dict(row, declaration=decl + ', T : Sendable')):
                    self.assertIs(lower(bad), bad)
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', rows, ['AnyView'], modifiers={'View': 'AnyView', 'Scene': 'SceneConfiguration'})
        swift = '\n'.join(emitter.swift)
        self.assertEqual(swift.count(r'.environment(\.vsbHasStringObject, true)'), 2)
        self.assertIn('let input0 = a0.map { vsbBorrow($0, VSBFocusedTextModel.self).value }', swift)
        self.assertIn('let input0 = vsbBorrow(a0, VSBStringState.self).value', swift)
        managed = '\n'.join(emitter.managed)
        for owner in ('AnyView', 'SceneConfiguration'):
            self.assertIn(f'public {owner} EnvironmentModel(FocusedTextModel? arg0)', managed)
            self.assertIn(f'public {owner} EnvironmentObject(StringBinding arg0)', managed)

    def test_environment_transform_requires_exact_inout_signature(self):
        from environment import lower
        for parent in ('Scene', 'View'):
            types = ['WritableKeyPath<EnvironmentValues, V>', '(inout V) -> Void']
            decl = ('nonisolated func transformEnvironment<V>(_ keyPath: WritableKeyPath<EnvironmentValues, V>, '
                    'transform: @escaping (inout V) -> Void) -> some ' + parent)
            row = dict(item([parent, 'transformEnvironment(_:transform:)'], 'method', decl, 'some ' + parent, types),
                       generic=True)
            self.assertEqual(lower(row)['parameters'], ['EnvironmentTransform'])
            for bad in (dict(row, parameters=types[:1]), dict(row, result='Void'),
                        dict(row, declaration=decl.replace('inout ', '')),
                        dict(row, declaration=decl.replace('@escaping ', '')),
                        dict(row, declaration=decl.replace('WritableKeyPath', 'KeyPath'))):
                self.assertIs(lower(bad), bad)

    def test_setting_requires_writable_key_path_and_matching_value(self):
        from environment import lower
        for parent in ['View', 'Scene']:
            params = ['WritableKeyPath<EnvironmentValues, V>', 'V']
            decl = ('nonisolated func environment<V>(_ keyPath: WritableKeyPath<EnvironmentValues, V>, '
                    '_ value: V) -> some ' + parent)
            row = dict(item([parent, 'environment(_:_:)'], 'method', decl, 'some ' + parent, params), generic=True)
            self.assertEqual(lower(row)['parameters'], ['EnvironmentSetting'])
            for bad in (dict(row, declaration=decl.replace('WritableKeyPath', 'KeyPath')),
                        dict(row, parameters=[params[0], 'String']), dict(row, result='Void'),
                        dict(row, declaration=decl + ' where V : Sendable')):
                self.assertIs(lower(bad), bad)

    def test_capture_requires_a_verified_writable_property_and_both_accessors(self):
        import environment
        def entry(status='swift-wrapper', minimum=None, setter=True):
            imports = {'get': {'method': 'read'}}
            if setter:
                imports['set'] = {'method': 'write'}
            return dict(module='SwiftUI', name='EnvironmentValues.lineLimit', status=status,
                        managed='SwiftBindings.SwiftUI.EnvironmentValues.LineLimit', environmentType='nint?', imports=imports, requires=minimum)
        for row in (entry('compiler-deprecated'), entry(setter=False)):
            emitter = SimpleNamespace(report=[row], managed=[])
            self.assertNotIn('writecapture', environment.captures(emitter))
            self.assertNotIn('CaptureLineLimit', ''.join(emitter.managed))
            self.assertNotIn('ForLineLimit', ''.join(emitter.managed))
        emitter = SimpleNamespace(report=[entry(minimum='26.4.0')], managed=[])
        swift = environment.captures(emitter)
        code = ''.join(emitter.managed)
        self.assertIn(r'VSBEnvironmentSetting(\.lineLimit, raw)', swift)
        self.assertIn('@available(visionOS 26.4.0, *)', swift)
        self.assertIn('SupportedOSPlatform("visionos26.4")', code)
        self.assertIn('Require(26, 4, 0)', code)
        self.assertIn('CaptureLineLimit()', code)
        self.assertIn('ForLineLimit(Func<nint?, nint?> transform)', code)
        self.assertEqual(code.count('Require(26, 4, 0)'), 2)

    def test_activity_overloads_require_the_original_payload(self):
        from triggers import lower
        decl = ('nonisolated func userActivity<P>(_ activityType: String, element: P?, '
                '_ update: @escaping (P, NSUserActivity) -> ()) -> some View')
        row = dict(item(['View', 'userActivity(_:element:_:)'], 'method', decl, 'some View',
                        ['String', 'P?', '(P, NSUserActivity) -> ()']), generic=True)
        self.assertEqual(['String', 'String?', 'TriggerElement'], lower(row)['parameters'])
        for bad in (dict(row, declaration=decl.replace('P?', 'P')),
                    dict(row, parameters=['String', 'P?', '(NSUserActivity) -> ()'])):
            self.assertIs(lower(bad), bad)


class TriggerTests(unittest.TestCase):
    def test_change_overloads_keep_arity_and_constraints(self):
        from triggers import lower
        for parent in ('View', 'Scene'):
            for signature, kind in [('() -> Void', 'TriggerAction'), ('(V, V) -> Void', 'TriggerPair')]:
                decl = (f'nonisolated func onChange<V>(of value: V, initial: Bool = false, _ action: @escaping '
                        f'{signature}) -> some {parent} where V : Equatable')
                method = dict(item([parent, 'onChange(of:initial:_:)'], 'method', decl,
                                   'some ' + parent, ['V', 'Bool', signature]), generic=True)
                projected = lower(method)
                self.assertFalse(projected['generic'])
                self.assertEqual(['String', 'Bool', kind], projected['parameters'])
                for bad in (dict(method, declaration=decl + ', V : Identifiable'),
                            dict(method, parameters=['V', 'Bool', '(V) -> Void']),
                            dict(method, result='Void')):
                    self.assertIs(lower(bad), bad)

    def test_inout_requires_the_transaction_closure(self):
        from triggers import lower
        decl = 'nonisolated func transaction(_ transform: @escaping (inout Transaction) -> Void) -> some View'
        method = item(['View', 'transaction(_:)'], 'method', decl, 'some View', ['(inout Transaction) -> Void'])
        self.assertEqual(['TriggerTransaction'], lower(method)['parameters'])
        bad = dict(method, declaration=decl.replace('inout Transaction', 'inout Animation'))
        self.assertIs(lower(bad), bad)


class InventoryTests(unittest.TestCase):
    def test_overrides_preserve_precise_targets_without_guessing(self):
        symbol = {'identifier': {'precise': 's:host'}, 'pathComponents': ['Host', 'loadView()'],
                  'accessLevel': 'open', 'kind': {'identifier': 'swift.method'}}
        parent = 'c:objc(cs)UIViewController(im)loadView'
        edge = dict(kind='overrides', source='s:host', target=parent)
        graph = {'symbols': [symbol], 'relationships': [dict(edge, kind='memberOf'), dict(edge, source='s:other')]}
        self.assertEqual(inventory(graph, '1.0')[0]['overrides'], [])
        graph['relationships'].extend([edge, edge, dict(edge, target='c:other')])
        self.assertEqual(inventory(graph, '1.0')[0]['overrides'], sorted([parent, 'c:other']))

    def test_colons_inside_attributes_and_property_types(self):
        graph = {'symbols': [{
            'identifier': {'precise': 'test:settings'}, 'pathComponents': ['Options', 'settings'],
            'accessLevel': 'public', 'kind': {'identifier': 'swift.type.property'},
            'declarationFragments': [{'spelling': '@backDeployed(before: visionOS 26.1)\\n'
                                      'static var settings: [String: Int] { get set }'}],
        }]}
        row, = inventory(graph, '1.0')
        self.assertEqual('[String: Int]', row['result'])


class GapReasonTests(unittest.TestCase):
    def test_separate_signature_from_availability(self):
        from emit import gap_reason
        owner = item(['Scene'], 'struct', 'struct Scene', minimum='2.0.0')
        member = item(['Scene', 'load()'], 'method', 'func load() -> Unknown', 'Unknown', minimum='2.0.0')
        self.assertEqual(gap_reason(member, owner, {'Scene'}, None), 'unsupported-result')
        self.assertEqual(gap_reason(member, owner, {'Scene'}, 'name-collision'), 'name-collision')
        self.assertEqual(gap_reason(dict(member, result='String'), owner, {'Scene'}, None), 'unselected')
        self.assertEqual(member['status'], 'introduced-later')
        protocol = dict(owner, kind='protocol')
        self.assertEqual(gap_reason(member, protocol, set(), None), 'protocol-member')
        self.assertEqual(gap_reason(dict(member, generic=True), protocol, set(), None), 'generic-protocol-member')
        with self.assertRaisesRegex(ValueError, 'Not a pending'):
            gap_reason(dict(member, status='unavailable'), owner, set(), None)


class SceneTests(unittest.TestCase):
    def test_placement_requires_the_escaping_closure_and_sdk_version(self):
        from scenes import append_placement
        declaration = ('nonisolated func defaultWindowPlacement(_ makePlacement: @escaping '
                       '(WindowLayoutRoot, WindowPlacementContext) -> WindowPlacement) -> some Scene')
        row = item(['Scene', 'defaultWindowPlacement(_:)'], 'method', declaration, 'some Scene', minimum='2.0.0')
        emitter = Emitter('Bridge', set())
        append_placement(emitter, [row], row['name'])
        name, binding, version = next(iter(emitter.wrappers.values()))
        self.assertEqual((name, binding['id'], version), ('vsbdefaultwindowplacement', row['id'], '2.0.0'))
        self.assertNotIn('@minimum@', '\n'.join(emitter.swift))
        for bad in (dict(row, introduced=None), dict(row, declaration=declaration.replace('@escaping ', '')),
                    dict(row, status='unavailable')):
            with self.assertRaisesRegex(ValueError, 'Missing default window placement'):
                append_placement(emitter, [bad], row['name'])

    def test_tracking_limitations_preserve_both_set_accessors(self):
        owner = item(['EnvironmentValues'], 'struct', 'struct EnvironmentValues')
        limitation = item(['WorldTrackingLimitation'], 'struct', 'struct WorldTrackingLimitation')
        prop = item(['EnvironmentValues', 'worldTrackingLimitations'], 'property',
                    'var worldTrackingLimitations: Set<WorldTrackingLimitation> { get set }',
                    'Set<WorldTrackingLimitation>', minimum='2.0.0')
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', [owner, limitation, prop],
                       {'EnvironmentValues': ['worldTrackingLimitations'], 'WorldTrackingLimitation': []})
        code = '\n'.join(emitter.swift)
        self.assertIn('vsbPackArray(Array(', code)
        self.assertIn(' = Set(vsbUnpackArray(', code)
        self.assertIn('public WorldTrackingLimitation[] WorldTrackingLimitations', '\n'.join(emitter.managed))
        self.assertEqual([v[2] for v in emitter.wrappers.values()], ['2.0.0', '2.0.0'])

    def test_physical_metrics_use_foundation_and_spatial_owners(self):
        owner = item(['PhysicalMetricsConverter'], 'struct', 'struct PhysicalMetricsConverter')
        method = item(['PhysicalMetricsConverter', 'convert(_:to:)'], 'method',
                      'func convert(_ size: Size3D, to unit: UnitLength) -> Size3D',
                      'Size3D', ['Size3D', 'UnitLength'])
        selection = {'PhysicalMetricsConverter': ['convert(_:to:)']}
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', [owner, method], selection)
        code = '\n'.join(emitter.swift)
        self.assertIn('vsbBorrow(a0, Spatial.Size3D.self).value', code)
        self.assertIn('vsbBorrow(a1, Foundation.UnitLength.self).value', code)
        self.assertIn('as Spatial.Size3D', code)
        self.assertIn('return new global::SwiftBindings.Spatial.Size3D(data)', '\n'.join(emitter.managed))
        for bad in (dict(method, result='Rect3D'), dict(method, parameters=['Size3D', 'UnitMass'])):
            with self.assertRaises(ValueError):
                Emitter('Bridge', set()).module('SwiftUI', [owner, bad], selection)

    def test_scene_modifier_captures_the_swift_value_before_returning(self):
        owner = item(['Scene'], 'protocol', 'protocol Scene')
        argument = item(['Resizability'], 'struct', 'struct Resizability')
        modifier = item(['Scene', 'resize(_:)'], 'method', 'func resize(_ size: Resizability) -> some Scene',
                        'some Scene', ['Resizability'], '2.0.0')
        selection = {'Resizability': []}
        protocols = {'SceneConfiguration': {'Scene': ['resize(_:)']}}
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', [owner, argument, modifier], selection, protocols)
        code = '\n'.join(emitter.swift)
        self.assertIn('let input0 = vsbBorrow(a0, SwiftUI.Resizability.self).value', code)
        self.assertIn('appending { scene in scene.`resize`(input0) }', code)
        self.assertIn('public SceneConfiguration Resize(Resizability arg0)', '\n'.join(emitter.managed))
        self.assertEqual('2.0.0', next(iter(emitter.wrappers.values()))[2])
        for bad in (dict(modifier, result='some View'), dict(modifier, generic=True),
                    dict(modifier, declaration='func resize(_ size: Resizability) async -> some Scene')):
            with self.assertRaises(ValueError):
                Emitter('Bridge', set()).module('SwiftUI', [owner, argument, bad], selection, protocols)


class ConstrainedStyleTests(unittest.TestCase):
    def test_projection_requires_exact_concrete_self(self):
        owner = item(['CustomStyle'], 'struct', 'struct CustomStyle')
        same = dict(kind='sameType', lhs='Self', rhs='CustomStyle', rhsPrecise=owner['id'])
        ext = dict(typeKind='swift.protocol', constraints=[same])
        self.assertEqual(owner['id'], concrete_self(dict(swiftExtension=ext, swiftGenerics=dict(constraints=[same]))))
        self.assertIsNone(concrete_self(dict(swiftExtension=ext, swiftGenerics=dict(parameters=[{'name': 'T'}]))))
        self.assertIsNone(concrete_self(dict(swiftExtension=ext, swiftGenerics=dict(constraints=[dict(kind='conformance')]))))
        factory = dict(item(['Style', 'custom'], 'type.property', 'static var custom: CustomStyle { get }',
                            'CustomStyle'), generic=True)
        def project(key):
            output = Emitter('Bridge', set())
            output.module('SwiftUI', [owner, dict(factory, concrete_self=key)],
                          {'CustomStyle': []}, {'CustomStyle': {'Style': ['custom']}})
            return output
        self.assertIn('SwiftUI.CustomStyle.`custom`', '\n'.join(project(owner['id']).swift))
        with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
            project('another:CustomStyle')

    def test_ranges_keep_distinct_types_and_bounds(self):
        view = item(['AnyView'], 'struct', 'struct AnyView')
        rows = [view]
        for shape in ('ClosedRange', 'PartialRangeFrom', 'PartialRangeThrough'):
            typ = shape + '<Int>'
            rows.append(dict(item(['View', 'lineLimit(_:)'], 'method', f'func lineLimit(_ n: {typ}) -> some View',
                                  'some View', [typ]), id='test:' + shape))
        output = Emitter('Bridge', set())
        output.module('SwiftUI', rows, {'AnyView': []}, {'AnyView': {'View': ['lineLimit(_:)']}})
        self.assertEqual(3, len(output.wrappers))
        self.assertNotIn('VSBBoundContent', '\n'.join(output.swift))
        for bounds in ('a0LowerBound...a0UpperBound', 'a0LowerBound...', '...a0UpperBound'):
            self.assertIn(f'({bounds})', '\n'.join(output.swift))
        self.assertIn('LowerBound <= arg0.UpperBound', '\n'.join(output.managed))


class AnchorStreamTests(unittest.TestCase):
    def test_provider_streams_reject_unknown_or_throwing_sequences(self):
        owner = dict(item(['Provider'], 'class', 'final class Provider'), provider=True)
        event = item(['Event'], 'struct', 'struct Event')
        for result, mapped in [('some AsyncSequence<Event, Never>', True),
                               ('some AsyncSequence<Event, Error>', False),
                               ('some AsyncSequence<Unknown, Never>', False)]:
            prop = item(['Provider', 'events'], 'property', f'var events: {result} {{ get }}',
                        result, minimum='26.0.0')
            emitter = Emitter('Bridge', set())
            emitter.module('ARKit', [owner, prop, event], ['Provider', 'Event'])
            managed = '\n'.join(emitter.managed)
            self.assertEqual(mapped, 'ProviderUpdates<Event> Events' in managed)
            self.assertEqual(mapped, 'iterator.next(isolation: nil)' in '\n'.join(emitter.swift))
            if mapped:
                self.assertEqual('26.0.0', next(iter(emitter.wrappers.values()))[2])

    def test_only_known_provider_streams_are_lowered(self):
        provider = dict(item(['ExampleProvider'], 'class', 'final class ExampleProvider'), provider=True)
        anchor = item(['ExampleAnchor'], 'struct', 'struct ExampleAnchor')
        method = item(['ExampleProvider', 'anchorUpdates(forID:)'], 'method',
                      'func anchorUpdates(forID id: UUID) -> AnchorUpdateSequence<ExampleAnchor>',
                      'AnchorUpdateSequence<ExampleAnchor>', ['UUID'], '26.0.0')
        selection = {'ExampleProvider': ['anchorUpdates(forID:)'], 'ExampleAnchor': []}
        emitter = Emitter('Bridge', set())
        emitter.module('ARKit', [provider, anchor, method], selection)
        self.assertIn('VSBUpdateStream(', '\n'.join(emitter.swift))
        self.assertIn('AnchorUpdateSequence<ExampleAnchor> AnchorUpdates(global::System.Guid arg0)',
                      '\n'.join(emitter.managed))
        self.assertEqual('26.0.0', next(iter(emitter.wrappers.values()))[2])
        for bad in (dict(method, result='AnchorUpdateSequence<Missing>'), dict(method, parameters=['Int']),
                    dict(method, result='AnchorUpdateSequence<ExampleAnchor>?')):
            with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
                Emitter('Bridge', set()).module('ARKit', [provider, anchor, bad], selection)
        with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
            Emitter('Bridge', set()).module('ARKit', [dict(provider, provider=False), anchor, method], selection)


class NestedTypeTests(unittest.TestCase):
    def test_enum_payload_proof_requires_linked_injection(self):
        from constructor_audit import enum_payload
        row = dict(name='Blend.fixed(_:)', imports={'call': {'entryPoint': 'entry'}})
        for instruction in ['inject_enum_addr %4, #Blend.fixed!enumelt',
                            '%1 = enum $Blend, #Blend.fixed!enumelt, %3 : $Int']:
            proof = enum_payload({'entry': instruction}, {'entry'}, row)
            self.assertEqual('#Blend.fixed!enumelt', proof['element'])
            with self.assertRaises(ValueError):
                enum_payload({'entry': instruction}, set(), row)
            with self.assertRaises(ValueError):
                enum_payload({'entry': instruction.replace('fixed', 'other')}, {'entry'}, row)
        with self.assertRaises(ValueError):
            enum_payload({'entry': '%1 = init_enum_data_addr %4, #Blend.fixed!enumelt'}, {'entry'}, row)

    def test_date_picker_requires_date_selection_and_range_types(self):
        from content_builders import shape
        for kind in ('ClosedRange<Date>', 'PartialRangeThrough<Date>', 'PartialRangeFrom<Date>'):
            text = (f'nonisolated init(selection: Binding<Date>, in range: {kind}, '
                    'displayedComponents: DatePicker<Label>.Components, @ContentBuilder label: () -> Label)')
            params = ['Binding<Date>', kind, 'DatePicker<Label>.Components', '() -> Label']
            row = item(['DatePicker', 'init(selection:in:displayedComponents:label:)'], 'init', text, 'DatePicker', params)
            self.assertEqual(('DatePicker', [('selection', params[0]), ('in', kind),
                                              ('displayedComponents', params[2]), ('label', 'view')]),
                             shape(row, {'DatePicker'}))
            for i, bad in enumerate(('Binding<String>', 'Range<Date>', 'Int', '(Date) -> Label')):
                self.assertIsNone(shape(dict(row, parameters=params[:i] + [bad] + params[i + 1:]), {'DatePicker'}))

    def test_toggles_preserve_bool_selection_and_distinct_image_overloads(self):
        from content_builders import shape
        text = ('nonisolated init<S, C>(_ title: S, image: ImageResource, sources: C, '
                'isOn: KeyPath<C.Element, Binding<Bool>>) where S : StringProtocol, C : RandomAccessCollection')
        params = ['S', 'ImageResource', 'C', 'KeyPath<C.Element, Binding<Bool>>']
        row = item(['Toggle', 'init(_:image:sources:isOn:)'], 'init', text, 'Toggle', params)
        self.assertEqual(('Toggle', [('_', 'String'), ('image', 'ImageResource'), ('sources', 'PickerSources'),
                                     ('isOn', 'PickerKeyPath')]), shape(row, {'Toggle'}))
        self.assertIsNone(shape(dict(row, parameters=[*params[:3], 'Binding<Bool>']), {'Toggle'}))
        self.assertIsNone(shape(dict(row, declaration=text.replace('Binding<Bool>', 'Binding<Int>')), {'Toggle'}))

    def test_picker_requires_exact_multi_source_binding_and_keypath(self):
        from content_builders import shape
        text = ('nonisolated init<C>(sources: C, selection: KeyPath<C.Element, Binding<SelectionValue>>, '
                '@ContentBuilder content: () -> Content, @ContentBuilder label: () -> Label) '
                'where C : RandomAccessCollection')
        parameters = ['C', 'KeyPath<C.Element, Binding<SelectionValue>>', '() -> Content', '() -> Label']
        row = item(['Picker', 'init(sources:selection:content:label:)'], 'init', text, 'Picker', parameters)
        plan = shape(row, {'Picker'})
        self.assertEqual([('sources', 'PickerSources'), ('selection', 'PickerKeyPath')], plan[1][:2])
        for a, b in [('KeyPath', 'WritableKeyPath'), ('RandomAccessCollection', 'Sequence'),
                     ('Binding<SelectionValue>', 'Binding<Bool>')]:
            self.assertIsNone(shape(dict(row, declaration=text.replace(a, b)), {'Picker'}))
        self.assertIsNone(shape(dict(row, parameters=['C', 'String', *parameters[2:]]), {'Picker'}))

    def test_enum_payloads_require_matching_labels_and_explicit_arguments(self):
        from emit import lower_case
        def lowered(selector, payload):
            return lower_case(item(['Mode', selector], 'enum.case', 'case custom(' + payload + ')'), 'Mode')
        self.assertEqual(['String', 'Int', 'CGFloat'], lowered('custom(_:count:size:)',
                         'String, count: Int = 2, size: CGFloat = .infinity')['parameters'])
        self.assertEqual(['[UInt8]', '[UInt32]'], lowered('custom(_:_:)', '[UInt8], [UInt32]')['parameters'])
        self.assertEqual(['TimeInterval?', 'Mode.Style'], lowered('custom(delay:style:)',
                         'delay: TimeInterval? = nil, style: Mode.Style')['parameters'])
        for payload in ['tag: String', 'Int = factory()', 'String, Int', '() -> Int',
                        '(Int, Float)', '[String: Int]', 'any Error', 'Bool = ']:
            self.assertEqual('enum.case', lowered('custom(_:)', payload)['kind'], payload)

    def test_disambiguates_static_property_and_case_constructor(self):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Mode'], 'enum', 'enum Mode'),
            item(['Mode', 'mirror'], 'type.property', 'static var mirror: Mode { get }', 'Mode'),
            item(['Mode', 'mirror(in:)'], 'enum.case', 'case mirror(in: Int)'),
        ])
        code = '\n'.join(emitter.swift)
        self.assertIn('vsbRetain(Example.Mode.`mirror` as Example.Mode)', code)
        self.assertIn('vsbRetain(Example.Mode.`mirror`(in: a0) as Example.Mode)', code)

    def test_namespace_specializations_preserve_id_and_scope_constraints(self):
        from emit import lower_namespace
        method = dict(item(['View', 'accessibilityLinkedGroup(id:in:)'], 'method',
                           'nonisolated func accessibilityLinkedGroup<ID>(id: ID, in namespace: Namespace.ID) -> some View where ID : Hashable',
                           'some View', ['ID', 'Namespace.ID']), generic=True)
        self.assertEqual(['String', 'Namespace.ID'], lower_namespace(method)['parameters'])
        self.assertFalse(lower_namespace(method)['generic'])
        for invalid in (dict(method, result='Void'), dict(method, name='View.other(id:in:)'),
                        dict(method, parameters=['ID', 'Namespace.ID?']),
                        dict(method, declaration=method['declaration'] + ', ID : Codable')):
            self.assertIs(lower_namespace(invalid), invalid)
        drag = dict(item(['View', 'draggable(containerItemID:containerNamespace:)'], 'method',
                         'nonisolated func draggable<ItemID>(containerItemID: ItemID, containerNamespace: Namespace.ID? = nil) -> some View where ItemID : Hashable, ItemID : Sendable',
                         'some View', ['ItemID', 'Namespace.ID?']), generic=True)
        self.assertEqual(['String', 'Namespace.ID?'], lower_namespace(drag)['parameters'])
        self.assertTrue(lower_namespace(dict(drag, declaration=drag['declaration'].replace('Sendable', 'Transferable')))['generic'])

    def test_refined_alias_requires_public_unambiguous_selection(self):
        parent = item(['Angles'], 'struct', 'struct Angles')
        alias = item(['Angles', 'Order'], 'typealias', 'typealias Order = __Order')
        value = item(['Angles', 'order'], 'property', 'var order: __Order { get set }', '__Order')
        method = item(['Angles', 'apply(order:)'], 'method', 'func apply(order: __Order)', 'Void', ['__Order'])
        rows = [parent, alias, value, method]
        selected = ['Angles', 'Angles.Order']
        emitter = Emitter('Bridge', set())
        emitter.module('Example', rows, selected)
        self.assertIn('AnglesOrder Order', chr(10).join(emitter.managed))
        self.assertIn('Apply(AnglesOrder arg0)', chr(10).join(emitter.managed))
        self.assertNotIn('__Order', chr(10).join(emitter.swift))
        self.assertEqual('__Order', value['result'])
        self.assertEqual(['__Order'], method['parameters'])
        unselected = Emitter('Bridge', set())
        unselected.module('Example', rows, ['Angles'])
        self.assertFalse(any(entry.get('managed') for entry in unselected.report))
        for invalid in (dict(alias, status='unavailable'), dict(alias, generic=True),
                        dict(alias, declaration='typealias Other = __Order'),
                        dict(alias, declaration='typealias Order = _Private')):
            with self.assertRaisesRegex(ValueError, 'missing or unsupported'):
                Emitter('Bridge', set()).module('Example', [parent, invalid], selected)
        conflict = item(['Angles', 'Other'], 'typealias', 'typealias Other = __Order')
        with self.assertRaisesRegex(ValueError, 'Ambiguous refined'):
            Emitter('Bridge', set()).module('Example', [*rows, conflict], [*selected, 'Angles.Other'])

    def test_distinguish_types_with_the_same_leaf_name(self):
        emitter = Emitter('Bridge', set())
        rows = []
        for owner in ('Hand', 'Body'):
            rows.extend([
                item([owner], 'struct', 'struct ' + owner),
                item([owner, 'Joint'], 'struct', 'struct Joint'),
                item([owner, 'joints'], 'property', 'var joints: [' + owner + '.Joint] { get }',
                     '[' + owner + '.Joint]'),
            ])
        emitter.module('Example', rows)
        text = '\n'.join(emitter.managed)
        self.assertIn('HandJoint[] Joints', text)
        self.assertIn('BodyJoint[] Joints', text)
        self.assertIn('new BodyJoint(item)', text)
        self.assertIn('new HandJoint(item)', text)

    def test_reject_ambiguous_names_and_open_generic_parents(self):
        outer = item(['Outer'], 'struct', 'struct Outer')
        nested = item(['Outer', 'Child'], 'struct', 'struct Child')
        conflict = item(['OuterChild'], 'struct', 'struct OuterChild')
        with self.assertRaisesRegex(ValueError, 'ambiguous managed type'):
            Emitter('Bridge', set()).module('Example', [outer, nested, conflict])
        with self.assertRaisesRegex(ValueError, 'unsupported types'):
            Emitter('Bridge', set()).module('Example', [dict(outer, generic=True), nested],
                                           {'Outer.Child': []})


class AccessibilityTests(unittest.TestCase):
    def test_erase_only_verified_modified_content_shapes(self):
        rows = [item(['AnyView'], 'struct', 'struct AnyView')]
        for method, modifier in (('accessibilityHidden', 'AccessibilityAttachmentModifier'),
                                 ('custom', 'OtherModifier')):
            result = f'ModifiedContent<Self, {modifier}>'
            rows.append(item(['View', method + '(_:)'], 'method', f'func {method}(_ hidden: Bool) -> {result}',
                             result, ['Bool']))
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', rows, {'AnyView': []}, {'AnyView': {'View': ['accessibilityHidden(_:)']}})
        self.assertIn('vsbRetain(SwiftUI.AnyView(', '\n'.join(emitter.swift))
        self.assertIn('public AnyView AccessibilityHidden(bool arg0)', '\n'.join(emitter.managed))
        with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
            Emitter('Bridge', set()).module('SwiftUI', rows, {'AnyView': []}, {'AnyView': {'View': ['custom(_:)']}})


class ConstructorAuditTests(unittest.TestCase):
    def test_same_selector_in_another_wrapper_is_not_proof(self):
        from constructor_audit import check_calls
        row = dict(module='SwiftUI', name='Text.init(_:)', status='swift-wrapper',
                   id='s:Expectedfc', imports={'call': {'entryPoint': '$sWrapper'}})
        def body(entry, target):
            return (f'sil [ossa] @{entry} : $@convention(thin) () -> () {{\n'
                    f'  %1 = function_ref @{target} : $@convention(method) () -> ()\n'
                    f"}} // end sil function '{entry}'\n")
        linked = {'$sWrapper', '$sOther'}
        expected = body('$sWrapper', '$sExpectedfC')
        checked = check_calls(expected, linked, [row])
        self.assertEqual(checked['SwiftUI:s:Expectedfc']['constructor'], '$sExpectedfC')
        with self.assertRaisesRegex(ValueError, 'Missing compiled'):
            check_calls(expected, set(), [row])
        wrong = body('$sWrapper', '$sDifferentfC') + body('$sOther', '$sExpectedfC')
        with self.assertRaisesRegex(ValueError, 'overload mismatch'):
            check_calls(wrong, linked, [row])


    def test_observed_generic_modifiers_validate_full_signature(self):
        view = item(['AnyView'], 'struct', 'struct AnyView')
        decl = ('nonisolated func present<S, V>(text: Binding<String>, active: Binding<Bool>, prompt: S, '
                '@ContentBuilder make: () -> V) -> some View where S : StringProtocol, V : View')
        args = ['Binding<String>', 'Binding<Bool>', 'S', '() -> V']
        method = item(['View', 'present(text:active:prompt:make:)'], 'method', decl, 'some View', args)

        def emit(declaration, params=args):
            emitter = Emitter('Bridge', set())
            emitter.module('SwiftUI', [view, dict(method, generic=True, declaration=declaration, parameters=params)],
                           ['AnyView'], modifiers={'View': 'AnyView'})
            return emitter

        output = emit(decl)
        code = '\n'.join(output.swift)
        self.assertIn('StringBinding arg0, BoolBinding arg1, string arg2, Func<View> arg3', '\n'.join(output.managed))
        self.assertEqual(code.count('VSBBoundContent('), 2)
        self.assertIn('text: binding, active: binding1', code)
        simple = emit(decl.replace('S, V>', 'S>').replace(', @ContentBuilder make: () -> V', '')
                      .replace(', V : View', '').replace('prompt: S)', 'prompt: S, make: Bool)'),
                      args[:3] + ['Bool'])
        self.assertIn('string arg2, bool arg3', '\n'.join(simple.managed))
        for invalid in (decl.replace('StringProtocol', 'Collection'), decl.replace('@ContentBuilder ', ''),
                        decl.replace('() ->', '@escaping () ->'), decl + ', S : Hashable'):
            self.assertNotIn(' Present(', '\n'.join(emit(invalid).managed))

    def test_discovery_stays_on_public_concrete_dependencies(self):
        from emit import discover_types
        def typ(name, **fields):
            return dict(item(name.split('.'), 'struct', 'struct ' + name), **fields)
        rows = [typ('Root'), typ('Outer'), typ('Outer.Input'), typ('Later', status='introduced-later'),
                typ('Nested'), typ('Unknown', generic=True), typ('Unknown.Child'), typ('Manual'), typ('CustomView', view=True),
                typ('Old', status='deprecated'), typ('Result'), typ('Modifier'), typ('Legacy')]
        rows += [item(['Root', 'first'], 'method', '', 'Result?', ['[Outer.Input]?', 'Later', 'Unknown.Child', 'CustomView']),
                 item(['Result', 'follow'], 'property', '', 'Nested'),
                 item(['Root', 'other'], 'method', '', 'Manual', ['Old', 'Legacy']),
                 item(['View', 'decorate'], 'method', '', 'some View', ['Modifier'])]
        spec = dict(types=['Root'], typeDiscovery='referenced', modifiers={'View': 'Root'},
                    adapters={'Manual.init()': 'Operation.Create'}, scenes={'enums': {'Legacy': {}}})
        projected = discover_types(rows, spec)
        self.assertEqual(projected, ['Later', 'Modifier', 'Outer', 'Outer.Input', 'Result', 'Root'])
        self.assertEqual(spec['types'], ['Root'])
        self.assertEqual(discover_types(rows[::-1], spec), projected)
        self.assertEqual(discover_types(rows, dict(spec, typeDiscovery='all')), sorted(projected + ['Nested']))
        self.assertEqual(discover_types(rows, dict(types=['Root'])), ['Root'])

    def test_concrete_aliases_terminate_only_at_selected_types(self):
        from emit import concrete_aliases
        a = item(['A', 'Color'], 'typealias', 'typealias Color = B.Tint')
        b = item(['B', 'Tint'], 'typealias', 'typealias Tint = Material.Tint', minimum='2.0')
        types = {'Material.Tint'}
        self.assertEqual(concrete_aliases([a, b], types)['A.Color?'], 'Material.Tint?')
        self.assertFalse(concrete_aliases([a, b], {'Tint'}))
        for invalid in (dict(b, declaration='typealias Tint = A.Color'),
                        dict(b, declaration='typealias Other = Material.Tint'),
                        dict(b, declaration='typealias Tint = Material.Tint?'),
                        dict(b, generic=True), dict(b, status='unavailable')):
            self.assertFalse(concrete_aliases([a, invalid], types))
        ambiguous = dict(b, declaration='typealias Tint = Other.Tint')
        self.assertFalse(concrete_aliases([a, b, ambiguous], types | {'Other.Tint'}))

    def test_nested_case_payload_and_platform_object_ownership(self):
        emitter = Emitter('Bridge', set())
        rows = [item(['Blend'], 'enum', 'enum Blend'), item(['Material'], 'struct', 'struct Material'),
                item(['Material', 'Opacity'], 'struct', 'struct Opacity'),
                item(['Blend', 'transparent(opacity:)'], 'enum.case', 'case transparent(opacity: Material.Opacity)'),
                item(['Material', 'tint'], 'property', 'var tint: UIColor { get set }', 'UIColor')]
        emitter.module('RealityKit', rows, ['Blend', 'Material', 'Material.Opacity'])
        swift = '\n'.join(emitter.swift)
        self.assertIn('Unmanaged<UIKit.UIColor>.fromOpaque(a0).takeUnretainedValue()', swift)
        self.assertIn('as UIKit.UIColor).toOpaque()', swift)
        managed = '\n'.join(emitter.managed)
        self.assertIn('Transparent(MaterialOpacity arg0)', managed)
        self.assertIn('SwiftFoundation.AdoptColor(data)', managed)
        self.assertIn('SwiftFoundation.Borrow(value)', managed)
        app = Emitter('App', set())
        app.module('App', rows + [item(['UIColor'], 'struct', 'struct UIColor')])
        self.assertIn('public UIColor Tint', '\n'.join(app.managed))
        self.assertNotIn('AdoptColor', '\n'.join(app.managed))

    def test_arrays_of_material_existentials_are_scoped_to_model_construction(self):
        rows = [item(['ModelEntity'], 'class', 'class ModelEntity'), item(['Mesh'], 'struct', 'struct Mesh'),
                item(['ModelEntity', 'init(mesh:materials:)'], 'init', 'init(mesh: Mesh, materials: [any Material])',
                     args=['Mesh', '[any Material]'])]
        for name in ['RealityKit', 'Example']:
            emitter = Emitter('Bridge', set())
            emitter.module(name, rows, ['ModelEntity', 'Mesh'])
            swift = '\n'.join(emitter.swift)
            managed = '\n'.join(emitter.managed)
            self.assertEqual('vsbBorrow(a1, [any RealityKit.Material].self).value' in swift, name == 'RealityKit')
            self.assertEqual('using var materials1 = ModelEntity.PackMaterials(arg1)' in managed, name == 'RealityKit')
            self.assertEqual('IMaterial[] arg1' in managed, name == 'RealityKit')

    def test_primitive_aliases_are_exact_and_scoped_to_selected_owners(self):
        from emit import scalar_aliases
        alias = item(['Audio', 'Decibel'], 'typealias', 'typealias Decibel = Double')
        self.assertEqual(scalar_aliases([alias], {'Audio'}), {'Audio.Decibel': 'Double'})
        self.assertFalse(scalar_aliases([alias], {'Other'}))
        for invalid in (dict(alias, status='introduced-later'), dict(alias, declaration='typealias Gain = Double'),
                        dict(alias, declaration='typealias Decibel = Double?')):
            self.assertFalse(scalar_aliases([invalid], {'Audio'}))

    def test_only_public_coding_requirements_are_lowered(self):
        from emit import lower_coding
        source = item(['Value', 'init(from:)'], 'init', 'init(from decoder: any Decoder) throws',
                      'Void', ['any Decoder'])
        sink = item(['Value', 'encode(to:)'], 'method', 'func encode(to encoder: any Encoder) throws',
                    '()', ['any Encoder'])
        for row, name in ((source, 'DecodeJson'), (sink, 'EncodeJson')):
            self.assertEqual(lower_coding(row)['coding'], name)
            for invalid in (dict(row, generic=True), dict(row, parameters=['URL']),
                            dict(row, declaration=row['declaration'].replace('throws', 'async throws'))):
                self.assertNotIn('coding', lower_coding(invalid))
        emitter = Emitter('Bridge', set())
        owner = item(['Value'], 'struct', 'struct Value')
        emitter.module('Spatial', [owner, source, sink], ['Value'])
        output = '\n'.join(emitter.managed)
        self.assertIn('public static Value DecodeJson(string arg0)', output)
        self.assertIn('public string EncodeJson()', output)
        self.assertEqual(output.count('SwiftHandle.Check(error,'), 2)

    def test_linker_ignores_local_type_metadata(self):
        from generate import exported
        names = '000000000001a020 T _$s5valueF\n000000000001beec S _$s5valueFMXX\n'
        with patch('generate.subprocess.check_output', return_value=names):
            self.assertEqual(exported('mock.a'), {'$s5valueF'})

    def test_coding_checks_the_called_requirement_through_the_correct_witness(self):
        from coding_audit import coding_calls
        witness = '$sEntryPayloadTW'
        body = '$sEntryBody'
        sil = '  method #Encodable.encode: function : @' + witness + ' // witness\n'
        row = dict(module='Spatial', id='s:Expected', coding='EncodeJson',
                   imports={'call': {'entryPoint': '$sEntry'}})
        functions = {'$sEntry': '...', witness: ' %1 = function_ref @' + body + ' : ',
                     body: ' %1 = function_ref @$sAlias : '}
        with patch('coding_audit.demangle', return_value={'$sExpected': 'A.encode', '$sAlias': 'A.encode'}):
            verified = coding_calls(sil, functions, {'$sEntry'}, [row])
            self.assertEqual(verified['Spatial:s:Expected']['callee'], '$sAlias')
            with self.assertRaisesRegex(ValueError, 'coding witness'):
                coding_calls(sil.replace(witness, '$sOtherTW'), functions, {'$sEntry'}, [row])
        with patch('coding_audit.demangle', return_value={'$sExpected': 'A.encode', '$sAlias': 'B.encode'}):
            with self.assertRaisesRegex(ValueError, 'Wrong Swift coding'):
                coding_calls(sil, functions, {'$sEntry'}, [row])

    def test_token_builder_keeps_generic_requirements_and_escape_semantics(self):
        from emit import lower_search_tokens
        method = item(['View', 'searchable(text:tokens:suggestedTokens:isPresented:placement:prompt:token:)'], 'method',
                      ('nonisolated func searchable<C, T, S>(text: Binding<String>, tokens: Binding<C>, '
                       'suggestedTokens: Binding<C>, isPresented: Binding<Bool>, placement: SearchFieldPlacement = .automatic, '
                       'prompt: S, @ContentBuilder token: @escaping (C.Element) -> T) -> some View where C : MutableCollection, '
                       'C : RandomAccessCollection, C : RangeReplaceableCollection, T : View, S : StringProtocol, '
                       'C.Element : Identifiable'), 'some View', ['Binding<String>', 'Binding<C>', 'Binding<C>',
                       'Binding<Bool>', 'SearchFieldPlacement', 'S', '(C.Element) -> T'])
        method.update(generic=True)
        lowered = lower_search_tokens(method)
        self.assertEqual(lowered['observed_bindings'], (0, 1, 2, 3))
        self.assertEqual(lowered['token_factory'], 6)
        self.assertFalse(lowered['editable_tokens'])
        view = item(['AnyView'], 'struct', 'struct AnyView')
        placement = item(['SearchFieldPlacement'], 'struct', 'struct SearchFieldPlacement')
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', [view, placement, method], ['AnyView', 'SearchFieldPlacement'],
                       modifiers={'View': 'AnyView'})
        code = '\n'.join(emitter.swift)
        managed = '\n'.join(emitter.managed)
        self.assertEqual(code.count('VSBBoundContent('), 4)
        self.assertIn('token: { value in factory6.buildToken(value) }', code)
        self.assertIn('Func<SearchToken, View> arg6', managed)
        self.assertIn('PresentationFactory.Retain(arg6)', managed)
        self.assertNotIn('ContentFactory.Make', managed)
        for old, new in (('Identifiable', 'Hashable'), ('RangeReplaceableCollection', 'Collection'),
                         ('@escaping ', ''), ('T : View', 'T : Scene'), ('S : StringProtocol', 'S : Sendable')):
            bad = dict(method, declaration=method['declaration'].replace(old, new))
            self.assertTrue(lower_search_tokens(bad)['generic'])

    def test_nested_search_call_must_be_reachable_and_unique(self):
        from constructor_audit import check_calls
        row = dict(module='SwiftUI', name='View.searchable(text:)', status='swift-wrapper',
                   id='s:Expected', imports={'call': {'entryPoint': '$sWrapper'}})

        def body(entry, *targets):
            return (f'sil [ossa] @{entry} : $@convention(thin) () -> () {{\n'
                    + ''.join(f'  %1 = function_ref @{t} : $@convention(method) () -> ()\n' for t in targets)
                    + f"}} // end sil function '{entry}'\n")

        linked = {'$sWrapper'}
        nested = body('$sWrapper', '$sWrapperA') + body('$sWrapperA', '$sWrapperB')
        result = check_calls(nested + body('$sWrapperB', '$sExpected'), linked, [row])
        self.assertEqual(result['SwiftUI:s:Expected']['body'], '$sWrapperB')
        for wrong in (body('$sWrapperB', '$sOther') + body('$sWrapperC', '$sExpected'),
                      body('$sWrapperB', '$sExpected', '$sExpected')):
            with self.assertRaisesRegex(ValueError, 'search overload mismatch'):
                check_calls(nested + wrong, linked, [row])

    def test_dialog_requires_a_direct_reference_in_its_own_body(self):
        from constructor_audit import check_calls
        row = dict(module='SwiftUI', name='View.alert(error:actions:)', status='swift-wrapper',
                   id='s:Expected', imports={'call': {'entryPoint': '$sWrapper'}})
        def body(entry, target):
            return (f'sil [ossa] @{entry} : $@convention(thin) () -> () {{\n'
                    f'  %1 = function_ref @{target} : $@convention(method) () -> ()\n'
                    f"}} // end sil function '{entry}'\n")
        linked = {'$sWrapper'}
        first = body('$sWrapper', '$sWrapperBody')
        valid = first + body('$sWrapperBody', '$sExpected')
        result = check_calls(valid, linked, [row])
        self.assertEqual(result['SwiftUI:s:Expected']['body'], '$sWrapperBody')
        other = body('$sOtherBody', '$sExpected')
        with self.assertRaisesRegex(ValueError, 'dialog overload mismatch'):
            check_calls(first + body('$sWrapperBody', '$sOther') + other, linked, [row])
        with self.assertRaisesRegex(ValueError, 'dialog overload mismatch'):
            check_calls(body('$sWrapper', '$sOtherBody') + other, linked, [row])


class SceneFactoryTests(unittest.TestCase):
    def test_compositor_builders_keep_distinct_defaults_and_generic_types(self):
        from scenes import emit_factory, signature
        for attribute, expected, method in (
                ('ImmersiveSpaceContentBuilder', 'CompositorLayer', 'ForLayerValueWithId'),
                ('CompositorContentBuilder', 'CompositorContentBuilder.Content<CompositorLayer>', 'ForCompositorValueWithId')):
            name, declaration, builder = signature('ImmersiveSpace', None, True, 'default', attribute)
            self.assertIn('@' + attribute + ' ' + builder + ': @escaping (Binding<Data>)', declaration)
            self.assertIn('defaultValue: @escaping () -> Data', declaration)
            row = item(name.split('.'), 'init', declaration)
            emitter = Emitter('Bridge', set())
            emit_factory(emitter, row, 'ImmersiveSpace', None, True, 'default', builder, attribute)
            self.assertIn('SwiftUI.ImmersiveSpace<' + expected + ', String>', emitter.swift[-1])
            self.assertIn('factory.layer(.required(value))', emitter.swift[-1])
            self.assertIn('defaultValue: { factory.initial() }', emitter.swift[-1])
            self.assertIn(method + '(string id, Action<SceneValueBinding,', emitter.managed[-1])
            self.assertIn('Func<string> defaultValue', emitter.managed[-1])

    def test_reject_compositor_or_constrained_replacements(self):
        from scenes import append
        declarations = [
            ('init(content:)', 'init<V>(@ContentBuilder content: @escaping () -> V) where Content == ImmersiveSpaceViewContent<V>, Data == Never, V : View'),
            ('init(id:makeContent:)', 'init<V>(id: String, @ContentBuilder makeContent: @escaping () -> V) where Content == ImmersiveSpaceViewContent<V>, Data == Never, V : View'),
        ]
        for identified in (False, True):
            labels = 'id:' if identified else ''
            prefix = 'id: String, ' if identified else ''
            declarations.extend([
                (f'init({labels}for:content:)', f'init<V>({prefix}for type: Data.Type, @ContentBuilder content: @escaping (Binding<Data?>) -> V) where Content == ImmersiveSpaceViewContent<V>, V : View'),
                (f'init({labels}for:content:defaultValue:)', f'init<V>({prefix}for type: Data.Type = Data.self, @ContentBuilder content: @escaping (Binding<Data>) -> V, defaultValue: @escaping () -> Data) where Content == ImmersiveSpaceViewContent<V>, V : View'),
            ])
        rows = [item(['ImmersiveSpace', selector], 'init', 'nonisolated ' + decl) for selector, decl in declarations]

        def project(inputs):
            emitter = Emitter('Bridge', set())
            append(emitter, inputs, {'factories': {'ImmersiveSpace': []}})
            return emitter

        result = project(rows)
        self.assertEqual(len(result.report), 6)
        self.assertEqual(len(set(r['imports']['call']['method'] for r in result.report)), 6)
        self.assertIn('for: String.self', '\n'.join(result.swift))
        self.assertIn('ForValueWithId(string id, Func<SceneValueBinding, View> content, Func<string> defaultValue)',
                      '\n'.join(result.managed))
        for change in ('@CompositorContentBuilder', '@ImmersiveSpaceContentBuilder'):
            with self.assertRaisesRegex(ValueError, 'Expected one public'):
                project([dict(rows[0], declaration=rows[0]['declaration'].replace('@ContentBuilder', change)), *rows[1:]])
        with self.assertRaisesRegex(ValueError, 'Expected one public'):
            project(rows + [rows[1]])
        with self.assertRaisesRegex(ValueError, 'Expected one public'):
            project([*rows[:-1], dict(rows[-1], declaration=rows[-1]['declaration'] + ', V : Equatable')])


class SelectionTests(unittest.TestCase):
    def test_selection_calls_keep_distinct_binding_types(self):
        from emit import lower_selection, SELECTION_MODIFIERS, OBSERVED
        expected = {
            'View.scrollPosition(id:anchor:)': ('Binding<String?>', 'OptionalStringBinding'),
            'View.scrollPosition(_:anchor:)': ('Binding<ScrollPosition>', 'ScrollPositionBinding'),
            'View.tabViewCustomization(_:)': ('Binding<TabViewCustomization>?', 'TabViewCustomizationBinding?'),
            'View.presentationDetents(_:selection:)': ('Binding<PresentationDetent>', 'PresentationDetentBinding'),
        }
        self.assertEqual(set(expected), set(SELECTION_MODIFIERS))
        for name, (decl, args, index) in SELECTION_MODIFIERS.items():
            row = dict(item(name.split('.'), 'method', decl, 'some View', args), generic='some Hashable' in decl)
            if name.startswith('View.presentationDetents'):
                self.assertIs(row, lower_selection(row))
                row['view_sets'] = (0,)
            result = lower_selection(row)
            self.assertEqual(index, result['observed_binding'])
            typ = result['parameters'][index]
            self.assertEqual(expected[name], (typ, OBSERVED[typ][0]))
            for change in (dict(declaration=decl + ' where V : Sendable'), dict(parameters=args + ['Bool'])):
                self.assertNotIn('observed_binding', lower_selection(dict(row, **change)))

    def test_live_binding_requires_an_exact_settable_or_scene_signature(self):
        import value_bindings
        mode = 'Binding<EditMode>?'
        style = 'Binding<ToolbarLabelStyle>'
        edit = item(['EnvironmentValues', 'editMode'], 'property', 'var editMode: ' + mode + ' { get set }', mode)
        scene = item(['Scene', 'windowToolbarLabelStyle(_:)'], 'method',
                     'nonisolated func windowToolbarLabelStyle(_ toolbarLabelStyle: ' + style + ') -> some Scene',
                     'some Scene', [style])
        self.assertEqual(mode, value_bindings.live(edit)['live_binding'])
        self.assertEqual(style, value_bindings.live(scene)['live_binding'])
        self.assertEqual(('EditModeBinding?', 'SwiftUI.Binding<SwiftUI.EditMode>'), value_bindings.LIVE_TYPES[mode])
        for other in (dict(edit, declaration=edit['declaration'].replace('get set', 'get')),
                      dict(edit, result='Binding<EditMode?>'), dict(scene, result='some View'),
                      dict(scene, parameters=['ToolbarLabelStyle']), dict(scene, declaration='')):
            self.assertIs(value_bindings.live(other), other)

    def test_binding_template_preserves_detent_abi_and_guards_later_values(self):
        import value_bindings
        emitter = Emitter('Bridge', set())
        types = {name: [item([name], 'struct', 'struct ' + name, minimum=None if key == 'detent' else '3.2.1')]
                 for name, key in (value_bindings.VALUES | value_bindings.LIVE).items()}
        value_bindings.append(emitter, types, set(types))
        source, managed = '\n'.join(emitter.swift), '\n'.join(emitter.managed)
        self.assertIn('func vsbnewdetentbinding', source)
        self.assertIn('internal EditModeBinding(nint retained)', managed)
        self.assertIn('SwiftUI.Binding<SwiftUI.EditMode>.self).value.wrappedValue', source)
        self.assertNotIn('internal ScrollPositionBinding(nint retained)', managed)
        self.assertNotIn('@ADOPT@', managed)
        self.assertIn('EntryPoint = "@vsbreaddetentbinding@"', managed)
        self.assertEqual(12, source.count('@available(visionOS 3.2.1, *)'))
        self.assertEqual(4, managed.count('global::VisionOS.Platform.Require(3, 2, 1);'))
        with self.assertRaises(ValueError):
            value_bindings.append(emitter, types, set(types) - {'ScrollPosition'})

    def test_scroll_id_specialization_preserves_metatype_and_anchor_constraints(self):
        import value_bindings
        decl = 'init(idType: (some Hashable & Sendable).Type = Never.self, x: CGFloat)'
        row = dict(item(['ScrollPosition', 'init(idType:x:)'], 'init', decl,
                        args=['(some Hashable & Sendable).Type', 'CGFloat']), generic=True)
        typed = value_bindings.scroll_position(row)
        self.assertTrue(typed['scroll_id_type'])
        self.assertFalse(typed['generic'])
        self.assertEqual(['CGFloat'], typed['parameters'])
        for bad in (dict(row, declaration=decl + ' where ID : Comparable'),
                    dict(row, parameters=['Any.Type', 'CGFloat'])):
            self.assertIs(value_bindings.scroll_position(bad), bad)

    def test_swift_labeled_subscripts_require_the_declared_key_and_both_accessors(self):
        import value_bindings
        for label in ('tab', 'section'):
            typ = 'TabViewCustomization.' + label.title() + 'Customization'
            decl = f'subscript({label} id: String) -> {typ} {{ get set }}'
            row = item(['TabViewCustomization', f'subscript({label}:)'], 'subscript', decl, typ, ['String'])
            self.assertEqual(label, value_bindings.customization(row)['keyed'])
            for bad in (dict(row, result='String'), dict(row, parameters=['Int']),
                        dict(row, declaration=decl.replace('get set', 'get'))):
                self.assertIs(value_bindings.customization(bad), bad)

    def test_optional_background_and_opaque_text_check_constraints(self):
        from emit import lower_text, lower_content_builders
        optional = dict(item(['View', 'listRowBackground(_:)'], 'method',
                             'nonisolated func listRowBackground<V>(_ view: V?) -> some View where V : View',
                             'some View', ['V?']), generic=True)
        self.assertEqual(['AnyView?'], lower_content_builders(optional)['parameters'])
        for constraint in ('Equatable', 'View, V : Codable'):
            stronger = dict(optional, declaration=optional['declaration'][:-4] + constraint)
            self.assertTrue(lower_content_builders(stronger)['generic'])
        result = 'ModifiedContent<Self, AccessibilityAttachmentModifier>'
        decl = 'nonisolated func accessibilityScrollStatus(_ status: some StringProtocol, isEnabled: Bool = true) -> '
        text = dict(item(['View', 'accessibilityScrollStatus(_:isEnabled:)'], 'method',
                         decl + result, result, ['some StringProtocol', 'Bool']), generic=True)
        self.assertEqual(['String', 'Bool'], lower_text(text)['parameters'])
        different = dict(text, declaration=text['declaration'].replace('StringProtocol', 'CustomStringConvertible'))
        self.assertTrue(lower_text(different)['generic'])


class TextProjectionTests(unittest.TestCase):
    def test_single_string_constraint_and_resource_stay_distinct(self):
        view = item(['AnyView'], 'struct', 'struct AnyView')
        name = 'help(_:)'
        generic = dict(item(['View', name], 'method', 'nonisolated func help<S>(_ text: S) -> some View where S : StringProtocol',
                            'some View', ['S']), generic=True)
        resource = dict(item(['View', name], 'method', 'func help(_ resource: LocalizedStringResource) -> some View',
                             'some View', ['LocalizedStringResource']), id='resource')
        def emit(*methods):
            emitter = Emitter('Bridge', set())
            emitter.module('SwiftUI', [view, *methods], {'AnyView': []}, {'AnyView': {'View': [name]}})
            return emitter
        emitter = emit(generic, resource)
        self.assertEqual(2, len(emitter.wrappers))
        managed = '\n'.join(emitter.managed)
        self.assertIn('Help(string arg0)', managed)
        self.assertIn('Help(LocalizedStringResource arg0)', managed)
        self.assertIn('Foundation.LocalizedStringResource.self', '\n'.join(emitter.swift))
        for change in ('Comparable', 'StringProtocol, S : Codable'):
            with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
                emit(dict(generic, declaration=generic['declaration'].replace('StringProtocol', change)))

    def test_input_labels_use_an_ordered_list_not_a_set(self):
        view = item(['AnyView'], 'struct', 'struct AnyView')
        name = 'accessibilityInputLabels(_:)'
        decl = 'func accessibilityInputLabels<S>(_ labels: [S]) -> some View where S : StringProtocol'
        method = dict(item(['View', name], 'method', decl, 'some View', ['[S]']), generic=True)
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', [view, method], {'AnyView': []}, {'AnyView': {'View': [name]}})
        self.assertIn('[String].self', '\n'.join(emitter.swift))
        self.assertIn('StringLabels.Pack(arg0)', '\n'.join(emitter.managed))
        self.assertIn('AccessibilityInputLabels(string[] arg0)', '\n'.join(emitter.managed))


class ObservedBindingTests(unittest.TestCase):
    @staticmethod
    def generate(modifier):
        emitter = Emitter('Bridge', set())
        view = item(['AnyView'], 'struct', 'struct AnyView')
        emitter.module('SwiftUI', [view, modifier], {'AnyView': []}, {'AnyView': {'View': [modifier['path'][-1]]}})
        return '\n'.join(emitter.managed), '\n'.join(emitter.swift)

    def test_optional_presentation_separates_identity_and_disposal(self):
        for name in ('sheet', 'fullScreenCover'):
            decl = (f'nonisolated func {name}<Item, Content>(item: Binding<Item?>, onDismiss: (() -> Void)? = nil, '
                    '@ContentBuilder content: @escaping (Item) -> Content) -> some View '
                    'where Item : Identifiable, Content : View')
            row = dict(item(['View', name + '(item:onDismiss:content:)'], 'method', decl, 'some View',
                            ['Binding<Item?>', '(() -> Void)?', '(Item) -> Content']), generic=True)
            managed, swift = self.generate(row)
            self.assertIn('(OptionalStringBinding arg0, Action? arg1, Func<string, View> arg2)', managed)
            self.assertIn('PresentationFactory.Retain(arg2)', managed)
            capture, body = swift.split('VSBBoundContent(state: state)')
            self.assertIn('VSBOptionalStringState.self', capture)
            self.assertIn('VSBViewAction.self', capture)
            self.assertIn('item: vsbPresentationBinding(binding)', body)
            self.assertIn('factory2.build(value.id)', body)
            self.assertNotIn('vsbBorrow', body)
            for bad in ['Identifiable', '@escaping', 'Item?', 'Content : View']:
                with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
                    self.generate(dict(row, declaration=decl.replace(bad, 'Unexpected')))

    def test_navigation_uses_hashable_string_without_pinning_the_destination(self):
        for label, first, arg in [('for', 'for data: D.Type', 'D.Type'),
                                  ('item', 'item: Binding<Optional<D>>', 'Binding<Optional<D>>')]:
            decl = (f'nonisolated func navigationDestination<D, C>({first}, '
                    '@ContentBuilder destination: @escaping (D) -> C) -> some View where D : Hashable, C : View')
            row = dict(item(['View', f'navigationDestination({label}:destination:)'], 'method', decl, 'some View',
                            [arg, '(D) -> C']), generic=True)
            managed, swift = self.generate(row)
            self.assertIn('Func<string, View>', managed)
            self.assertIn('PresentationFactory.Retain(', managed)
            self.assertIn('for: String.self' if label == 'for' else 'item: binding', swift)
            self.assertIn('.build(value)', swift)
            self.assertNotIn('vsbPresentationBinding', swift)
            with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
                self.generate(dict(row, declaration=decl.replace('Hashable', 'Codable')))

    def test_popover_accepts_only_the_optional_edge_overload(self):
        from emit import lower_item_presentation
        decl = ('@export(implementation) nonisolated func popover<Content>(isPresented: Binding<Bool>, '
                'attachmentAnchor: PopoverAttachmentAnchor = .rect(.bounds), arrowEdge: Edge? = nil, '
                '@ContentBuilder content: @escaping () -> Content) -> some View where Content : View')
        row = dict(item(['View', 'popover(isPresented:attachmentAnchor:arrowEdge:content:)'], 'method', decl, 'some View',
                        ['Binding<Bool>', 'PopoverAttachmentAnchor', 'Edge?', '() -> Content']), generic=True)
        lower = lower_item_presentation(row)
        self.assertEqual(lower['parameters'], ['Binding<Bool>', 'UnitPoint?', 'Edge?', 'AnyView'])
        for bad in [decl.replace('Edge? = nil', 'Edge = .top'), decl.replace('.bounds', '.other'),
                    decl.replace('@escaping ', '')]:
            self.assertTrue(lower_item_presentation(dict(row, declaration=bad))['generic'])

    def test_optional_item_builders_retain_actions_and_message_separately(self):
        decl = ('@export(implementation) nonisolated func alert<S, A, M, T>(_ title: S, item data: Binding<T?>, '
                '@ContentBuilder actions: (T) -> A, @ContentBuilder message: (T) -> M) -> some View '
                'where S : StringProtocol, A : View, M : View')
        row = dict(item(['View', 'alert(_:item:actions:message:)'], 'method', decl, 'some View',
                        ['S', 'Binding<T?>', '(T) -> A', '(T) -> M']), generic=True)
        managed, swift = self.generate(row)
        self.assertIn('Alert(string arg0, OptionalStringBinding arg1, Func<string, View> arg2, Func<string, View> arg3)', managed)
        capture, body = swift.split('VSBBoundContent(state: state)')
        self.assertIn('VSBOptionalStringState.self', capture)
        for index in (2, 3):
            self.assertIn(f'PresentationFactory.Retain(arg{index})', managed)
            self.assertIn(f'factory{index}.build(value)', body)
        self.assertNotIn('vsbBorrow', body)
        for bad in (decl.replace('M : View', 'M : Scene'), decl.replace('T?', 'T'),
                    decl.replace('actions: ', 'actions: @escaping '), decl + ', T : Identifiable'):
            with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
                self.generate(dict(row, declaration=bad))

    def test_presenting_copies_optional_value_into_body(self):
        decl = ('nonisolated func alert<S, A, T>(_ title: S, isPresented: Binding<Bool>, presenting data: T?, '
                '@ContentBuilder actions: (T) -> A) -> some View where S : StringProtocol, A : View')
        row = dict(item(['View', 'alert(_:isPresented:presenting:actions:)'], 'method', decl, 'some View',
                        ['S', 'Binding<Bool>', 'T?', '(T) -> A']), generic=True)
        managed, swift = self.generate(row)
        self.assertIn('Alert(string arg0, BoolBinding arg1, string? arg2, Func<string, View> arg3)', managed)
        capture, body = swift.split('VSBBoundContent(state: state)')
        self.assertIn('VSBBoolState.self', capture)
        self.assertIn('vsbString(a2, n2)', capture)
        self.assertIn('presenting: input2, actions: { value in factory3.build(value) }', body)

    def test_error_constraints_select_different_swift_types(self):
        decl = ('nonisolated func alert<E, A>(error: Binding<E?>, @ContentBuilder actions: () -> A) '
                '-> some View where E : Error, A : View')
        row = dict(item(['View', 'alert(error:actions:)'], 'method', decl, 'some View',
                        ['Binding<E?>', '() -> A']), generic=True)
        for protocol, typ in [('Error', 'VSBDialogError'), ('LocalizedError', 'VSBLocalizedDialogError')]:
            managed, swift = self.generate(dict(row, declaration=decl.replace(': Error', ': ' + protocol)))
            self.assertIn('Alert' + protocol + '(OptionalStringBinding arg0, Func<View> arg1)', managed)
            self.assertIn('vsbErrorBinding(binding, ' + typ + '.self)', swift)
        with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
            self.generate(dict(row, declaration=decl.replace(': Error', ': Equatable')))

    def test_escaping_factory_has_a_native_owner_and_no_pinned_captures(self):
        decl = ('nonisolated func sheet<Content>(isPresented: Binding<Bool>, onDismiss: (() -> Void)? = nil, '
                '@ContentBuilder content: @escaping () -> Content) -> some View where Content : View')
        row = dict(item(['View', 'sheet(isPresented:onDismiss:content:)'], 'method', decl, 'some View',
                        ['Binding<Bool>', '(() -> Void)?', '() -> Content']), generic=True)
        managed, swift = self.generate(row)
        self.assertIn('Sheet(BoolBinding arg0, Action? arg1, Func<View> arg2)', managed)
        self.assertIn('PresentationFactory.Retain(arg2)', managed)
        self.assertNotIn('new ContentFactory(', managed)
        capture, body = swift.split('VSBBoundContent(state: state)')
        self.assertIn('VSBPresentationFactory.self', capture)
        self.assertIn('VSBViewAction.self', capture)
        self.assertIn('VSBBoolState.self', capture)
        self.assertIn('isPresented: binding, onDismiss: input1, content: { factory.build() }', body)
        self.assertNotIn('vsbBorrow', body)
        for bad in (decl.replace('@escaping ', ''), decl.replace('Content : View', 'Content : Scene'),
                    decl.replace('() -> Content', '(Int) -> Content'), decl.replace('Bool', 'String')):
            with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
                self.generate(dict(row, declaration=bad))

    def test_observed_body_keeps_values_only_for_synchronous_builders(self):
        decl = ('nonisolated func alert<S, A>(_ title: S, isPresented: Binding<Bool>, '
                '@ContentBuilder actions: () -> A) -> some View where S : StringProtocol, A : View')
        row = dict(item(['View', 'alert(_:isPresented:actions:)'], 'method', decl, 'some View',
                        ['S', 'Binding<Bool>', '() -> A']), generic=True)
        managed, swift = self.generate(row)
        self.assertIn('Alert(string arg0, BoolBinding arg1, Func<View> arg2)', managed)
        self.assertIn('builder2.Check(data)', managed)
        capture, body = swift.split('VSBBoundContent(state: state)')
        self.assertIn('let input0 = vsbString(a0, n0)', capture)
        self.assertIn('let content2 = vsbBuildView(context2, make2)', capture)
        self.assertIn('isPresented: binding, actions: { content2 }', body)
        self.assertNotIn('context2', body)
        for bad in (decl.replace('StringProtocol', 'Comparable'), decl.replace('actions: ()', 'actions: @escaping ()')):
            with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
                self.generate(dict(row, declaration=bad))


class ContentBuilderTests(unittest.TestCase):
    def test_specialize_only_synchronous_non_escaping_view_factories(self):
        view = item(['AnyView'], 'struct', 'struct AnyView')
        name = 'contextMenu(menuItems:preview:)'
        decl = ('nonisolated func contextMenu<M, P>(@ContentBuilder menuItems: () -> M, '
                '@ContentBuilder preview: () -> P) -> some View where M : View, P : View')
        row = dict(item(['View', name], 'method', decl, 'some View', ['() -> M', '() -> P']), generic=True)

        def generate(modifier):
            emitter = Emitter('Bridge', set())
            emitter.module('SwiftUI', [view, modifier], {'AnyView': []}, {'AnyView': {'View': [name]}})
            return emitter

        emitter = generate(row)
        managed = '\n'.join(emitter.managed)
        native = '\n'.join(emitter.swift)
        self.assertIn('ContextMenu(Func<View> arg0, Func<View> arg1)', managed)
        for index in (0, 1):
            self.assertIn(f'using var builder{index} = new ContentFactory(arg{index})', managed)
            self.assertIn(f'builder{index}.Check(data)', managed)
            self.assertIn(f'vsbBuildView(context{index}, make{index})', native)
        for bad in [decl.replace('P : View', 'P : ToolbarContent'),
                    decl.replace('P : View', 'P : View, P : Equatable'),
                    decl.replace('preview: ()', 'preview: @escaping ()'),
                    decl.replace('preview: ()', 'preview: (Bool)'),
                    decl.replace(') -> some', ') async -> some'),
                    decl.replace('@ContentBuilder ', '', 1)]:
            with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
                generate(dict(row, declaration=bad))


class ViewActionTests(unittest.TestCase):
    def test_value_payloads_require_closed_known_types_and_synchronous_actions(self):
        from emit import discover_types
        rows = [item(['AnyView'], 'struct', 'struct AnyView'),
                item(['Phase'], 'enum', 'enum Phase'), item(['Event'], 'struct', 'struct Event')]
        for selector, action in [('start', '@MainActor (Event) -> Void'), ('change', '(Phase, Phase, Event) -> Void'),
                                 ('missing', '(Unknown) -> Void'), ('asyncEvent', '(Event) async -> Void'),
                                 ('many', '(Phase, Phase, Phase, Event) -> Void'), ('edit', '(inout Event) -> Void'),
                                 ('answer', '(Event) -> Bool'), ('optional', '(Event?) -> Void')]:
            rows.append(item(['View', selector + '(_:)'], 'method',
                             f'func {selector}(_ receive: @escaping {action}) -> some View', 'some View', [action]))
        modifiers = {'View': 'AnyView'}
        selection = discover_types(rows, dict(types=['AnyView'], modifiers=modifiers, typeDiscovery='referenced'))
        self.assertEqual(selection, ['AnyView', 'Event', 'Phase'])
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', rows, selection, modifiers=modifiers)
        self.assertEqual({r['name'] for r in emitter.report if r['status'] == 'swift-wrapper'},
                         {'View.start(_:)', 'View.change(_:)'})
        managed = '\n'.join(emitter.managed)
        self.assertIn('Action<Phase, Phase, Event>', managed)
        self.assertIn('using var item2 = new Event(items[2]); arg0(item0, item1, item2);', managed)
        swift = '\n'.join(emitter.swift)
        self.assertIn('handler.forward(vsbRetain(arg0), vsbRetain(arg1), vsbRetain(arg2))', swift)
        self.assertIn('[handler = vsbBorrow(a0, VSBViewAction.self).value]', swift)

    def test_scroll_geometry_uses_an_identity_transform_only_for_the_audited_overload(self):
        decl = ('nonisolated func onScrollGeometryChange<T>(for type: T.Type, of transform: '
                '@escaping (ScrollGeometry) -> T, action: @escaping (T, T) -> Void) -> some View where T : Equatable')
        method = dict(item(['View', 'onScrollGeometryChange(for:of:action:)'], 'method', decl,
                           'some View', ['T.Type', '(ScrollGeometry) -> T', '(T, T) -> Void']), generic=True)
        for signature in (decl, decl.replace('Equatable', 'Hashable')):
            emitter = Emitter('Bridge', set())
            rows = [item(['AnyView'], 'struct', 'struct AnyView'), item(['ScrollGeometry'], 'struct', 'struct ScrollGeometry'),
                    dict(method, declaration=signature)]
            emitter.module('SwiftUI', rows, ['AnyView', 'ScrollGeometry'], modifiers={'View': 'AnyView'})
            self.assertEqual('for: ScrollGeometry.self, of: { $0 }, action:' in '\n'.join(emitter.swift),
                             signature == decl)

    def test_hover_owns_the_listener_outside_the_opened_coordinate_space(self):
        owner = dict(item(['LocalCoordinateSpace'], 'struct', 'struct LocalCoordinateSpace'),
                     ui_protocols=['CoordinateSpaceProtocol'])
        hover = item(['View', 'onContinuousHover(coordinateSpace:perform:)'], 'method',
                     'nonisolated func onContinuousHover(coordinateSpace: some CoordinateSpaceProtocol = .local, '
                     'perform action: @escaping (HoverPhase) -> Void) -> some View', 'some View',
                     ['some CoordinateSpaceProtocol', '(HoverPhase) -> Void'])
        rows = [owner, item(['CoordinateSpaceProtocol'], 'protocol', 'protocol CoordinateSpaceProtocol'),
                item(['AnyView'], 'struct', 'struct AnyView'), item(['HoverPhase'], 'enum', 'enum HoverPhase'),
                dict(hover, generic=True)]
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', rows, ['AnyView', 'LocalCoordinateSpace', 'HoverPhase'],
                       modifiers={'View': 'AnyView'}, view_protocols=['CoordinateSpaceProtocol'])
        call, = [s for s in emitter.swift if 'onContinuousHover' in s]
        self.assertIn('let handler = vsbBorrow(a1, VSBViewAction.self).value; func apply', call)
        self.assertIn('VSBActionLifetime(handler: handler, content:', call)
        self.assertIn('[weak handler] (arg0: SwiftUI.HoverPhase) in handler?.forward(vsbRetain(arg0))', call)
        self.assertIn('apply(vsbCoordinateSpaceProtocol(a0))', call)

    def test_recenter_listener_does_not_own_the_delegate_after_view_dismissal(self):
        rows = [item(['AnyView'], 'struct', 'struct AnyView'),
                item(['WorldRecenterPhase'], 'enum', 'enum WorldRecenterPhase'),
                item(['View', 'onWorldRecenter(action:)'], 'method',
                     'func onWorldRecenter(action: @escaping @MainActor (WorldRecenterPhase) -> Void) -> some View',
                     'some View', ['@MainActor (WorldRecenterPhase) -> Void'])]
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', rows, ['AnyView', 'WorldRecenterPhase'], modifiers={'View': 'AnyView'})
        swift = '\n'.join(emitter.swift)
        self.assertIn('VSBActionLifetime(handler: handler, content:', swift)
        self.assertIn('[weak handler]', swift)
        # Optional chaining avoids leaking a retained box for a late event.
        self.assertIn('handler?.forward(vsbRetain(arg0))', swift)

    def test_optional_press_state_and_perform_are_independent(self):
        selector = 'press(perform:changed:)'
        row = item(['View', selector], 'method', 'func press(perform: () -> Void, changed: ((Bool) -> Void)?) -> some View',
                   'some View', ['() -> Void', '((Bool) -> Void)?'])
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', [item(['AnyView'], 'struct', 'struct AnyView'), row], ['AnyView'],
                       modifiers={'View': 'AnyView'})
        code = '\n'.join(emitter.swift)
        self.assertIn('a1.map { vsbBorrow($0, VSBViewAction.self).value.changed }', code)
        self.assertIn('vsbBorrow(a0, VSBViewAction.self).value.perform', code)
        self.assertIn('Press(Action arg0, Action<bool>? arg1)', '\n'.join(emitter.managed))

    def test_only_supported_escaping_handlers_on_anyview(self):
        methods = [('onAppear(perform:)', '(() -> Void)?'), ('onHover(perform:)', '(Bool) -> Void'),
                   ('onWorldRecenter(action:)', '@MainActor () -> Void'),
                   ('refreshable(action:)', '@Sendable () async -> Void')]
        rows = [item(['AnyView'], 'struct', 'struct AnyView')]
        for selector, argument in methods:
            rows.append(item(['View', selector], 'method', f'func {selector} {argument} -> some View',
                             'some View', [argument]))
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', rows, {'AnyView': []},
                       {'AnyView': {'View': [name for name, _ in methods[:3]]}})
        managed = '\n'.join(emitter.managed)
        swift = '\n'.join(emitter.swift)
        self.assertIn('OnAppear(Action? arg0)', managed)
        self.assertIn('OnHover(Action<bool> arg0)', managed)
        self.assertIn('OnWorldRecenter(Action arg0)', managed)
        self.assertEqual(3, managed.count('using var action0 = ViewAction.Retain(arg0)'))
        self.assertEqual(2, managed.count('ArgumentNullException.ThrowIfNull(arg0)'))
        self.assertIn('a0.map { vsbBorrow($0, VSBViewAction.self).value.perform }', swift)
        self.assertIn('vsbBorrow(a0, VSBViewAction.self).value.changed', swift)
        with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
            Emitter('Bridge', set()).module('SwiftUI', rows, {'AnyView': []},
                                           {'AnyView': {'View': ['refreshable(action:)']}})


class MetalEnumTests(unittest.TestCase):
    def test_pixel_formats_are_copied_as_blittable_values(self):
        emitter = Emitter('Bridge', set())
        rows = [item(['Options'], 'struct', 'struct Options'),
                item(['Options', 'formats'], 'property', 'var formats: [MTLPixelFormat] { get }', '[MTLPixelFormat]'),
                item(['Options', 'supported(_:)'], 'method', 'func supported(_ flags: UInt32) -> [MTLPixelFormat]',
                     '[MTLPixelFormat]', ['UInt32'])]
        emitter.module('CompositorServices', rows, ['Options'])
        cs, swift = '\n'.join(emitter.managed), '\n'.join(emitter.swift)
        self.assertIn('global::Metal.MTLPixelFormat[] Formats', cs)
        self.assertIn('global::Metal.MTLPixelFormat[] Supported(uint', cs)
        self.assertEqual(cs.count('SwiftHandle.ReadValues<global::Metal.MTLPixelFormat>(data)'), 2)
        self.assertEqual(swift.count('.map { UInt64($0.rawValue) }'), 2)
        unrelated = Emitter('Bridge', set())
        unrelated.module('App', rows)
        self.assertFalse(any('global::Metal.MTLPixelFormat[]' in s for s in unrelated.managed))

    def test_texture_usage_is_a_mask_and_pixel_format_is_checked(self):
        emitter = Emitter('Bridge', set())
        rows = [item(['Options'], 'struct', 'struct Options')]
        for name, typ in [('usage', 'MTLTextureUsage'), ('format', 'MTLPixelFormat')]:
            rows.append(item(['Options', name], 'property', f'var {name}: {typ} {{ get set }}', typ))
        emitter.module('CompositorServices', rows, ['Options'])
        cs, native = '\n'.join(emitter.managed), '\n'.join(emitter.swift)
        self.assertIn('global::Metal.MTLTextureUsage Usage', cs)
        self.assertIn('global::Metal.MTLPixelFormat Format', cs)
        self.assertEqual(cs.count('global::System.Enum.IsDefined(value)'), 1)
        self.assertIn('Metal.MTLPixelFormat(rawValue: UInt(a0))!', native)
        self.assertIn('Metal.MTLTextureUsage(rawValue: UInt(a0))', native)
        self.assertNotIn('Metal.MTLTextureUsage(rawValue: UInt(a0))!', native)


class DurationTests(unittest.TestCase):
    def test_split_input_and_optional_output_use_no_box(self):
        emitter = Emitter('Bridge', set())
        rows = [item(['Clock'], 'struct', 'struct Clock'),
                item(['Clock', 'offset(_:)'], 'method', 'func offset(_ x: Duration) -> Duration?',
                     'Duration?', ['Duration']),
                item(['Clock', 'pause(_:)'], 'method', 'func pause(_ x: Duration?) async throws', '()', ['Duration?'])]
        for module in ('CompositorServices', 'RealityKit'):
            emitter.module(module, rows, ['Clock'])
        cs, swift = '\n'.join(emitter.managed), '\n'.join(emitter.swift)
        self.assertEqual(cs.count('record struct SwiftDuration'), 1)
        self.assertEqual(swift.count('private func vsbDurationParts('), 1)
        self.assertIn('SwiftDuration? Offset(global::SwiftBindings.SwiftDuration arg0)', cs)
        self.assertIn('arg0.Seconds, arg0.Attoseconds, out var seconds, out var attos', cs)
        self.assertIn('if (data == 0) return null;', cs)
        self.assertIn('if (data != 1) throw new OverflowException', cs)
        self.assertIn('arg0.HasValue ? (byte)1 : (byte)0', cs)
        self.assertIn('present0 == 0 ? nil : Swift.Duration(secondsComponent: seconds0, attosecondsComponent: attos0)', swift)
        self.assertNotIn('vsbBorrow(a0, Swift.Duration.self)', swift)
        other = Emitter('Bridge', set())
        other.module('App', rows)
        self.assertFalse(any('SwiftDuration' in part for part in other.managed))

    def test_layer_state_name_is_consistent_for_optional_results(self):
        from emit import managed_name
        self.assertEqual(managed_name('LayerRenderer.State?'), managed_name('LayerRenderer.State') + '?')
        self.assertNotEqual(managed_name('LayerRenderer.State'), 'LayerRendererState')


class HasherTests(unittest.TestCase):
    def test_newtype_hash_requires_exact_concrete_receiver_and_inherits_its_floor(self):
        owner = dict(item(['Quality'], 'struct', 'struct Quality', minimum='26.0.0'), id='c:@T@sample')
        prefix = 's:s20_SwiftNewtypeWrapperPsSHRzSH8RawValueSYRpzrlE04hashE0Sivp::SYNTHESIZED::'
        for receiver in (owner['id'], 'c:@T@other'):
            row = dict(item(['Quality', 'hashValue'], 'property', 'var hashValue: Int { get }', 'Int'),
                       id=prefix + receiver, generic=True)
            emitter = Emitter('Bridge', set())
            emitter.module('CompositorServices', [owner, row], ['Quality'])
            if receiver == owner['id']:
                self.assertEqual([w[2] for w in emitter.wrappers.values()], ['26.0.0'])
            else:
                self.assertEqual(emitter.report[-1]['status'], 'generic')

    def test_shared_hasher_only_for_selected_hashable_requirements(self):
        emitter = Emitter('Bridge', set())
        for name in ('Shapes', 'Colors'):
            emitter.module(name, [
                item(['Value'], 'struct', 'struct Value'),
                item(['Value', 'hash(into:)'], 'method', 'nonisolated func hash(into h: inout Hasher)',
                     '()', ['Hasher'], minimum='2.0.0')
            ], {'Value': ['hash(into:)']})
        swift = '\n'.join(emitter.swift)
        managed = '\n'.join(emitter.managed)
        self.assertEqual(swift.count('.`hash`(into: &vsbBorrow(a0, Swift.Hasher.self).value)'), 2)
        self.assertEqual(managed.count('public sealed class SwiftHasher'), 1)
        self.assertEqual(managed.count('lock (hasher.Handle)'), 2)
        self.assertEqual(managed.count('void HashInto(global::SwiftBindings.SwiftHasher hasher)'), 2)
        self.assertEqual([wrapper[2] for wrapper in emitter.wrappers.values()], ['2.0.0', '2.0.0'])

    def test_unrelated_inout_and_application_modules_stay_unprojected(self):
        rows = [item(['Value'], 'struct', 'struct Value'),
                item(['Value', 'hash(into:)'], 'method', 'func hash(into h: inout Hasher)', '()', ['Hasher']),
                item(['Value', 'update(into:)'], 'method', 'func update(into h: inout Hasher)', '()', ['Hasher'])]
        with self.assertRaisesRegex(ValueError, 'unsupported selectors'):
            Emitter('Bridge', set()).module('Example', rows, {'Value': ['update(into:)']})
        emitter = Emitter('Bridge', set())
        emitter.module('App', rows)
        self.assertNotIn('SwiftHasher', '\n'.join(emitter.managed))


class TupleTests(unittest.TestCase):
    def test_single_read_and_independent_nullable_handles(self):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Thing'], 'struct', 'struct Thing'), item(['Part'], 'class', 'class Part'),
            item(['Thing', 'pair'], 'property', 'var pair: (left: Part?, right: Part?) { get }',
                 '(left: Part?, right: Part?)'),
        ])
        code = '\n'.join(emitter.swift)
        self.assertEqual(code.count('value.`pair`'), 1)
        managed = '\n'.join(emitter.managed)
        self.assertIn('public (Part? Left, Part? Right) Pair', managed)
        for i in range(2):
            self.assertIn(f'field{i}.pointee = parts.{i}.map {{ vsbRetain($0) }}', code)
            self.assertIn(f'part{i} == 0 ? null : new Part(part{i})', managed)

    def test_optional_scalars_do_not_use_a_sentinel_value(self):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Thing'], 'struct', 'struct Thing'),
            item(['Thing', 'pair'], 'property', 'var pair: (Float, Bool)? { get set }', '(Float, Bool)?'),
        ])
        code = '\n'.join(emitter.swift)
        self.assertIn('guard let parts = ', code)
        self.assertIn('present == 0 ? nil : (field0, field1 != 0)', code)
        self.assertIn('data == 0 ? null : (part0, part1 != 0)', '\n'.join(emitter.managed))

    def test_unsupported_shapes_stay_in_the_gap_report(self):
        for result in ['(Part, Part)?', '(Bool, (Float, Float))', '(item2: Bool, x: Float)',
                       '(x: Float, x: Float)', '(a: Float, b: () -> Bool)', '(Bool, Unknown)']:
            with self.subTest(result=result):
                emitter = Emitter('Bridge', set())
                emitter.module('Example', [
                    item(['Thing'], 'struct', 'struct Thing'), item(['Part'], 'class', 'class Part'),
                    item(['Thing', 'bad'], 'property', 'var bad: ' + result + ' { get }', result),
                ])
                self.assertEqual(emitter.report[-1]['status'], 'unsupported-result')


class DiscoveryTests(unittest.TestCase):
    def test_spatial_values_need_a_selected_platform_owner(self):
        from emit import spatial_references
        method = item(['View', 'resize(_:)'], 'method', 'func resize(_ size: Size3D?) -> some View',
                      'some View', ['Size3D?'])
        spatial = {'Size3D': '2.0.0'}
        self.assertNotIn('spatial_types', spatial_references(method, {}, {}))
        self.assertNotIn('spatial_types', spatial_references(method, spatial, {'Size3D': 'local'}))
        selected = spatial_references(method, spatial, {})
        self.assertEqual(selected['spatial_types'], {'Size3D?'})
        self.assertEqual(selected['requires'], '2.0.0')
        later = spatial_references(dict(method, requires='3.1.0'), spatial, {})
        self.assertEqual(later['requires'], '3.1.0')
        getter = item(['Shape', 'size'], 'property', 'var size: Size3D? { get }', 'Size3D?')
        self.assertTrue(spatial_references(getter, spatial, {})['spatial_result'])

    def test_spatial_generic_constructors_require_a_single_binary_floating_point_type(self):
        from emit import lower_binary_float
        decl = 'init<T>(x: T, y: T, z: T) where T : BinaryFloatingPoint'
        method = dict(item(['Point3D', 'init(x:y:z:)'], 'init', decl, args=['T', 'T', 'T']), generic=True)
        self.assertEqual(lower_binary_float(method, 'Point3D')['parameters'], ['Float'] * 3)
        self.assertEqual(lower_binary_float(method, 'Point3DFloat')['parameters'], ['Double'] * 3)
        self.assertTrue(lower_binary_float(method, 'Unknown')['generic'])
        self.assertTrue(lower_binary_float(dict(method, declaration=decl.replace('Binary', '')), 'Point3D')['generic'])
        self.assertTrue(lower_binary_float(dict(method, parameters=['T', 'T', 'Float']), 'Point3D')['generic'])

    def test_size_change_requires_the_sdk_transform_and_sendable_constraint(self):
        from emit import lower_geometry_change
        decl = ('@preconcurrency nonisolated func onGeometryChange<T>(for type: T.Type, '
                'of transform: @escaping @Sendable (GeometryProxy) -> T, '
                'action: @escaping (T, T) -> Void) -> some View where T : Equatable, T : Sendable')
        row = dict(item(['View', 'onGeometryChange(for:of:action:)'], 'method', decl, 'some View',
                        ['T.Type', '@Sendable (GeometryProxy) -> T', '(T, T) -> Void']), generic=True)
        self.assertEqual(lower_geometry_change(row)['parameters'], ['SizeTransition'])
        for old, new in [('@Sendable ', ''), ('@escaping ', ''), ('T : Sendable', 'T : Hashable')]:
            self.assertTrue(lower_geometry_change(dict(row, declaration=decl.replace(old, new)))['generic'])
        self.assertTrue(lower_geometry_change(dict(row, parameters=row['parameters'][:-1]))['generic'])
        self.assertTrue(lower_geometry_change(dict(row, name='Widget.onGeometryChange(for:of:action:)'))['generic'])

    def test_mirror_imports_are_shared_and_not_injected_into_app_modules(self):
        rows = [item(['Value'], 'struct', 'struct Value'),
                item(['Value', 'customMirror'], 'property', 'var customMirror: Mirror { get }', 'Mirror')]
        emitter = Emitter('Bridge', set())
        emitter.module('Example', rows)
        self.assertNotIn('vsbmirrorchild', '\n'.join(emitter.swift))
        for module in ('SwiftUI', 'Spatial'):
            emitter.module(module, rows, ['Value'])
        self.assertEqual('\n'.join(emitter.swift).count('public func vsbmirrorchild('), 1)
        managed = '\n'.join(emitter.managed)
        self.assertEqual(managed.count('public sealed class SwiftMirror :'), 1)
        self.assertEqual(managed.count('public global::SwiftBindings.SwiftMirror CustomMirror'), 2)
        other = Emitter('Bridge', set())
        other.module('Spatial', [rows[0], dict(rows[1], declaration='var customMirror: Mirror { get set }')], ['Value'])
        self.assertNotIn('vsbmirrorchild', '\n'.join(other.swift))

    def test_rotor_models_require_identifiable_or_explicit_key_paths(self):
        from emit import lower_rotor, labels
        method = dict(item(['View', 'accessibilityRotor(_:entries:entryID:entryLabel:)'], 'method',
                           'nonisolated func accessibilityRotor<L, EntryModel, ID>(_ rotorLabel: L, '
                           'entries: [EntryModel], entryID: KeyPath<EntryModel, ID>, '
                           'entryLabel: KeyPath<EntryModel, String>) -> some View where L : StringProtocol, ID : Hashable',
                           'some View', ['L', '[EntryModel]', 'KeyPath<EntryModel, ID>', 'KeyPath<EntryModel, String>']),
                      generic=True)
        result = lower_rotor(method)
        self.assertEqual(result['rotor'], 'AccessibilityRotorById')
        self.assertEqual(result['parameters'], ['String', 'RotorModels'])
        self.assertEqual(labels(result), ['_', 'entries'])
        bad = method['declaration'].replace('ID : Hashable', 'ID : Identifiable')
        self.assertTrue(lower_rotor(dict(method, declaration=bad))['generic'])
        self.assertTrue(lower_rotor(dict(method, parameters=method['parameters'][:-1]))['generic'])

    def test_rotor_builder_requires_escaping_accessibility_content(self):
        from emit import lower_rotor
        method = dict(item(['View', 'accessibilityRotor(_:entries:)'], 'method',
                           'nonisolated func accessibilityRotor<Content>(_ label: Text, '
                           '@ContentBuilder entries: @escaping () -> Content) -> some View '
                           'where Content : AccessibilityRotorContent', 'some View', ['Text', '() -> Content']),
                      generic=True)
        self.assertEqual(lower_rotor(method)['rotor'], 'AccessibilityRotorContent')
        for before, after in [('@escaping ', ''), ('AccessibilityRotorContent', 'View')]:
            bad = method['declaration'].replace(before, after)
            self.assertTrue(lower_rotor(dict(method, declaration=bad))['generic'])

    def test_only_single_use_shape_style_parameters_are_erased(self):
        from emit import lower_styles
        method = dict(item(['View', 'foregroundStyle(_:_:)'], 'method',
                           'nonisolated func foregroundStyle<S1, S2>(_ primary: S1, _ secondary: S2) '
                           '-> some View where S1 : ShapeStyle, S2 : ShapeStyle',
                           'some View', ['S1', 'S2']), generic=True)
        result = lower_styles(method)
        self.assertEqual(result['parameters'], ['AnyShapeStyle', 'AnyShapeStyle'])
        self.assertFalse(result['generic'])
        bad = method['declaration'].replace('S2 : ShapeStyle', 'S2 : View')
        self.assertTrue(lower_styles(dict(method, declaration=bad))['generic'])
        self.assertTrue(lower_styles(dict(method, parameters=['S1', 'S1']))['generic'])

    def test_unrelated_modifier_references_cannot_prove_a_color_tint_call(self):
        from constructor_audit import check_calls
        color = '$s7SwiftUI4ViewPAAE4tintyQrAA5ColorVSgF'
        generic = '$s7SwiftUI4ViewPAAE4tintyQrqd__SgAA10ShapeStyleRd__lF'
        row = dict(module='SwiftUI', name='View.tint(_:)', status='swift-wrapper',
                   id='s:' + color[2:], imports={'call': {'entryPoint': '$sTint'}})

        def body(entry, target):
            return (f'sil [ossa] @{entry} : $@convention(thin) () -> () {{\n'
                    f'  %1 = function_ref @{target} : $@convention(method) () -> ()\n'
                    f"}} // end sil function '{entry}'\n")

        sil = body('$sTint', '$sTintClosure') + body('$sTintClosure', color)
        proof = check_calls(sil, {'$sTint'}, [row])
        self.assertEqual(proof['SwiftUI:' + row['id']]['swiftModifier'], color)
        with self.assertRaisesRegex(ValueError, 'modifier overload mismatch'):
            check_calls(body('$sTint', generic) + body('$sTintUnreachable', color), {'$sTint'}, [row])

    def test_async_vectors_are_copied_before_returning_to_dotnet(self):
        row = item(['path(from:to:)'], 'func',
                   'func path(from a: SIMD3<Float>, to b: SIMD3<Float>) async -> Bool',
                   'Bool', ['SIMD3<Float>', 'SIMD3<Float>'])
        emitter = Emitter('TestBridge', set())
        emitter.module('Sample', [row])
        before, after = ''.join(emitter.swift).rsplit('Task {', 1)
        self.assertIn('let lanes0 = SIMD3<Float>(a0[0], a0[1], a0[2])', before)
        self.assertIn('let lanes1 = SIMD3<Float>(a1[0], a1[1], a1[2])', before)
        self.assertIn('from: lanes0, to: lanes1', after)
        self.assertNotIn('a0[', after)
        self.assertNotIn('a1[', after)

    def test_reality_async_image_array_captures_values(self):
        from emit import qualify_platform_types
        owner = item(['Texture'], 'class', 'class Texture')
        row = item(['Texture', 'replace(slices:)'], 'method',
                   'func replace(slices: [CGImage]) async throws', args=['[CGImage]'])
        emitter = Emitter('TestBridge', set())
        emitter.module('RealityKit', [owner, row], ['Texture'])
        before, after = ''.join(emitter.swift).rsplit('Task {', 1)
        self.assertIn('let images0 = vsbBorrow(a0, [AnyObject].self)', before)
        self.assertIn('slices: images0', after)
        self.assertNotIn('vsbBorrow(', after)
        self.assertIn('SwiftFoundation.BorrowImage(image)', ''.join(emitter.managed))
        for other in ('SwiftUI', 'ARKit'):
            self.assertEqual(qualify_platform_types(row, other)['parameters'], ['[CGImage]'])
        source = qualify_platform_types(dict(row, parameters=['CGImageSource']), 'RealityKit')
        self.assertEqual(['ImageIO.CGImageSource'], source['parameters'])
        result = qualify_platform_types(dict(row, result='CGImage'), 'RealityKit')
        self.assertEqual('CGImage', result['result'])

    def test_async_scalar_and_simd_arrays_are_copied_before_swift_task(self):
        from emit import cs_type, value_array, write_array
        self.assertEqual(cs_type('[UInt16]'), 'ushort[]')
        self.assertEqual(cs_type('[CGFloat]'), 'double[]')
        for bad in ('[[UInt16]]', '[UInt16?]', '[CGFloat]?', '[Bool]', '[SIMD3<Float>?]'):
            self.assertIsNone(value_array(bad))
        self.assertIn('MemoryLayout<UInt16>.stride', write_array('UInt16', 'indices'))
        row = item(['sample(_:indices:)'], 'func',
                   'func sample(_ points: [SIMD3<Float>], indices: [UInt16]) async -> [Double]',
                   '[Double]', ['[SIMD3<Float>]', '[UInt16]'])
        emitter = Emitter('TestBridge', set())
        emitter.module('Sample', [row])
        before, after = ''.join(emitter.swift).rsplit('Task {', 1)
        self.assertIn('let input0 = (0..<n0).map', before)
        self.assertIn('let input1 = Array(UnsafeBufferPointer(start: a1, count: n1))', before)
        self.assertIn('input0, indices: input1', after)
        self.assertIn('vsbCopyValues(result, MemoryLayout<Double>.stride)', after)
        self.assertIn('SwiftHandle.ReadValues<double>(data)', ''.join(emitter.managed))

    def test_string_keyed_map_shapes_and_ownership(self):
        from emit import map_value, boxed, cs_type
        self.assertEqual(map_value('[String : String]'), 'String')
        self.assertTrue(boxed('[String: Entity.Config]?', {'Entity.Config'}))
        self.assertTrue(boxed('[String: String]', set()))
        self.assertTrue(cs_type('[String : Entity.Config]?').endswith('IReadOnlyDictionary<string, EntityConfig>?'))
        for typ in ('[Int: String]', '[String: Int]', '[String: Missing]', '[String: Entity.Config?]',
                    '[String: [Entity.Config]]', '[String: any Component]', '[String: (Int, Int)]'):
            self.assertFalse(boxed(typ, {'Entity.Config'}))
        typ = '[String : String]?'
        row = item(['lookup(_:)'], 'func', 'func lookup(_ values: [String : String]?) async -> [String : String]?',
                   typ, [typ])
        emitter = Emitter('SampleBridge', set())
        emitter.module('Sample', [row])
        swift = ''.join(emitter.swift)
        cs = ''.join(emitter.managed)
        self.assertIn('let map0 = a0.map { vsbUnpackMap($0, String.self) }', swift)
        self.assertLess(swift.index('let map0 ='), swift.rindex('Task {'))
        self.assertIn('vsbPackMap', swift[swift.rindex('Task {'):])
        self.assertIn('SwiftHandle.UnpackMap<string>(data)', cs)
        self.assertIn('using var map0 = arg0 == null ? null : SwiftHandle.PackMap(arg0)', cs)

    def test_optional_numeric_values_use_presence_bytes_and_unpadded_lanes(self):
        import numerics
        for t, (_, count) in numerics.TYPES.items():
            with self.subTest(t=t):
                emitter = Emitter('Bridge', set())
                emitter.module('Example', [
                    item(['Sample'], 'struct', 'struct Sample'),
                    item(['Sample', 'value'], 'property', f'var value: {t}? {{ get set }}', t + '?'),
                ])
                code = '\n'.join(emitter.swift)
                managed = '\n'.join(emitter.managed)
                self.assertEqual({'get', 'set'}, set(emitter.report[-1]['imports']))
                self.assertIn('guard let payload = ', code)
                self.assertIn('else { return 0 }', code)
                self.assertIn('has0 != 0 ?', code)
                self.assertIn(f'UnsafeMutablePointer<{numerics.scalar(t)}>', code)
                self.assertIn(f'output[{count - 1}]', code)
                self.assertNotIn(f'output[{count}]', code)
                self.assertIn(f'{numerics.managed(t)}? Value', managed)
                self.assertIn('value.GetValueOrDefault()', managed)
                self.assertIn('value.HasValue ? (byte)1 : (byte)0, in lanes0', managed)
                self.assertIn('return data == 0 ? null : lanes;', managed)

    def test_optional_geometry_qualifies_platform_types_and_leaves_arrays_pending(self):
        from emit import qualify_platform_types
        row = item(['Sample', 'frame(_:)'], 'method', 'func frame(_ p: CGPoint?) -> CGRect?',
                   'CGRect?', ['CGPoint?'])
        qualified = qualify_platform_types(row, 'SwiftUI')
        self.assertEqual('CoreGraphics.CGRect?', qualified['result'])
        self.assertEqual(['CoreGraphics.CGPoint?'], qualified['parameters'])
        for unsupported in ('[SIMD3<Float>?]', '[simd_float4x4]?', 'simd_quatf??'):
            emitter = Emitter('Bridge', set())
            emitter.module('Example', [
                item(['Sample'], 'struct', 'struct Sample'),
                item(['Sample', 'value'], 'property', f'var value: {unsupported} {{ get }}', unsupported),
            ])
            self.assertEqual('unsupported-result', emitter.report[-1]['status'])

    def test_geometry_and_array_conversion_preserve_components(self):
        import numerics
        from emit import value_array, write_array
        rect = numerics.write('CoreGraphics.CGRect', 'frame')
        self.assertIn('output[0] = value.origin.x', rect)
        self.assertIn('output[3] = value.size.height', rect)
        self.assertEqual(numerics.read('CoreGraphics.CGSize', 'p'),
                         'CoreGraphics.CGSize(width: p[0], height: p[1])')
        self.assertIn('vsbCopyValues(points, 12)', write_array('SIMD3<Float>', 'points'))
        self.assertEqual(value_array('[simd_float4x4]'), 'simd_float4x4')
        self.assertEqual(value_array('[UUID]'), 'UUID')
        for unsupported in ('[[UUID]]', '[UUID?]', '[UUID]?', '[Unknown]'):
            self.assertIsNone(value_array(unsupported))

    def test_file_modifiers_keep_typed_results_and_reject_unverified_collections(self):
        owner = item(['AnyView'], 'struct', 'struct AnyView')
        result = '(Result<[URL], any Error>) -> Void'
        mover = dict(item(['View', 'fileMover(isPresented:files:onCompletion:onCancellation:)'], 'method',
                          'nonisolated func fileMover<C>(isPresented: Binding<Bool>, files: C, '
                          f'onCompletion: @escaping {result}, onCancellation: @escaping () -> Void) '
                          '-> some View where C : Collection, C.Element == URL', 'some View',
                          ['Binding<Bool>', 'C', result, '() -> Void']), generic=True)
        importer = item(['View', 'fileImporter(isPresented:allowedContentTypes:onCompletion:)'], 'method',
                        'nonisolated func fileImporter(isPresented: Binding<Bool>, allowedContentTypes: [UTType], '
                        'onCompletion: @escaping (Result<URL, any Error>) -> Void) -> some View', 'some View',
                        ['Binding<Bool>', '[UTType]', '(Result<URL, any Error>) -> Void'])
        links = item(['View', 'onOpenURL(perform:)'], 'method',
                     'nonisolated func onOpenURL(perform action: @escaping (URL) -> ()) -> some View',
                     'some View', ['(URL) -> ()'])
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', [owner, links, mover, importer], ['AnyView'], modifiers={'View': 'AnyView'})
        swift, managed = '\n'.join(emitter.swift), '\n'.join(emitter.managed)
        self.assertIn('Action<SwiftFoundationUrl> arg0', managed)
        self.assertIn('Action<SwiftFoundationUrl[]?, global::Foundation.NSError?> arg2, Action arg3', managed)
        self.assertIn('Action<SwiftFoundationUrl?, global::Foundation.NSError?> arg2', managed)
        self.assertIn('global::SwiftBindings.UniformTypeIdentifiers.UTType[]', managed)
        self.assertIn('SwiftFoundation.Borrow(item)', managed)
        self.assertIn('value.fileResults', swift)
        self.assertIn('value.fileResult;', swift)
        self.assertIn('value.openURL', swift)
        self.assertIn('value.perform', swift)
        self.assertIn('as! Foundation.NSURL', swift)
        self.assertIn('vsbUnpackArray(a1, UniformTypeIdentifiers.UTType.self)', swift)
        self.assertNotIn('SwiftUI.UTType.self', swift)
        for invalid in (dict(mover, declaration=mover['declaration'].replace('C.Element == URL', 'C.Element == Data')),
                        dict(importer, parameters=['Binding<Bool>', '[UTType]', result]),
                        dict(links, declaration=links['declaration'].replace('@escaping ', ''))):
            bad = Emitter('Bridge', set())
            bad.module('SwiftUI', [owner, invalid], ['AnyView'], modifiers={'View': 'AnyView'})
            self.assertNotIn('managed', bad.report[0])

    def test_foundation_objects_are_retained_once_and_captured_before_suspension(self):
        owner = item(['Source'], 'struct', 'struct Source')
        rows = [owner,
                item(['Source', 'url'], 'property', 'var url: URL? { get }', 'URL?'),
                item(['Source', 'bundle'], 'property', 'var bundle: Bundle { get }', 'Bundle'),
                item(['Source', 'load(_:in:named:)'], 'method',
                     'func load(_ url: URL, in bundle: Bundle?, named name: String?) async throws -> Data?',
                     'Data?', ['URL', 'Bundle?', 'String?'])]
        emitter = Emitter('Bridge', set())
        emitter.module('Example', rows, ['Source'])
        swift, managed = '\n'.join(emitter.swift), '\n'.join(emitter.managed)
        self.assertEqual(sum('Unmanaged.passRetained' in line and ' as Foundation.' in line
                             for line in swift.splitlines()), 3)
        for suffix in ('Url', 'Bundle', 'Data'):
            self.assertIn('SwiftFoundation.Adopt' + suffix + '(data)', managed)
        self.assertIn('SwiftFoundationUrl?', managed)
        self.assertIn('global::Foundation.NSBundle?', managed)
        self.assertIn('Task<global::Foundation.NSData?>', managed)
        self.assertIn('(result).map { Unmanaged.passRetained($0 as Foundation.NSData)', swift)
        before, after = swift.split('Task {')
        self.assertIn('let object0 = Unmanaged<Foundation.NSURL>', before)
        self.assertIn('let object1 = a1.map { Unmanaged<Foundation.Bundle>', before)
        self.assertIn('let text2 = n2 < 0 ? nil', before)
        self.assertIn('try await receiver.`load`(object0, in: object1, named: text2)', after)
        self.assertNotIn('fromOpaque', after)

    def test_app_types_do_not_borrow_internal_platform_handles(self):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['URL'], 'struct', 'struct URL'),
            item(['URL', 'link'], 'property', 'var link: URL { get }', 'URL'),
            item(['URL', 'external'], 'property', 'var external: Foundation.URL { get }', 'Foundation.URL'),
            item(['URL', 'load(_:)'], 'method', 'func load(_ data: Foundation.Data)', args=['Foundation.Data']),
        ])
        report = {entry['name']: entry['status'] for entry in emitter.report}
        self.assertEqual(report['URL.link'], 'swift-wrapper')
        self.assertEqual(report['URL.external'], 'unsupported-result')
        self.assertEqual(report['URL.load(_:)'], 'unsupported-parameter')
        self.assertNotIn('SwiftFoundation', '\n'.join(emitter.managed))

    def test_lists_discover_overloads_but_leave_dependencies_and_adapters_out(self):
        owner = item(['Widget'], 'struct', 'struct Widget')
        prop = item(['Widget', 'width'], 'property', 'var width: Int { get }', 'Int')
        hidden = item(['Widget', 'box'], 'property', 'var box: Unsupported { get }', 'Unsupported')
        later = item(['Widget', 'fit(_:)'], 'method', 'func fit(_ x: Float)', args=['Float'], minimum='5.0.0')
        overload = dict(later, id='test:generic', generic=True)
        adapter = item(['Widget', 'manual'], 'property', 'var manual: String { get }', 'String')
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [owner, prop, hidden, later, overload, adapter], ['Widget'],
                       adapters={'Widget.manual': 'Example.Manual'})
        result = {row['id']: row['status'] for row in emitter.report}
        self.assertEqual(result, {prop['id']: 'swift-wrapper', hidden['id']: 'unsupported-result',
                                  later['id']: 'swift-wrapper', overload['id']: 'generic'})
        self.assertIn('5.0.0', [m for _, _, m in emitter.wrappers.values()])

    def test_discover_opaque_modifiers_without_listing_selectors(self):
        owner = item(['AnyView'], 'struct', 'struct AnyView')
        modifier = item(['View', 'shiny(_:)'], 'method', 'func shiny(_ enabled: Bool) -> some View',
                        'some View', ['Bool'])
        effect = item(['View', 'later()'], 'method', 'func later() async -> some View', 'some View')
        emitter = Emitter('Bridge', set())
        emitter.module('SwiftUI', [owner, effect, modifier], ['AnyView'], modifiers={'View': 'AnyView'})
        self.assertEqual([r['managed'] for r in emitter.report], ['SwiftBindings.SwiftUI.AnyView.Shiny'])

    @patch('availability.subprocess.run')
    def test_compiler_deprecation_of_one_accessor_hides_only_that_symbol(self, run):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Widget'], 'struct', 'struct Widget'),
            item(['Widget', 'width'], 'property', 'var width: Int { get set }', 'Int'),
            item(['Widget', 'name'], 'property', 'var name: String { get }', 'String'),
        ], ['Widget'])
        setter = next(i for i, (symbol, entry, _) in emitter.wrappers.items()
                      if entry['imports'].get('set', {}).get('method') == symbol)
        line = 1 + sum(chunk.count('\n') + 1 for chunk in emitter.swift[:setter])
        run.return_value = SimpleNamespace(stderr=f"Bindings.swift:{line}:1: warning: 'width' is deprecated")
        with tempfile.TemporaryDirectory() as folder:
            guards = guard_platform(SimpleNamespace(flags=[]), 'Bridge', Path(folder) / 'Bindings.swift', emitter)
        managed = decorate_managed(emitter, guards)
        self.assertNotIn(' Width', managed)
        self.assertIn(' Name', managed)
        width, = [r for r in emitter.report if r['name'] == 'Widget.width']
        self.assertEqual(width['status'], 'compiler-deprecated')
        self.assertNotIn('imports', width)
        self.assertEqual(len(emitter.wrappers), 1)


class AvailabilityTests(unittest.TestCase):
    @patch('availability.subprocess.run')
    def test_compiler_sees_the_declared_floor_during_overload_resolution(self, run):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Widget'], 'struct', 'struct Widget'),
            item(['Widget', 'rotate()'], 'method', 'func rotate()', minimum='2.0.0'),
        ], ['Widget'])
        def inspect(command, **kwargs):
            source = Path(command[-1]).read_text()
            self.assertIn('@available(visionOS 2.0.0, *) public func ', source)
            return SimpleNamespace(stderr='')
        run.side_effect = inspect
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'Bindings.swift'
            guards = guard_platform(SimpleNamespace(flags=[]), 'Bridge', source, emitter)
            self.assertEqual(source.read_text().count('@available(visionOS 2.0.0, *)'), 1)
        self.assertIn('Require(2, 0, 0)', decorate_managed(emitter, guards))

    @patch('availability.subprocess.run')
    def test_setter_version_keeps_earlier_getter(self, run):
        emitter = Emitter('Bridge', set())
        emitter.module('Example', [
            item(['Widget'], 'struct', 'struct Widget'),
            item(['Widget', 'value'], 'property', 'var value: Int { get set }', 'Int', minimum='2.0.0'),
            item(['Widget', 'other'], 'property', 'var other: Int { get }', 'Int'),
        ], {'Widget': ['value', 'other']})
        setter = next(i for i, (symbol, entry, _) in emitter.wrappers.items()
                      if entry['imports'].get('set', {}).get('method') == symbol)
        line = 1 + sum(chunk.count('\n') + 1 for chunk in emitter.swift[:setter])
        run.return_value = SimpleNamespace(stderr=f'Bindings.swift:{line}:1: error: only available in visionOS 3.1.2 or newer')
        with tempfile.TemporaryDirectory() as folder:
            guards = guard_platform(SimpleNamespace(flags=[]), 'Bridge', Path(folder) / 'Bindings.swift', emitter)
        self.assertEqual(len(guards), 2)
        managed = decorate_managed(emitter, guards)
        self.assertEqual(managed.count('Require(3, 1, 2)'), 1)
        self.assertEqual(managed.count('Require(2, 0, 0)'), 1)
        self.assertIn('SupportedOSPlatform("visionos2.0")]\n    get', managed)
        self.assertIn('SupportedOSPlatform("visionos3.1.2")]\n    set', managed)
        self.assertNotIn('/*access:', managed)
        self.assertEqual(managed.count('SupportedOSPlatform("visionos3.1.2")'), 1)
        self.assertEqual('\n'.join(emitter.swift).count('@available(visionOS 3.1.2, *)'), 1)
        self.assertNotIn('/*available:', managed)
        self.assertNotIn('/*guard:', managed)


if __name__ == '__main__':
    unittest.main()
