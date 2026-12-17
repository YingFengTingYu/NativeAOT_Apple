"""Verify the exact ComponentSet overload reached from each exported Swift entry."""
import re

from event_audit import demangle
from reality_components import MEMBERS
from typed_components import PROPERTIES, abi_signature


def component_signatures(symbols):
    # Moved nested types also carry this qualifier inside inout and range arguments.
    return {k: v.replace('(extension in RealityFoundation):', '') for k, v in demangle(sorted(symbols)).items()}


def component_calls(functions, linked, rows):
    names = {'Entity.ComponentSet.' + suffix for suffix, _, _, _ in MEMBERS}
    names.update(PROPERTIES)
    paths = {}
    symbols = set()
    for row in rows:
        if row['module'] != 'RealityKit' or row['name'] not in names or row['status'] != 'swift-wrapper':
            continue
        key = 'RealityKit:' + row['id']
        for role, link in row['imports'].items():
            entry = link['entryPoint']
            if not row['id'].startswith('s:') or entry not in linked or entry not in functions:
                raise ValueError('Missing compiled component wrapper for ' + key)
            target = '$s' + row['id'][2:]
            if '.subscript(' in row['name']:
                if not target.endswith('ip'):
                    raise ValueError('Expected a component subscript ' + key)
                target = target[:-1] + ('s' if role == 'set' else 'g')
            # A generic helper opens the existential for set<T>. Only examine
            # nested helpers reachable from this particular export.
            queue, visited, calls = [entry], set(), []
            while queue:
                body = queue.pop()
                if body in visited:
                    continue
                visited.add(body)
                for callee in re.findall(r' = function_ref @(\$s\S+) : ', functions[body]):
                    if callee.startswith(entry) and callee in functions:
                        queue.append(callee)
                    elif 'Reality' in callee and ('ComponentSet' in callee or 'Observable' in callee and 'Components' in callee):
                        calls.append((body, callee))
                        symbols.add(callee)
            symbols.add(target)
            paths[key, role] = entry, target, calls, row.get('managed', '').split('.')[-1]
    if not paths:
        return {}
    signatures = component_signatures(symbols)
    verified = {}
    for (key, role), (entry, target, calls, member) in paths.items():
        expected = abi_signature(member, signatures[target])
        matches = [(body, callee) for body, callee in calls if signatures[callee] == expected]
        if len(matches) != 1:
            raise ValueError(f'Component overload mismatch for {key} {role} in {entry}: {calls}')
        body, callee = matches[0]
        verified.setdefault(key, {'componentCalls': {}})['componentCalls'][role] = dict(
            entryPoint=entry, body=body, callee=callee, signature=signatures[callee], target=target)
    return verified
