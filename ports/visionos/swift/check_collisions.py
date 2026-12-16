"""Identify which public Spatial initializer each colliding Swift call actually uses."""
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import tempfile

from build_platform import BRIDGE, OUTPUT
from generate import exported
from symbols import MINIMUM, TARGETS, Target


def constructor(identifier):
    # C functions imported as Swift initializers have no Swift constructor ID.
    if identifier.startswith('s:') and identifier.endswith('cfc'):
        return '$s' + identifier[2:-1] + 'C'


def inspect_calls(rows, inventory, functions, linked):
    """Report evidence without assigning a second binding or changing coverage."""
    declarations = {r['id']: r for r in inventory if r['kind'] == 'init'}
    entries = [r for r in rows if r['module'] == 'Spatial' and r['id'] in declarations]
    report = {}
    for row in entries:
        if row['status'] != 'name-collision':
            continue
        identifier = row['id']
        source = declarations[identifier]
        result = dict(name=row['name'], declaration=source['declaration'], outcome='unresolved')
        report['Spatial:' + identifier] = result
        peers = [other for other in entries if other['status'] == 'swift-wrapper' and
                 other['name'] == row['name'] and
                 declarations[other['id']]['parameters'] == source['parameters']]
        if len(peers) != 1:
            result['reason'] = 'No unique managed overload with the same Swift parameters'
            continue
        peer, = peers
        entry = peer['imports']['call']['entryPoint']
        if entry not in functions or entry not in linked:
            raise ValueError('Missing compiled wrapper for Spatial:' + peer['id'])
        result.update(peer='Spatial:' + peer['id'], managed=peer['managed'], entryPoint=entry,
                      peerDeclaration=declarations[peer['id']]['declaration'])
        calls = re.findall(r' = function_ref @(\$s\S+) : ', functions[entry])
        candidates = {constructor(key): key for key in (identifier, peer['id']) if constructor(key)}
        matches = [call for call in calls if call in candidates]
        if len(matches) != 1:
            result['reason'] = 'Expected one direct Swift constructor call'
            continue
        call, = matches
        result.update(call=call, outcome='pending-symbol' if candidates[call] == identifier else 'mapped-symbol')
    return report


def audit(target, folder):
    data = json.loads((folder / 'swift-bound.json').read_bytes())
    if (data['target'], data['sdk']) != (target.triple, target.sdk_version):
        raise ValueError('Rebuild Swift bindings for ' + target.rid)
    with tempfile.TemporaryDirectory() as temp:
        sil = Path(temp) / 'Bindings.sil'
        subprocess.run(['xcrun', 'swiftc', '-module-name', BRIDGE, *target.flags, '-parse-as-library',
                        '-emit-silgen', '-o', sil, folder / 'Bindings.swift'], check=True)
        functions = dict(re.findall(r'^sil [^\n]*?@(\$s\S+) : [^\n]*\{\n(.*?)^\} // end sil function ',
                                    sil.read_text(), re.S | re.M))
    return inspect_calls(data['symbols'], target.inspect('Spatial'), functions, exported(folder / 'libSwiftBindings.a'))


if __name__ == '__main__':
    targets = {}
    for rid in TARGETS:
        target = Target(rid, MINIMUM)
        results = audit(target, OUTPUT / rid)
        print(rid, dict(Counter(r['outcome'] for r in results.values())))
        targets[rid] = dict(sdk=target.sdk_version, triple=target.triple, initializers=results)
    path = OUTPUT / 'spatial-initializers.json'
    path.write_text(json.dumps(targets, indent=2, sort_keys=True) + '\n')
    print(path)
