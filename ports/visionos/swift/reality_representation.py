"""Serialize structured component data without requiring the Swift type on the authoring device."""
from reality_templates import append_members

NAME = 'Entity.ComponentSet.set(qualifiedComponentName:representation:)'
MEMBERS = {
    NAME: ('method', '@MainActor @preconcurrency func set(qualifiedComponentName: String, '
           'representation: some Encodable) throws', 'EntityComponentSet.SetRepresentation',
           {'call': 'vsbsetrepresentation'}),
}


def append(emitter, rows):
    append_members(emitter, rows, 'ComponentData', MEMBERS)
