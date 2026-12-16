"""Pair each JSON proxy with the concrete SDK coding requirement it invokes."""
import re

from event_audit import demangle


def coding_calls(sil, functions, linked, rows):
    selected = [row for row in rows if row.get('coding') in ('EncodeJson', 'DecodeJson')]
    if not selected:
        return {}
    # Follow each conformance's witness thunk into its local Payload body.
    witnesses = re.findall(r'^  method #(Encodable\.encode|Decodable\.init!allocator): .*? : @(\$s\S+)', sil, re.M)

    def calls(function):
        return re.findall(r' = function_ref @(\$s\S+) : ', functions.get(function, ''))

    verified = {}
    for row in selected:
        key = row['module'] + ':' + row['id']
        entry = row['imports']['call']['entryPoint']
        if not row['id'].startswith('s:') or entry not in linked or entry not in functions:
            raise ValueError('Missing compiled Swift coding wrapper for ' + key)
        encode = row['coding'] == 'EncodeJson'
        kind = 'Encodable.encode' if encode else 'Decodable.init!allocator'
        expected = '$s' + row['id'][2:]
        if not encode:
            expected = expected[:-1] + 'C'
        matches = [name for requirement, name in witnesses if requirement == kind and name.startswith(entry)]
        if len(matches) != 1:
            raise ValueError('Missing or ambiguous coding witness for ' + key)
        witness, = matches
        bodies = [f for f in calls(witness) if f.startswith(entry) and f in functions]
        if len(bodies) != 1:
            raise ValueError('Missing or ambiguous coding body for ' + key)
        body, = bodies
        targets = [c for c in calls(body) if not c.startswith(entry)]
        if len(targets) != 1:
            raise ValueError('Missing or ambiguous SDK coding method for ' + key)
        callee, = targets
        verified[key] = dict(entryPoint=entry, witness=witness, body=body, callee=callee, requirement=expected)
    symbols = sorted({item[field] for item in verified.values() for field in ('callee', 'requirement')})
    names = demangle(symbols)
    for key, item in verified.items():
        # SwiftUI may emit a protocol conformance in an extension on the same type.
        signature = names[item['callee']].replace('(extension in SwiftUI):SwiftUI.', 'SwiftUI.')
        if signature != names[item['requirement']]:
            raise ValueError('Wrong Swift coding requirement for ' + key)
        item['signature'] = signature
    return verified
