"""Bind concrete SwiftUI subview values and a search selection tied to its text."""
from swiftui_modifiers import append_modifiers

METHODS = {
    'View.layoutValue(key:value:)': (
        'nonisolated func layoutValue<K>(key: K.Type, value: K.Value) -> some View where K : LayoutValueKey',
        'vsblayoutvalue', 'LayoutValue'),
    'View.containerValue(_:_:)': (
        '@export(implementation) nonisolated func containerValue<V>(_ keyPath: WritableKeyPath<ContainerValues, V>, '
        '_ value: V) -> some View',
        'vsbcontainervalue', 'ContainerValue'),
    'View.searchSelection(_:)': (
        'nonisolated func searchSelection(_ selection: Binding<TextSelection?>) -> some View',
        'vsbsearchselection', 'SearchSelection'),
}


def append(emitter, rows):
    append_modifiers(emitter, rows, 'SubviewValues', METHODS)
