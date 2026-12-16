"""Verify cross-framework RealityKit mesh dispatch against Swift's emitted calls."""
import re
import subprocess


def canonical(name):
    # The ABI preserves RealityKit for types now owned by RealityFoundation.
    # Preserve the cross-import overlay, parameter labels and async/throws.
    return (name.replace('(extension in RealityKit):', '')
                .replace('(extension in RealityFoundation):', '')
                .replace('RealityFoundation.', 'RealityKit.')
                .replace('.__allocating_init(', '.init('))


def mesh_calls(functions, linked, rows):
    checks, symbols = [], set()
    for row in rows:
        if row['module'] != 'RealityKit' or row['status'] not in ('swift-wrapper', 'swift-async'):
            continue
        name = row['name']
        if name not in ('MeshResource.ShapeExtrusionOptions.chamferProfile',
                        'MeshResource.init(extruding:extrusionOptions:)') and not (
                name in ('MeshResource.init(from:)', 'ShapeResource.generateStaticMesh(from:)') and 'ARKit' in row['id']):
            continue
        key = 'RealityKit:' + row['id']
        roles = {'get', 'set'} if name.endswith('.chamferProfile') else {'call'}
        if not row['id'].startswith('s:') or set(row.get('imports', {})) != roles:
            raise ValueError('Missing mesh entry for ' + key)
        for role, link in row['imports'].items():
            entry = link['entryPoint']
            if entry not in functions or entry not in linked:
                raise ValueError('Missing compiled mesh wrapper for ' + key)
            pending, visited, candidates = [entry], set(), []
            while pending:
                body = pending.pop()
                if body in visited:
                    continue
                visited.add(body)
                for target in re.findall(r' = function_ref @(\$s\S+) : ', functions[body]):
                    if target.startswith(entry) and target in functions:
                        pending.append(target)
                    elif target.startswith(('$s17RealityFoundation', '$s10RealityKit')):
                        candidates.append((body, target))
            expected = '$s' + row['id'][2:]
            if role != 'call':
                if not expected.endswith('vp'):
                    raise ValueError('Unexpected mesh property ID ' + key)
                expected = expected[:-1] + ('g' if role == 'get' else 's')
            checks.append((key, role, entry, expected, candidates))
            symbols.add(expected)
            symbols.update(target for _, target in candidates)
    if not checks:
        return {}
    symbols = sorted(symbols)
    demangled = subprocess.check_output(['xcrun', 'swift-demangle', '--compact', *symbols], text=True).splitlines()
    if len(symbols) != len(demangled) or any(n.startswith('$s') for n in demangled):
        raise ValueError('Could not resolve RealityKit mesh signatures')
    signatures = dict(zip(symbols, map(canonical, demangled)))
    verified = {}
    for key, role, entry, expected, candidates in checks:
        matches = [(body, call) for body, call in candidates if signatures[expected] == signatures[call]]
        if len(matches) != 1:
            raise ValueError(f'Unexpected mesh dispatch for {key} {role} in {entry}: {matches}')
        body, call = matches[0]
        verified.setdefault(key, {'meshCalls': {}})['meshCalls'][role] = dict(
            entryPoint=entry, body=body, call=call, signature=signatures[call])
    return verified
