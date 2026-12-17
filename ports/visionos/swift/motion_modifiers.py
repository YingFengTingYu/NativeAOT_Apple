"""Phase and keyframe content builders with native SwiftUI interpolation."""
from swiftui_modifiers import append_modifiers

METHODS = {
    'View.keyframeAnimator(initialValue:repeating:content:keyframes:)': (
        'nonisolated func keyframeAnimator<Value>(initialValue: Value, repeating: Bool = true, @ContentBuilder '
        'content: @escaping @Sendable (PlaceholderContentView<Self>, Value) -> some View, @KeyframesBuilder<Value> '
        'keyframes: @escaping (Value) -> some Keyframes) -> some View',
        'vsbkeyframeanimator', 'KeyframeAnimator'),
    'View.keyframeAnimator(initialValue:trigger:content:keyframes:)': (
        'nonisolated func keyframeAnimator<Value>(initialValue: Value, trigger: some Equatable, @ContentBuilder '
        'content: @escaping @Sendable (PlaceholderContentView<Self>, Value) -> some View, @KeyframesBuilder<Value> '
        'keyframes: @escaping (Value) -> some Keyframes) -> some View',
        'vsbkeyframeanimatortrigger', 'KeyframeAnimator'),
    'View.matchedTransitionSource(id:in:configuration:)': (
        'nonisolated func matchedTransitionSource(id: some Hashable, in namespace: Namespace.ID, configuration: '
        '(EmptyMatchedTransitionSourceConfiguration) -> some MatchedTransitionSourceConfiguration) -> some View',
        'vsbmatchedtransitionsource', 'MatchedTransitionSource'),
    'View.phaseAnimator(_:content:animation:)': (
        'nonisolated func phaseAnimator<Phase>(_ phases: some Sequence, @ContentBuilder content: @escaping '
        '(PlaceholderContentView<Self>, Phase) -> some View, animation: @escaping (Phase) -> Animation? = { _ in '
        '.default }) -> some View where Phase : Equatable',
        'vsbphaseanimator', 'PhaseAnimator'),
    'View.phaseAnimator(_:trigger:content:animation:)': (
        'nonisolated func phaseAnimator<Phase>(_ phases: some Sequence, trigger: some Equatable, @ContentBuilder '
        'content: @escaping (PlaceholderContentView<Self>, Phase) -> some View, animation: @escaping (Phase) -> '
        'Animation? = { _ in .default }) -> some View where Phase : Equatable',
        'vsbphaseanimatortrigger', 'PhaseAnimator'),
}


def append(emitter, rows):
    append_modifiers(emitter, rows, 'Motion', METHODS)
