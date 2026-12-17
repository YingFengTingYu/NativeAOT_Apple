"""Register strongly typed RealityKit templates while preserving per-accessor availability."""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent / 'adapters'


def append_members(emitter, rows, stem, members):
    swift, *chunks = re.split(r'^// wrapper:(vsb\w+)\n', (HERE / (stem + '.swift')).read_text(), flags=re.M)
    bodies = dict(zip(chunks[::2], chunks[1::2]))
    if len(bodies) * 2 != len(chunks):
        raise ValueError('Duplicate RealityKit wrapper in ' + stem)
    managed = (HERE / (stem + '.cs.in')).read_text()
    emitter.swift.append(swift)
    emitter.managed.append(managed)
    for name, (kind, signature, member, links) in members.items():
        options = [row for row in rows if row['name'] == name and row['kind'] == kind
                   and row['status'] in ('available', 'introduced-later') and row['declaration'].strip() == signature]
        if len(options) != 1:
            raise ValueError('Expected one RealityKit declaration for ' + signature)
        row, = options
        floor = row['introduced'] if row['status'] == 'introduced-later' else None
        roles = {'call'} if kind != 'property' else {'get', 'set'} if '{ get set }' in signature else {'get'}
        if roles != set(links):
            raise ValueError('Incomplete RealityKit projection for ' + name)
        imports = {role: dict(method=token, entryPoint='@' + token + '@') for role, token in links.items()}
        entry = dict(module='RealityKit', name=name, id=row['id'], status='swift-wrapper',
                     managed='SwiftBindings.RealityKit.' + member, imports=imports)
        emitter.report.append(entry)
        for token in links.values():
            body = bodies.pop(token, '')
            if (body.count('public func ' + token + '(') != 1 or managed.count('@' + token + '@') != 1
                    or managed.count('/*guard:' + token + '*/') != 1):
                raise ValueError('Missing RealityKit wrapper or guard ' + token)
            emitter.wrappers[len(emitter.swift)] = token, entry, floor
            emitter.swift.append(body)
    if bodies:
        raise ValueError('Unexpected RealityKit wrappers in ' + stem)
