"""Use one managed surface where separate Swift SDKs export different overloads."""
import json
from symbols import Target, TARGETS


def signatures(rows):
    result = {}
    for row in rows:
        if row['status'] not in ('available', 'introduced-later'):
            continue
        value = tuple(row.get(k) for k in ('name', 'declaration', 'kind', 'status', 'introduced', 'result',
                                           'parameters', 'generic', 'async', 'throws'))
        key = row['id']
        # A Clang selector can expose both async and completion-handler forms.
        result.setdefault(key, set()).add(json.dumps(value, sort_keys=True))
    return result


def matching(left, right):
    a, b = signatures(left), signatures(right)
    return {key for key in a.keys() & b.keys() if a[key] == b[key]}


def differences(left, right):
    # Retain every imported form. Restrict the list to public, eligible signatures.
    a, b = signatures(left), signatures(right)
    notes = {}
    for key in a.keys() | b.keys():
        current, peer = a.get(key, set()), b.get(key, set())
        if current != peer or len(current) > 1:
            issue = ('overloads' if current == peer else 'signature' if current and peer
                     else 'current-only' if current else 'other-only')
            notes[key] = dict(reason=issue, current=sorted(json.loads(s)[1] for s in current),
                              other=sorted(json.loads(s)[1] for s in peer))
    return notes


def paired(target, name, rows, reports=None):
    rid, = [rid for rid in TARGETS if rid != target.rid]
    other = Target(rid, target.minimum)
    if other.sdk_version != target.sdk_version:
        raise ValueError('Target SDK versions differ for ' + name)
    peer = other.inspect(name)
    if reports is not None:
        reports[name] = dict(current=target.rid, other=rid, declarations=differences(rows, peer))
    return matching(rows, peer)


def missing_reason(key, differences):
    # Coverage also indexes cross-module extensions. A member that never
    # entered the primary-module comparison is not a target conflict.
    if differences.get(key, {}).get('reason') in ('current-only', 'signature'):
        return 'different-target-declaration'
    return 'outside-primary-module'
