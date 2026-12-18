"""Project the default language list without claiming arbitrary language arguments."""

from symbols import version


def append(emitter, name, rows):
    owner = 'PKStrokeRecognizer'
    if name != 'PencilKit':
        raise ValueError('Expected PencilKit')
    active = [r for r in rows if r['status'] in ('available', 'introduced-later')]
    actor, = [r for r in active if r['name'] == owner and r['kind'] == 'class']
    ctor, = [r for r in active if r['name'] == owner + '.init(preferredLanguages:)' and r['kind'] == 'init']
    if ('actor' not in actor['declaration'].split() or
            ctor['declaration'] != 'init(preferredLanguages: [Locale.Language]? = nil)' or
            any(r['name'] == owner + '.init()' for r in active)):
        raise ValueError('Check the default PencilKit recognition languages')
    key = 'helper:' + ctor['id'] + ':defaultLanguages'
    row = dict(ctor, path=[owner, 'init()'], name=owner + '.init()', id=key, parameters=[])
    floors = [r['introduced'] for r in (actor, ctor) if r['status'] == 'introduced-later']
    if floors:
        row['requires'] = max(floors, key=version)
    entry = dict(module=name, id=key, name=row['name'])
    emitter.managed.append('namespace SwiftBindings.PencilKit { public sealed partial class PKStrokeRecognizer {')
    emitter.member(name, owner, actor, row, 'Create', entry)
    emitter.managed.append('} }')
    emitter.specializations.append(entry)
