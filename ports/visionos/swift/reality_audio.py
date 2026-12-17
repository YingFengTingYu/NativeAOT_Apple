"""RealityKit scheduled playback, procedural audio sources and channel layouts."""
from reality_templates import append_members

BASE = '@MainActor @preconcurrency func '
GENERATOR = ('(configuration: AudioGeneratorConfiguration = .init(), '
             '_ generatorRenderHandler: @escaping Audio.GeneratorRenderHandler) throws -> AudioGeneratorController')
MEMBERS = {
    'Entity.playAudio(_:at:)': ('method', BASE + 'playAudio(_ resource: AudioResource, at time: AVAudioTime) '
                                'throws -> AudioPlaybackController', 'Entity.PlayAudio', {'call': 'vsbscheduleaudio'}),
    'AudioGeneratorConfiguration.init(layoutTag:mixGroupName:)': (
        'init', 'init(layoutTag: AudioChannelLayoutTag = kAudioChannelLayoutTag_Mono, mixGroupName: String? = nil)',
        'AudioGeneratorConfiguration.Create', {'call': 'vsbgeneratorconfig'}),
    'AudioGeneratorConfiguration.layoutTag': ('property', 'var layoutTag: AudioChannelLayoutTag',
                                               'AudioGeneratorConfiguration.LayoutTag',
                                               {'get': 'vsbgetlayouttag', 'set': 'vsbsetlayouttag'}),
}
for verb in ('play', 'prepare'):
    method = verb + 'Audio'
    MEMBERS[f'Entity.{method}(configuration:_:)'] = (
        'method', BASE + method + GENERATOR, 'Entity.' + method[0].upper() + method[1:],
        {'call': 'vsbgenerator' + verb})

TYPES = {'Entity', 'AudioResource', 'AudioPlaybackController', 'AudioGeneratorConfiguration', 'AudioGeneratorController'}


def append(emitter, rows):
    append_members(emitter, rows, 'AudioSources', MEMBERS)
