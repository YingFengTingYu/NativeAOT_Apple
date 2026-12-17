"""Graph selection, protocol availability and dispatch for SF Symbols."""
from types import SimpleNamespace
from unittest import TestCase, mock

from emit import Emitter
from symbols import inventory
from test_projection import item
import symbol_effects as effects
import modifier_audit


class SymbolTests(TestCase):
    def test_require_unconditional_marker_and_effect(self):
        def symbol(name, kind):
            return dict(identifier=dict(precise='s:' + name), pathComponents=[name], accessLevel='public',
                        kind=dict(identifier='swift.' + kind))
        protocols = [effects.BASE, effects.ACTIVE, effects.VALUE, effects.CONTENT, effects.TRANSITION]
        graph = dict(module=dict(name='Symbols'), symbols=[symbol(p, 'protocol') for p in protocols] +
                     [symbol(name, 'struct') for name in ('All', 'Only', 'NoBase')], relationships=[])
        for p in protocols:
            graph['relationships'].append(dict(source='s:All', target='s:' + p, kind='conformsTo'))
        graph['relationships'].extend([
            dict(source='s:Only', target='s:SymbolEffect', kind='conformsTo'),
            dict(source='s:Only', target='s:' + effects.VALUE, kind='conformsTo', swiftConstraints=[{}]),
            dict(source='s:NoBase', target='s:' + effects.VALUE, kind='conformsTo')])
        groups = effects.conformances(inventory(graph, '1.0'), {'All', 'Only', 'NoBase'})
        self.assertEqual(['All'], [r['name'] for r in groups[effects.VALUE]])
        self.assertEqual(['All', 'Only'], [r['name'] for r in groups[effects.BASE]])
        graph['relationships'].pop(0)
        with self.assertRaisesRegex(ValueError, 'conformances'):
            effects.conformances(inventory(graph, '1.0'), {'All', 'Only', 'NoBase'})

    def test_marker_can_require_a_later_floor_than_the_concrete_type(self):
        target = SimpleNamespace(minimum='1.0', flags=[])
        bounce = item(['BounceSymbolEffect'], 'struct', 'struct BounceSymbolEffect')
        groups = {effects.ACTIVE: [bounce], effects.VALUE: [bounce]}
        diagnostic = ("EffectConformances.swift:3:9: error: conformance of 'BounceSymbolEffect' to "
                      "'IndefiniteSymbolEffect' is only available in visionOS 2.0 or newer")
        failed = SimpleNamespace(returncode=1, stderr=diagnostic)
        passed = SimpleNamespace(returncode=0)
        def compiler(command, **kwargs):
            lines = command[-1].read_text().splitlines()
            self.assertIn('visionOS 1.0,', lines[4])
            return passed if 'visionOS 2.0,' in lines[2] else failed

        with mock.patch('symbol_effects.subprocess.run', side_effect=compiler):
            self.assertEqual({('BounceSymbolEffect', effects.ACTIVE): '2.0'},
                             effects.probe_conformances(target, groups))
        with mock.patch('symbol_effects.subprocess.run', return_value=failed):
            with self.assertRaisesRegex(ValueError, 'Unable to confirm'):
                effects.probe_conformances(target, groups)

    def test_options_distinguish_static_and_instance_overloads(self):
        owner = item(['SymbolEffectOptions'], 'struct', 'struct SymbolEffectOptions')
        def speed(static):
            return dict(item(['SymbolEffectOptions', 'speed(_:)'], 'type.method' if static else 'method',
                             ('static ' if static else '') + 'func speed(_ speed: Double) -> SymbolEffectOptions',
                             'SymbolEffectOptions', ['Double']), id=str(static))
        for order in [[speed(True), speed(False)], [speed(False), speed(True)]]:
            e = Emitter('Test', set())
            e.module('Symbols', [owner, *order], ['SymbolEffectOptions'])
            self.assertEqual({r['id']: r['managed'].split('.')[-1] for r in e.report},
                             {'True': 'CreateSpeed', 'False': 'Speed'})

    def test_swiftui_marker_and_trigger_cannot_be_interchanged(self):
        rows = [dict(name=name, status='available', generic=True, declaration=signature, id=name,
                     kind='init' if '.init(' in name else 'method')
                for name, (*_, signature) in effects.SELECTORS.items()]
        emitter = Emitter('Test', set())
        effects.append_modifiers(emitter, rows)
        self.assertEqual(len(emitter.report), 5)
        cs = '\n'.join(emitter.managed)
        self.assertIn('IIndefiniteSymbolEffect effect, bool isActive', cs)
        self.assertIn('IDiscreteSymbolEffect effect, nint value', cs)
        self.assertIn('effect.DiscreteSymbolEffectHandle', cs)
        self.assertTrue(all(modifier_audit.modifier(r['name'], r['status']) for r in emitter.report))
        self.assertEqual({'$sInitfC'}, modifier_audit.targets('s:Initfc', 'SymbolEffectTransition.init(effect:options:)'))
        rows[0]['declaration'] = rows[0]['declaration'].replace('Indefinite', 'Discrete')
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            effects.append_modifiers(Emitter('Test', set()), rows)
