import unittest

from emit import Emitter
import uikit_values as values
from foundation_keys import collect


class UIKitValues(unittest.TestCase):
    def test_extensions_do_not_copy_the_parent_api(self):
        root = dict(id='root', name='Text', path=['Text'], kind='class', generic=False, status='available')
        child = dict(root, id='key', kind='struct', name='Text.Key', path=['Text', 'Key'])
        unrelated = dict(root, id='call', kind='method', name='Text.run', path=['Text', 'run'])
        rows = collect([], [unrelated, child], [root], ['Text'])
        self.assertEqual(rows, [root, child])
        for invalid in (dict(child, generic=True), dict(child, status='unavailable')):
            with self.assertRaisesRegex(ValueError, 'missing nested'):
                collect([], [invalid], [root], ['Text'])

    def test_raw_value_uses_initializer_floor_without_an_extra_symbol(self):
        key = dict(name='Text.Key.init(rawValue:)', path=['Text', 'Key', 'init(rawValue:)'],
                   kind='init', status='introduced-later', introduced='2.0.0', parameters=['String'],
                   id='test:Key', declaration='init(rawValue: String)')
        emitter = Emitter('Bridge', set())
        values.raw_values(emitter, [key], ['Text'])
        self.assertEqual(emitter.report, [])
        self.assertEqual(len(emitter.specializations), 1)
        self.assertEqual(list(emitter.wrappers.values())[0][-1], '2.0.0')

    def test_legacy_requires_exact_conformance(self):
        emitter = Emitter('Bridge', set())
        emitter.hasher_emitted = True
        owner = dict(id='key', name=values.KEY, status='deprecated', kind='struct')
        invalid = [dict(id='unrelated', name=name, status='available') for name in values.LEGACY]
        with self.assertRaisesRegex(ValueError, 'inherited UIKit'):
            values.legacy_hashes(emitter, [owner, *invalid])
        with self.assertRaisesRegex(ValueError, 'availability'):
            values.legacy_hashes(emitter, [dict(owner, status='available')])
