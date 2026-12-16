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


def storage_probe(row, index):
    """Construct only simple public memberwise signatures, never insert arbitrary declarations."""
    match = re.fullmatch(r'([A-Za-z]\w*)\.init\(((?:[a-z]\w*:)*)\)', row['name'])
    params = row['parameters']
    if not match or not all(re.fullmatch(r'[A-Za-z]\w*', t) for t in params):
        return None
    owner, names = match.groups()
    labels = names.split(':')[:-1]
    if len(labels) != len(params):
        return None
    arguments = ', '.join(f'_ value{i}: {t}' for i, t in enumerate(params))
    values = ', '.join(f'{label}: value{i}' for i, label in enumerate(labels))
    return f'public func storageProbe{index}({arguments}) -> {owner} {{ {owner}({values}) }}'


def storage_evidence(body, owner, count):
    """Recognize the unoptimized constructor result, not just an instruction anywhere in SIL."""
    code = [line.partition('//')[0].strip() for line in body.splitlines()]
    ops = [line for line in code if line and not line.startswith(('bb0(', 'debug_value '))]
    if count:
        fields = ', '.join('%' + str(i) for i in range(count))
        if len(ops) == 2 and re.fullmatch(r'%\d+ = struct \$' + re.escape(owner) + r' \(' + fields + r'\)', ops[0]):
            if ops[1] == 'return ' + ops[0].split()[0]:
                return 'memberwise'
    else:
        # Follow the generated zero assignment through the same address to its return.
        pattern = (r'(?P<box>%\d+) = alloc_box .*?\n'
                   r'(?P<root>%\d+) = mark_uninitialized \[rootself\] (?P=box)\n'
                   r'(?P<borrow>%\d+) = begin_borrow \[var_decl\] (?P=root)\n'
                   r'(?P<address>%\d+) = project_box (?P=borrow), 0\n'
                   r'(?P<zero>%\d+) = builtin "zeroInitializer"\(\) : \$' + re.escape(owner) + r'\n'
                   r'(?P<write>%\d+) = begin_access \[modify\] \[unknown\] (?P=address)\n'
                   r'assign (?P=zero) to (?P=write)\nend_access (?P=write)\n'
                   r'(?P<result>%\d+) = load \[trivial\] (?P=address)\n'
                   r'end_borrow (?P=borrow)\ndestroy_value (?P=root)\nreturn (?P=result)')
        if re.fullmatch(pattern, '\n'.join(ops)):
            return 'zero-initialized'
    return 'unresolved'


def quaternion_store(body):
    """The imported union writes through an address cast. Follow the input to the result."""
    lines = [l.partition('//')[0].strip() for l in body.splitlines()]
    executable = '\n'.join(l for l in lines if l and not l.startswith(('[global:', 'debug_value ')))
    return bool(re.fullmatch(
        r'bb0\((?P<input>%\d+) : \$simd_quatd\):\n'
        r'(?P<root>%\d+) = alloc_stack \[var_decl\] \$Rotation3D\n'
        r'(?P<ptr>%\d+) = unchecked_addr_cast (?P=root) to \$\*simd_quatd\n'
        r'store (?P=input) to (?P=ptr)\n(?P<value>%\d+) = load (?P=root)\n'
        r'dealloc_stack (?P=root)\nreturn (?P=value)', executable))


def inspect_storage(target, report, inventory):
    # Only a temporary SIL probe. No object, Swift module or SDK replacement
    # is built. Load public Clang declarations without the Swift extensions
    # which shadow the compiler-synthesized initializers.
    from spatial_storage import QUATERNION
    quaternion = 'Spatial:' + QUATERNION
    declarations = {'Spatial:' + r['id']: r for r in inventory if r['kind'] == 'init'}
    probes = {}
    for key, result in report.items():
        if 'peer' not in result and key != quaternion:
            continue
        source = storage_probe(declarations[key], len(probes))
        if source:
            probes[key] = (source, result)
    if not probes:
        return
    with tempfile.TemporaryDirectory() as temp:
        swift = Path(temp) / 'Storage.swift'
        swift.write_text('import simd\n' + ''.join(f'@available(visionOS {target.sdk_version}, *)\n{source}\n'
                                 for source, _ in probes.values()))
        command = ['xcrun', 'swiftc', '-module-name', 'Spatial', '-import-underlying-module',
                   *target.flags, '-parse-as-library']
        sil = subprocess.check_output([*command, '-emit-silgen', swift], text=True)
        if quaternion in probes:
            optimized = subprocess.check_output([*command, '-O', '-emit-sil', swift], text=True)
    functions = dict(re.findall(r'^sil [^\n]*?@(\$s\S+) : [^\n]*\{\n(.*?)^\} // end sil function ',
                                sil, re.S | re.M))
    for index, (key, (_, result)) in enumerate(probes.items()):
        wrapper = 'storageProbe' + str(index)
        entries = [v for k, v in functions.items() if k.startswith('$s7Spatial' + str(len(wrapper)) + wrapper)]
        candidates = {constructor(declarations[k]['id']): k for k in (key, result.get('peer')) if k}
        calls = [call for body in entries for call in re.findall(r' = function_ref @(\$s\S+) : ', body)
                 if call in functions and call in candidates]
        if len(entries) != 1 or len(calls) != 1:
            result['storageProbe'] = dict(outcome='unresolved')
            continue
        call, = calls
        row = declarations[candidates[call]]
        owner = row['name'].partition('.')[0]
        outcome = storage_evidence(functions[call], owner, len(row['parameters']))
        if key == quaternion:
            # The unoptimized call must select the exact constructor above.
            # The optimized wrapper must store the untouched input in the result.
            bodies = re.findall(r'^sil [^\n]*?@\$s7Spatial' + str(len(wrapper)) + wrapper +
                                r'y\S+ : [^\n]*\{\n(.*?)^\} // end sil function ', optimized, re.S | re.M)
            outcome = 'quaternion-store' if len(bodies) == 1 and quaternion_store(bodies[0]) else 'unresolved'
        result['storageProbe'] = dict(outcome=outcome, symbol=candidates[call], call=call)


def audit(target, folder):
    data = json.loads((folder / 'swift-bound.json').read_bytes())
    if (data['target'], data['sdk']) != (target.triple, target.sdk_version):
        raise ValueError('Rebuild Swift bindings for ' + target.rid)
    with tempfile.TemporaryDirectory() as temp:
        sil = Path(temp) / 'Bindings.sil'
        compile_target = target
        if any('spatialInit' in row for row in data['symbols']):
            from spatial_storage import bridge_target
            compile_target = bridge_target(target, Path(temp), data['symbols'])
        subprocess.run(['xcrun', 'swiftc', '-module-name', BRIDGE, *compile_target.flags, '-parse-as-library',
                        '-emit-silgen', '-o', sil, folder / 'Bindings.swift'], check=True)
        source = sil.read_text()
        functions = dict(re.findall(r'^sil [^\n]*?@(\$s\S+) : [^\n]*\{\n(.*?)^\} // end sil function ',
                                    source, re.S | re.M))
    inventory = target.inspect('Spatial')
    report = inspect_calls(data['symbols'], inventory, functions, exported(folder / 'libSwiftBindings.a'))
    inspect_storage(target, report, inventory)
    if any('spatialInit' in row for row in data['symbols']):
        from spatial_storage import verify_pairs
        proofs = verify_pairs(target, data['symbols'], inventory, source, functions, exported(folder / 'libSwiftBindings.a'))
        for key, proof in proofs.items():
            if 'peer' not in proof:
                report[key] = dict(outcome='storage-binding', storageProbe=proof['storage'], stored=proof)
            elif proof['origin'] == 'storage':
                report[key] = dict(outcome='separate-bindings', storageProbe=proof['storage'],
                                   stored=proof, other=proofs[proof['peer']])
    return report


if __name__ == '__main__':
    targets = {}
    for rid in TARGETS:
        target = Target(rid, MINIMUM)
        results = audit(target, OUTPUT / rid)
        print(rid, dict(Counter(r['outcome'] for r in results.values())))
        print(rid, 'Clang storage', dict(Counter(r.get('storageProbe', {}).get('outcome', 'unresolved')
                                                for r in results.values())))
        targets[rid] = dict(sdk=target.sdk_version, triple=target.triple, initializers=results)
    path = OUTPUT / 'spatial-initializers.json'
    path.write_text(json.dumps(targets, indent=2, sort_keys=True) + '\n')
    print(path)
