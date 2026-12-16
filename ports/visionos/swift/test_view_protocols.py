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
