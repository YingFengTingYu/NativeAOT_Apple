"""Bind the public Scene.AnchorCollection members without claiming a source for the collection."""
from reality_templates import append_members

PREFIX = 'Scene.AnchorCollection.'
SUBSCRIPT = PREFIX + 'subscript(_:)'
BASE = '@MainActor @preconcurrency '
SEQUENCE = ' where S : Sequence, S.Element : HasAnchoring'
# Overloads share their Swift base name and argument labels. Require each
# complete declaration independently to avoid mixing arrays and sequences.
METHODS = (
    ('append(_:)', 'append(_ entity: any HasAnchoring)', 'Append', 'vsbanchorappend'),
    ('append(contentsOf:)', 'append(contentsOf array: [any HasAnchoring])', 'Append', 'vsbanchorarray'),
    ('append(contentsOf:)', 'append<S>(contentsOf sequence: S)' + SEQUENCE, 'AppendSequence', 'vsbanchorsequence'),
    ('replaceAll(_:)', 'replaceAll(_ entities: [any HasAnchoring])', 'ReplaceAll', 'vsbanchorreplace'),
    ('replaceAll(_:)', 'replaceAll<S>(_ entities: S)' + SEQUENCE, 'ReplaceAllSequence', 'vsbanchorreplaceall'),
    ('remove(_:)', 'remove(_ entity: any HasAnchoring)', 'Remove', 'vsbanchorremove'),
    ('makeIterator()', 'makeIterator() -> Scene.AnchorCollection.Iterator', 'MakeIterator', 'vsbsceneanchoriterator'),
)
ENTRIES = [(PREFIX + name, ('method', BASE + 'func ' + signature, 'SceneAnchorCollection.' + member, {'call': link}))
           for name, signature, member, link in METHODS]
ENTRIES.append((SUBSCRIPT, ('subscript', BASE + 'subscript(index: Int) -> any HasAnchoring { get set }',
                           'SceneAnchorCollection.Item', {'get': 'vsbanchorat', 'set': 'vsbanchorset'})))
NAMES = {name for name, _ in ENTRIES}


def append(emitter, rows):
    append_members(emitter, rows, 'SceneAnchors', ENTRIES)
