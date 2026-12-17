import unittest
from unittest.mock import patch

from emit import Emitter
import environment
import environment_keys as keys


def declarations():
    return [dict(module='SwiftUI', id='s:Key' + str(i) + 'p', name=keys.SUBSCRIPT if key else keys.PROPERTY,
                 kind='subscript' if key else 'property', declaration=decl, status='available')
            for i, (decl, (_, key, _, _)) in enumerate(keys.KEYS.items())]


class EnvironmentKeysTests(unittest.TestCase):
    def test_specializations_capture_distinct_keys(self):
        emitter = Emitter('Test', set())
        keys.append(emitter, declarations())
        captures = environment.captures(emitter)
        managed = '\n'.join(emitter.managed)
        self.assertEqual(4, len(emitter.report))
        self.assertEqual(8, len({link['method'] for r in emitter.report for link in r['imports'].values()}))
        for row in emitter.report:
            name = row['managed'].split('.')[-1]
            self.assertIn('Capture' + name + '()', managed)
            self.assertIn('\\.' + row['environmentKeyPath'] + ', raw', captures)
            self.assertEqual(not row['environmentReference'], 'EnvironmentTransform For' + name in managed)

    def test_drift_missing_duplicate_and_gated_overloads_are_rejected(self):
        rows = declarations()
        for row in rows:
            rest = [r for r in rows if r != row]
            for variant in ([], [row, row], [dict(row, status='unavailable')], [dict(row, status='introduced-later')],
                            [dict(row, declaration=row['declaration'].replace('get set', 'get'))]):
                with self.assertRaisesRegex(ValueError, 'available SwiftUI environment'):
                    keys.append(Emitter('Test', set()), rest + variant)

    def test_compiler_proof_rejects_unbridged_setter_and_wrong_getter(self):
        row = dict(module='SwiftUI', id='s:Traitp', status='swift-wrapper', name=keys.SUBSCRIPT,
                   imports={'get': dict(entryPoint='$sRead'), 'set': dict(entryPoint='$sWrite')})
        names, functions = {}, {}
        for entry, suffix, role in (('$sRead', 'g', 'getter'), ('$sWrite', 's', 'setter')):
            callee = '$s7SwiftUI17EnvironmentValuesVtrai' + suffix
            functions[entry] = '%0 = function_ref @' + callee + ' : impl'
            signature = f'SwiftUI.EnvironmentValues.subscript.{role} : <A where A: UIKit.UITraitBridgedEnvironmentKey>'
            names['$sTrait' + suffix] = '(extension in SwiftUI):' + signature
            names[callee] = signature.replace('UIKit.', 'SwiftUI.')
        with patch('event_audit.demangle', return_value=names):
            proof = keys.audit(functions, set(functions), [row])
            self.assertEqual({'get', 'set'}, set(proof['SwiftUI:s:Traitp']['environmentCalls']))
            with self.assertRaisesRegex(ValueError, 'Missing compiled'):
                keys.audit(functions, {'$sRead'}, [row])
            with self.assertRaisesRegex(ValueError, 'Incorrect environment overload'):
                keys.audit(dict(functions, **{'$sRead': functions['$sWrite']}), set(functions), [row])
            names['$s7SwiftUI17EnvironmentValuesVtrais'] = names['$s7SwiftUI17EnvironmentValuesVtrais'].replace(
                'UITraitBridgedEnvironmentKey', 'EnvironmentKey')
            with self.assertRaisesRegex(ValueError, 'Incorrect environment overload'):
                keys.audit(functions, set(functions), [row])
