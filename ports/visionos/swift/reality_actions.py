"""Bind localized custom actions without unsafe native fallback serialization."""
from reality_templates import append_members

NAME = 'Entity.accessibilityCustomActions'
MEMBERS = {
    NAME: ('property', '@MainActor @preconcurrency var accessibilityCustomActions: [LocalizedStringResource] { get set }',
           'Entity.AccessibilityCustomActions', {'get': 'vsbgetcustomactions', 'set': 'vsbsetcustomactions'}),
}


def append(emitter, rows):
    append_members(emitter, rows, 'CustomActions', MEMBERS)
