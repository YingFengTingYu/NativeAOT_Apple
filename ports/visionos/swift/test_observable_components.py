import unittest

from emit import Emitter
from typed_components import ACCESSORS, OBSERVABLE_OWNER, append_typed


class ObservableComponents(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for prefix, methods in ACCESSORS.items():
            owner = 'Entity.Observable.Components.' if prefix == OBSERVABLE_OWNER else 'Entity.ComponentSet.'
            for name, access in methods.items():
                self.rows.append(dict(id=prefix + name, name=owner + access.suffix, declaration=access.declaration,
                                      status='introduced-later', introduced='26.0.0'))

    def generate(self):
        emitter = Emitter('Bridge', {})
        entries = {r['id']: {} for r in self.rows}
        append_typed(emitter, self.rows, entries)
        return emitter, entries

    def test_distinct_receivers_and_component_constraints(self):
        emitter, entries = self.generate()
        tokens = set()
        for index, (token, entry, floor) in emitter.wrappers.items():
            self.assertNotIn(token, tokens)
            tokens.add(token)
            if entry['managed'].startswith(OBSERVABLE_OWNER):
                self.assertIn('Entity.Observable.Components.self', emitter.swift[index])
                self.assertEqual('Animated' in entry['managed'], '_ImplicitlyAnimatableBuiltinComponent' in emitter.swift[index])
                self.assertEqual(floor, '26.0.0')
            else:
                self.assertIn('Entity.ComponentSet.self', emitter.swift[index])
        for name in ('Get', 'GetAnimated'):
            self.assertEqual(set(entries[OBSERVABLE_OWNER + name]['imports']), {'get', 'set'})

    def test_reject_constraint_drift(self):
        self.rows[-1]['declaration'] = self.rows[-1]['declaration'].replace('_ImplicitlyAnimatableBuiltinComponent', 'Component')
        with self.assertRaisesRegex(ValueError, 'Missing or ambiguous'):
            self.generate()
