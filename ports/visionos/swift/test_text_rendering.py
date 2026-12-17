"""Ensure constrained SwiftUI text modifiers retain separate declarations, guards and exports."""
import unittest

from emit import Emitter
from generate import decorate_managed
from text_rendering import METHODS, append


def declarations():
    return [dict(name=name, id='s:' + symbol, kind='method', status='introduced-later',
                 introduced=f'{i + 2}.0.0', declaration='@export(implementation) ' + signature)
            for i, (signature, (name, symbol, _)) in enumerate(METHODS.items())]


class TextRenderingTests(unittest.TestCase):
    def test_signatures_select_their_own_import_and_introduction(self):
        rows = declarations()
        emitter = Emitter('Test', set())
        append(emitter, list(reversed(rows)))
        self.assertEqual(len(METHODS), len(emitter.wrappers))
        for row, entry, (index, (token, wrapper, floor)) in zip(rows, emitter.report, emitter.wrappers.items()):
            self.assertEqual(row['id'], entry['id'])
            self.assertEqual(row['introduced'], floor)
            self.assertIs(entry, wrapper)
            self.assertIn('func ' + token + '(', emitter.swift[index])
            self.assertEqual(token, entry['imports']['call']['method'])
            entry['requires'] = floor
        code = decorate_managed(emitter, {})
        for entry in emitter.report:
            version = entry['requires'].removesuffix('.0')
            self.assertIn(f'SupportedOSPlatform("visionos{version}")]', code)
            self.assertIn('public AnyView ' + entry['managed'].split('.')[-1] + '(', code)
        swift = '\n'.join(emitter.swift)
        self.assertNotIn('@format@', swift)
        self.assertNotIn('@render@', swift)

    def test_do_not_substitute_one_generic_overload_for_another(self):
        rows = declarations()
        for row in rows:
            other = [r for r in rows if r != row]
            for changes in ([], [row, row], [dict(row, status='unavailable')],
                            [dict(row, declaration=row['declaration'] + ' throws')]):
                with self.assertRaisesRegex(ValueError, 'Expected exactly one'):
                    append(Emitter('Test', set()), other + changes)

    def test_deployment_floor_does_not_create_spurious_gates(self):
        emitter = Emitter('Test', set())
        append(emitter, [dict(row, status='available', introduced=None) for row in declarations()])
        self.assertTrue(all(not floor for _, _, floor in emitter.wrappers.values()))
        self.assertNotIn('@available', '\n'.join(emitter.swift))
