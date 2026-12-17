import unittest

from emit import Emitter
from reality_actions import MEMBERS, NAME, append


class CustomActions(unittest.TestCase):
    def test_requires_correct_localized_array_and_both_accessors(self):
        row = dict(name=NAME, kind='property', id='s:Actionsvp', status='available', declaration=MEMBERS[NAME][1])
        emitter = Emitter('Bridge', {})
        append(emitter, [row])
        self.assertEqual(set(emitter.report[0]['imports']), {'get', 'set'})
        for old, new in [('LocalizedStringResource', 'String'), ('get set', 'get')]:
            with self.assertRaisesRegex(ValueError, 'Expected one RealityKit'):
                append(Emitter('Bridge', {}), [dict(row, declaration=row['declaration'].replace(old, new))])
