"""Bridge chart descriptors and SwiftUI background registrations for application hosts."""
from swiftui_modifiers import append_modifiers

METHODS = {
    'Scene.backgroundTask(_:action:)': (
        'nonisolated func backgroundTask<D, R>(_ task: BackgroundTask<D, R>, action: @escaping @Sendable (D) async '
        '-> R) -> some Scene where D : Sendable, R : Sendable', 'vsbscenebackground', 'BackgroundTask'),
    'View.accessibilityChartDescriptor(_:)': (
        'nonisolated func accessibilityChartDescriptor<R>(_ representable: R) -> some View where '
        'R : AXChartDescriptorRepresentable', 'vsbaccessibilitychart', 'AccessibilityChartDescriptor'),
}


def append(emitter, rows):
    append_modifiers(emitter, rows, 'SceneTasks', METHODS)
