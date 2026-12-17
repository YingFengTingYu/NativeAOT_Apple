import unittest

from emit import Emitter
from reality_representation import MEMBERS, NAME, append


class ComponentRepresentation(unittest.TestCase):
    def setUp(self):
        self.row = dict(name=NAME, kind='method', declaration=MEMBERS[NAME][1], id='s:Representation',
                        status='introduced-later', introduced='27.0.0')

    def test_qualified_name_uses_sdk_floor(self):
        emitter = Emitter('Bridge', {})
        append(emitter, [self.row])
        self.assertEqual(emitter.wrappers[2][2], '27.0.0')
        self.assertEqual(emitter.report[0]['managed'], 'SwiftBindings.RealityKit.EntityComponentSet.SetRepresentation')
        self.assertEqual(set(emitter.report[0]['imports']), {'call'})

    def test_only_the_encodable_overload_is_accepted(self):
        for old, new in [(' throws', ''), ('some Encodable', 'String'), ('qualifiedComponentName', 'name')]:
            altered = dict(self.row, declaration=self.row['declaration'].replace(old, new))
            with self.assertRaisesRegex(ValueError, 'Expected one RealityKit declaration'):
                append(Emitter('Bridge', {}), [altered])
