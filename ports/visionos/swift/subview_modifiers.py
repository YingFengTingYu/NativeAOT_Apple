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
    required = {'TextSelection.init(insertionPoint:)', 'TextSelection.init(range:)', 'TextSelection.init(ranges:)',
                'TextSelection.indices', 'TextSelection.Indices.selection(_:)', 'TextSelection.Indices.multiSelection(_:)'}
    inputs = [row for row in rows if row['name'] in required and row['status'] in ('available', 'introduced-later')]
    versions = {}
    if inputs:
        if {row['name'] for row in inputs} != required:
            raise ValueError('Incomplete SDK TextSelection surface')
        floors = [row['introduced'] for row in inputs if row['status'] == 'introduced-later']
        versions['vsbsearchselection'] = max(floors, key=lambda s: tuple(map(int, s.split('.'))), default=None)
    append_modifiers(emitter, rows, 'SubviewValues', METHODS, support_versions=versions)
