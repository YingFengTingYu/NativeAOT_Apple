"""Core Media clocks for scene timing and both RealityKit animation overloads."""
from reality_templates import append_members

BASE = '@MainActor @preconcurrency '
PLAY = ('@discardableResult ' + BASE + 'func playAnimation(_ animation: AnimationResource, '
        'transitionDuration: TimeInterval = 0, blendLayerOffset: Int = 0, separateAnimatedValue: Bool = false, '
        'startsPaused: Bool = false, clock: CMClockOrTimebase? = nil')
LABELS = 'Entity.playAnimation(_:transitionDuration:blendLayerOffset:separateAnimatedValue:startsPaused:clock:'
RESULT = ') -> AnimationPlaybackController'
MEMBERS = {
    'Scene.timebase': ('property', BASE + 'var timebase: CMTimebase { get }', 'Scene.Timebase', {'get': 'vsbscenetimebase'}),
    'Entity.defaultAnimationClock': ('property', BASE + 'var defaultAnimationClock: CMClockOrTimebase { get set }',
                                     'Entity.DefaultAnimationClock', {'get': 'vsbgetanimationclock', 'set': 'vsbsetanimationclock'}),
    LABELS + ')': ('method', PLAY + RESULT, 'Entity.PlayAnimation', {'call': 'vsbplayanimation'}),
    LABELS + 'handoffType:)': ('method', PLAY + ', handoffType: AnimationHandoffType = .default' + RESULT,
                               'Entity.PlayAnimation', {'call': 'vsbplayhandoff'}),
}


def append(emitter, rows):
    append_members(emitter, rows, 'Clocks', MEMBERS)
