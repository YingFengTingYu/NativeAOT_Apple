"""Share strongly typed Foundation name wrappers across Swift frameworks."""

KEYS = ('NSNotification.Name', 'NSExceptionName', 'NSAttributedString.Key')
VALUES = {key: 'Foundation.' + key for key in (*KEYS, 'Notification')}
VALUES['Notification.Name'] = VALUES['NSNotification.Name']


def qualify(t, module):
    name = t.removesuffix('?')
    # Foundation already binds these local names. Its Notification.Name is
    # itself an alias of NSNotification.Name.
    if module == 'Foundation' and name != 'Notification.Name':
        return t
    return VALUES.get(name, name) + t[len(name):]


def append(emitter, rows, module='Foundation', keys=KEYS):
    # RawRepresentable.rawValue is inherited and is not an additional
    # framework declaration. Audit its generated import as a helper only.
    for owner in keys:
        create = owner + '.init(rawValue:)'
        matches = [r for r in rows if r['name'] == create and r['kind'] == 'init'
                   and r['status'] in ('available', 'introduced-later') and r['parameters'] == ['String']
                   and r['declaration'] == 'init(rawValue: String)']
        if len(matches) != 1 or any(r['name'] == owner + '.rawValue' for r in rows):
            raise ValueError('Recheck RawRepresentable conformance of ' + owner)
        method = owner.replace('.', '')
        key = 'helper:' + matches[0]['id'] + ':rawValue'
        name = owner + '.rawValue'
        row = dict(path=name.split('.'), name=name, id=key, kind='property',
                   parameters=[], result='String', declaration='var rawValue: String { get }')
        entry = dict(module=module, name=name, id=key)
        if matches[0]['status'] == 'introduced-later':
            row['requires'] = matches[0]['introduced']
        emitter.managed.append('namespace SwiftBindings.' + module + ' { public sealed partial class ' + method + ' {')
        emitter.member(module, owner, {}, row, 'RawValue', entry)
        emitter.managed.append('} }')
        emitter.specializations.append(entry)
