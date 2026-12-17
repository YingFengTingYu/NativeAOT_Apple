import unittest

from emit import Emitter
from reality_anchors import ENTRIES, PREFIX, SEQUENCE, SUBSCRIPT, append


class SceneAnchors(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(name=name, kind=kind, declaration=signature, status='available', id='s:' + str(index))
                     for index, (name, (kind, signature, _, _)) in enumerate(ENTRIES)]

    def test_overloads_and_accessors_have_distinct_imports(self):
        emitter = Emitter('Bridge', {})
        append(emitter, self.rows[::-1])
        self.assertEqual(len(emitter.wrappers), 9)
        self.assertEqual(len({row['id'] for row in emitter.report}), 8)
        for name, method in [('append(contentsOf:)', 'Append'), ('replaceAll(_:)', 'ReplaceAll')]:
            entries = [row for row in emitter.report if row['name'] == PREFIX + name]
            self.assertEqual(len(entries), 2)
            self.assertEqual(len({row['imports']['call']['method'] for row in entries}), 2)
            for row in entries:
                declaration = self.rows[int(row['id'][2:])]['declaration']
                member = method + ('Sequence' if SEQUENCE in declaration else '')
                self.assertEqual(row['managed'], 'SwiftBindings.RealityKit.SceneAnchorCollection.' + member)
        item, = [row for row in emitter.report if row['name'] == SUBSCRIPT]
        self.assertEqual(set(item['imports']), {'get', 'set'})

    def test_no_fallback_when_a_signature_changes(self):
        for old, new in [(SEQUENCE, ' where S : Sequence'), ('{ get set }', '{ get }'),
                         ('[any HasAnchoring]', '[AnchorEntity]')]:
            rows = [dict(row, declaration=row['declaration'].replace(old, new)) for row in self.rows]
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, 'Expected one RealityKit'):
                append(Emitter('Bridge', {}), rows)
        with self.assertRaisesRegex(ValueError, 'Expected one RealityKit'):
            append(Emitter('Bridge', {}), self.rows + [dict(self.rows[1], id='s:duplicate')])
