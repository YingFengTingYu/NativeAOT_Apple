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


def collect(primary, expanded, foundation, parents):
    additions = []
    known = {r['id'] for r in primary}
    for name in parents:
        root, = [r for r in foundation if r['name'] == name and r['kind'] in ('class', 'struct', 'enum')
                 and r['status'] == 'available' and not r['generic']]
        if root['id'] in known:
            raise ValueError('Review Foundation reexport of ' + name)
        additions.append(root)
    # Only bring in value types declared by this overlay. Leave methods
    # extending the parent itself to its existing macios or Swift projection.
    children = {tuple(r['path']) for r in expanded if len(r['path']) == 2 and r['path'][0] in parents
                and r['kind'] in ('struct', 'enum') and r['status'] in ('available', 'introduced-later') and not r['generic']}
    if {p[0] for p in children} != set(parents):
        raise ValueError('Review missing nested overlay values')
    for row in expanded:
        if tuple(row['path'][:2]) in children and row['id'] not in known:
            additions.append(row)
            known.add(row['id'])
    return [*primary, *additions]
