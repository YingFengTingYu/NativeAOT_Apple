"""Select explicit cross-framework dependencies without expanding the host API inventory."""
from symbols import identifier


def extensions(emitter, target, rows, sources):
    helpers = set()
    current = {r['id'] for r in rows}
    for module, requests in sources.items():
        graph = target.inspect(module, extensions=True)
        emitter.swift.append('import ' + identifier(module))
        for name, declaration in requests.items():
            matches = [r for r in graph if r['name'] == name and r['declaration'] == declaration
                       and r['status'] in ('available', 'introduced-later')]
            if len(matches) != 1 or matches[0]['id'] in (current | helpers):
                raise ValueError(f'Missing or ambiguous extension {module}.{name}')
            member, = matches
            helpers.add(member['id'])
            rows.append(member)
    return helpers


def separate(emitter, module, helpers):
    if not helpers:
        return
    projected = [r for r in emitter.report if r['module'] == module and r['id'] in helpers]
    if (len(projected) != len(helpers) or {r['id'] for r in projected} != helpers
            or any(r['status'] != 'swift-wrapper' or not r.get('imports') for r in projected)):
        raise ValueError('Unbound cross-framework dependencies in ' + module)
    for row in projected:
        emitter.report.remove(row)
        emitter.specializations.append(row)
