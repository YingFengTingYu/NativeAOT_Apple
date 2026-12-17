"""Projection of SwiftUI protocol-constrained arguments and their concrete values."""
import unittest

from emit import Emitter, discover_types
from symbols import inventory
from test_projection import item
import view_protocols as ui


class ViewProtocolTests(unittest.TestCase):
    def test_local_and_overlay_edges_require_unconditional_conformance(self):
        def symbol(name, kind):
            return dict(identifier=dict(precise='s:' + name), pathComponents=[name], accessLevel='public',
                        kind=dict(identifier='swift.' + kind))

        edge = dict(source='s:Round', target='s:Shape', kind='conformsTo')
        graph = dict(module=dict(name='SwiftUI'), symbols=[symbol('Shape', 'protocol'), symbol('Round', 'struct')],
                     relationships=[edge, dict(edge, target='s:Other', targetFallback='Other.InsettableShape'),
                                    dict(edge, target='s:Conditional', targetFallback='SwiftUI.Conditional',
                                         swiftConstraints=[{'kind': 'conformance'}]),
                                    dict(edge, target='s:Top', targetFallback='SwiftUICore.Top')])
        rows = inventory(graph, '1.0')
        spec = dict(typeDiscovery='referenced', types=[], viewProtocols=['Shape'])
        self.assertEqual(discover_types(rows, spec), ['Round'])
        self.assertEqual(rows[0]['ui_protocols'], ['Shape', 'Top'])
        self.assertEqual(discover_types(rows, dict(spec, viewProtocols=['Conditional', 'InsettableShape'])), [])

    def test_require_known_independent_arguments_and_preserve_parameter_order(self):
        row = item(['View', 'effect(_:in:)'], 'method',
                   'nonisolated func effect<T, S>(_ effect: S, in shape: T) -> some View where T : Shape, S : Effect',
                   'some View', ['S', 'T'])
        row['generic'] = True
        protocols = ['Shape', 'Effect']
        lowered = ui.lower(row, protocols)
        self.assertEqual(lowered['parameters'], ['IEffect', 'IShape'])
        self.assertEqual(lowered['ui_args'], {0: 'Effect', 1: 'Shape'})
        self.assertFalse(lowered['generic'])
        self.assertIs(ui.lower(row, ['Shape']), row)
        for invalid in (dict(row, parameters=['S', 'S']), dict(row, parameters=['S', 'T', 'T.Value']),
                        dict(row, declaration=row['declaration'] + ', S.Value == Int'),
                        dict(row, declaration=row['declaration'].replace('S : Effect', 'S : Effect & Sendable'))):
            self.assertIs(ui.lower(invalid, protocols), invalid)

    def test_opaque_protocol_and_newer_views_carry_availability(self):
        protocol = item(['Shape'], 'protocol', 'protocol Shape', minimum='2.0.0')
        owner = dict(item(['Round'], 'struct', 'struct Round', minimum='3.0.0'), view=True, ui_protocols=['Shape'])
        view = dict(item(['AnyView'], 'struct', 'struct AnyView'), view=True)
        modifier = dict(item(['View', 'shape(_:)'], 'method',
                             'nonisolated func shape(_ value: some Shape) -> some View', 'some View',
                             ['some Shape'], '2.0.0'), generic=True)
        emitter = Emitter('Test', set())
        emitter.module('SwiftUI', [owner, protocol, view, modifier], ['Round', 'AnyView'],
                       modifiers={'View': 'AnyView'}, view_protocols=['Shape'])
        cs = '\n'.join(emitter.managed)
        swift = '\n'.join(emitter.swift)
        self.assertIn('class Round : IShape', cs)
        self.assertIn('AnyView Shape(IShape arg0)', cs)
        self.assertIn('arg0.ShapeHandle', cs)
        self.assertIn('@available(visionOS 2.0.0, *) extension VSBStorage', swift)
        self.assertEqual(2, cs.count('Platform.Require(3, 0, 0)'))
        self.assertEqual(2, swift.count('@available(visionOS 3.0.0, *)'))
        with self.assertRaisesRegex(ValueError, 'missing public protocol'):
            ui.append(emitter, [protocol], set(), ['Shape'])

    def test_static_extension_requires_matching_conformance_and_protocol_lookup(self):
        owner = dict(item(['Ink'], 'struct', 'struct Ink'), ui_protocols=['ShapeStyle'])
        factory = dict(item(['ShapeStyle', 'red'], 'type.property', 'static var red: Ink { get }', 'Ink'),
                       generic=True, concrete_self=owner['id'])
        for protocols, expected in [(['ShapeStyle'], True), (['OtherStyle'], False)]:
            emitter = Emitter('Test', set())
            emitter.module('SwiftUI', [owner, factory], ['Ink'], factory_protocols=protocols)
            self.assertEqual(expected, 'as any SwiftUI.ShapeStyle' in '\n'.join(emitter.swift))
            self.assertNotIn('interface IShapeStyle', '\n'.join(emitter.managed))

    def test_factory_sil_distinguishes_concrete_and_protocol_getters(self):
        from constructor_audit import check_calls
        row = dict(module='SwiftUI', name='ShapeStyle.red', factoryProtocol='ShapeStyle',
                   id='s:protocolvpZ', imports={'get': dict(entryPoint='$sentry')}, status='swift-wrapper')
        text = ('sil @$sentry : $fn {\n  %0 = function_ref @$sprotocolvgZ : $fn\n'
                '} // end sil function entry\n')
        self.assertEqual(check_calls(text, {'$sentry'}, [row])['SwiftUI:s:protocolvpZ']['factoryCall'],
                         dict(entryPoint='$sentry', factory='$sprotocolvgZ'))
        for wrong in (text.replace('protocol', 'concrete'), text.replace('vgZ', 'vpZ')):
            with self.assertRaisesRegex(ValueError, 'Wrong static extension'):
                check_calls(wrong, {'$sentry'}, [row])

    def test_opaque_builder_needs_nonescaping_content(self):
        from emit import lower_content_builders
        row = item(['View', 'safeAreaBar(edge:content:)'], 'method',
                   'nonisolated func safeAreaBar(edge: Edge, @ContentBuilder content: () -> some View) -> some View',
                   'some View', ['Edge', '() -> some View'])
        self.assertEqual((1,), lower_content_builders(row)['content_builders'])
        for declaration in (row['declaration'].replace('content: ', 'content: @escaping '),
                            row['declaration'].replace('@ContentBuilder ', ''),
                            row['declaration'].replace('some View)', 'some Scene)')):
            changed = dict(row, declaration=declaration)
            self.assertIs(lower_content_builders(changed), changed)

    def test_view_query_and_key_set_keep_labels_and_native_dispatch(self):
        types = ['AnyView', 'KeyPress', 'KeyEquivalent', 'KeyPress.Phases']
        owners = [item(name.split('.'), 'struct', 'struct ' + name) for name in types]
        callback = '(KeyPress) -> KeyPress.Result'
        selector = item(['View', 'onKeyPress(keys:phases:action:)'], 'method',
                        'nonisolated func onKeyPress(keys: Set<KeyEquivalent>, phases: KeyPress.Phases, '
                        'action: @escaping (KeyPress) -> KeyPress.Result) -> some View',
                        'some View', ['Set<KeyEquivalent>', 'KeyPress.Phases', callback])
        emitter = Emitter('Test', set())
        emitter.module('SwiftUI', owners + [selector], types, modifiers={'View': 'AnyView'})
        swift = '\n'.join(emitter.swift)
        cs = '\n'.join(emitter.managed)
        self.assertIn('keys: Set(vsbUnpackArray(a0, SwiftUI.KeyEquivalent.self))', swift)
        self.assertIn('action: vsbBorrow(a2, VSBViewQuery.self).value.press', swift)
        self.assertIn('Func<KeyPress, KeyPressResult> arg2', cs)
        self.assertIn('ViewQuery.Retain(arg2)', cs)

    def test_affine_components_match_cgfloat_order(self):
        import numerics
        typ = 'CoreGraphics.CGAffineTransform'
        self.assertEqual(numerics.read(typ, 'p'),
                         'CoreGraphics.CGAffineTransform(a: p[0], b: p[1], c: p[2], d: p[3], tx: p[4], ty: p[5])')
        self.assertIn('output[5] = value.ty', numerics.write(typ, 'transform'))
