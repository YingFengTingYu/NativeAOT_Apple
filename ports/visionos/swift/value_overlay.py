"""Read nominal types from a framework's declared Swift cross-import overlay."""

import json
from pathlib import Path
import re


def module_name(name, companion):
    return f'_{name}_{companion}'


def load(target, folder, name, companion):
    sdk = Path(target.flags[target.flags.index('-sdk') + 1])
    modules = sdk / 'System/Library/Frameworks' / (name + '.framework') / 'Modules'
    declaration = modules / (name + '.swiftcrossimport') / (companion + '.swiftoverlay')
    overlay = module_name(name, companion)
    names = re.findall(r'^\s*-\s*name:\s*(\w+)\s*$', declaration.read_text(), re.M)
    if names != [overlay]:
        raise ValueError(f'Review cross-import of {name} and {companion}: {names}')
    graph = json.loads((folder / f'{overlay}@{name}.symbols.json').read_text())
    if graph['module']['name'] != name:
        raise ValueError('Unexpected symbol graph for ' + overlay)
    return graph


def select(primary, overlay):
    # Retain each root's nominal types and their direct members. Extensions
    # on third party receivers require a separate receiver projection.
    known = {r['id'] for r in primary}
    owners = {tuple(r['path']) for r in overlay if r['kind'] in ('class', 'struct', 'enum')
              and not r['generic'] and not r['view'] and r['status'] in ('available', 'introduced-later')}
    if not owners:
        raise ValueError('No concrete types in the selected Swift cross-import')
    result = list(primary)
    for row in overlay:
        path = tuple(row['path'])
        if row['id'] in known or (path not in owners and path[:-1] not in owners):
            continue
        known.add(row['id'])
        result.append(row)
    return result
