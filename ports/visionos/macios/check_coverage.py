"""Compare per-target bindings in two audited reports for the same Xcode SDK."""
import argparse
from collections import Counter
from pathlib import Path
import re

import catalog


def floor(version):
    if not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+(?:\.\d+)?', version):
        raise ValueError(f'Invalid platform version {version!r}')
    return tuple(map(int, (version + '.0').split('.')[:3]))


def corrected_ray_constructor(before, after, key, rid):
    """Check the old normalized API under the Swift overlay ID it actually calls.

    Older reports attributed that wrapper to the same-signature Clang memberwise
    initializer. Require both operations, exact peer IDs and bidirectional proof.
    """
    old = before[key]['targets'][rid]
    raw = after[key]['targets'][rid]
    owner = before[key]['name'].partition('.')[0]
    if owner not in ('Ray3D', 'Ray3DFloat'):
        return None
    prefix = 'Spatial:s:So' + str(len('SP' + owner)) + 'SP' + owner + 'a'
    if not key.startswith(prefix + '6origin9direction') or not key.endswith('tcfc'):
        return None
    peer = prefix + '7SpatialE' + key[len(prefix):]
    previous = before.get(peer, {}).get('targets', {}).get(rid, {})
    updated = after.get(peer, {}).get('targets', {}).get(rid, {})
    proof = raw.get('spatialCall', {})
    overlay = updated.get('spatialCall', {})
    stem = 'SwiftBindings.Spatial.' + owner + '.'
    if (old.get('detail') != stem + 'CreateOriginDirection' or 'spatialCall' in old or
            (previous.get('status'), previous.get('detail')) != ('pending', 'name-collision') or
            raw.get('detail') != stem + 'CreateStored' or raw.get('status') != 'swift-wrapper' or
            updated.get('status') != 'swift-wrapper' or updated.get('detail') != old['detail'] or
            proof.get('origin') != 'storage' or proof.get('peer') != peer or
            proof.get('storage', {}).get('outcome') != 'memberwise' or proof['storage'].get('symbol') != key or
            overlay.get('origin') != 'overlay' or overlay.get('peer') != key or
            overlay.get('target') != '$s' + peer.split(':', 2)[2][:-1] + 'C'):
        return None
    return updated


def new_host_imports(previous, current, old_swift, new_swift, modules):
    """Require exact Swift evidence for additions to existing Clang host frameworks."""
    eligible = set()
    existing = catalog.swift_graphs(old_swift['members'])
    for key in current['members'].keys() - previous['members'].keys():
        host = current['members'][key]
        row = new_swift['members'].get(key)
        if not row or key in old_swift['members']:
            continue
        if host['module'] in existing:
            if not catalog.new_reexport(row, existing, modules):
                continue
        elif host['module'] not in modules:
            continue
        if (any(host[k] != row[k] for k in ('module', 'name')) or
                host['targets'].keys() != row['targets'].keys()):
            continue
        if all(item['status'] == row['targets'][rid]['status'] and
               item.get('declaration') == row['targets'][rid].get('declaration') and
               item['detail'] == row['targets'][rid]['detail']
               for rid, item in host['targets'].items()):
            eligible.add(key)
    return eligible


def compare(previous, current, *, verified_host_imports=(), allow_new_header_frameworks=False, allow_new_header_fields=(), allow_new_header_members=(), allow_new_swift_frameworks=(),
            allow_new_host_frameworks=()):
    catalog.validate(previous)
    catalog.validate(current)
    catalog.same_surface(previous, current, allow_new_header_frameworks=allow_new_header_frameworks, allow_new_header_fields=allow_new_header_fields, allow_new_header_members=allow_new_header_members,
                         allow_new_swift_frameworks=allow_new_swift_frameworks,
                         allow_new_host_frameworks=allow_new_host_frameworks,
                         verified_host_imports=verified_host_imports)
    before, after = previous['members'], current['members']
    gained = Counter(after[key]['module'] for key in after.keys() - before.keys() if not catalog.pending(after[key]))
    losses = []
    minimum = floor(previous['minimum'])

    def exports(detail):
        return {detail} if isinstance(detail, str) else set(detail)

    def requirements(t):
        # Per-accessor availability is authoritative for a later setter.
        if t.get('accessors'):
            return {role: max(minimum, floor(version)) if version else minimum
                    for role, version in t['accessors'].items()}
        return {'member': max(minimum, floor(t['requires'])) if t.get('requires') else minimum}

    for key, old in before.items():
        new = after[key]
        if catalog.pending(old) and not catalog.pending(new):
            gained[new['module']] += 1
        for rid, target in old['targets'].items():
            updated = new['targets'][rid]
            label = f'{rid} {key}'
            # The SDK and deployment floor are identical. A change in
            # public access needs review even if the import still exists.
            before_kind = target.get('access', {}).get('kind')
            after_kind = updated.get('access', {}).get('kind')
            if before_kind != after_kind and (before_kind or target['status'] != 'pending'):
                losses.append(f'{label} changed access restriction from {before_kind} to {after_kind}')
            if target['status'] == 'pending':
                continue
            if updated['status'] == 'pending':
                losses.append(f'{label} became pending')
                continue
            if target.get('specialization') != updated.get('specialization'):
                losses.append(f'{label} changed generic specialization')
            if updated['detail'] != target['detail']:
                original = corrected_ray_constructor(before, after, key, rid)
                if original is not None:
                    for role, version in requirements(target).items():
                        if role not in requirements(updated) or requirements(updated)[role] > version:
                            losses.append(f'{label} requires a later OS for storage {role}')
                    updated = original
            removed = exports(target['detail']) - exports(updated['detail'])
            if removed:
                losses.append(f'{label} lost exports {sorted(removed)}')
            # Bridge functions may be renamed on regeneration. Keep the native
            # overload stable even when distinct overloads share a C# name.
            if 'modifierCall' in target:
                expected = target['modifierCall'].get('swiftModifier')
                if not expected or updated.get('modifierCall', {}).get('swiftModifier') != expected:
                    losses.append(f'{label} lost SwiftUI modifier dispatch')
            if 'compositorCalls' in target:
                expected = target['compositorCalls']
                actual = updated.get('compositorCalls', {})
                if any(actual.get(role, {}).get('target') != proof['target'] for role, proof in expected.items()):
                    losses.append(f'{label} lost Compositor Services dispatch')
            if 'sceneCalls' in target:
                # Scene methods and indexer accessors have separate native signatures.
                expected = target['sceneCalls']
                actual = updated.get('sceneCalls', {})
                if not expected or any(not proof.get('signature') or
                                       actual.get(role, {}).get('signature') != proof['signature']
                                       for role, proof in expected.items()):
                    losses.append(f'{label} lost RealityKit scene dispatch')
            now = requirements(updated)
            for role, version in requirements(target).items():
                if role not in now:
                    losses.append(f'{label} lost {role}')
                elif now[role] > version:
                    losses.append(f'{label} requires a later OS for {role}')
    if losses:
        raise ValueError('Binding regressions\n' + '\n'.join(sorted(losses)))
    return gained


def check(previous, current, *, allow_new_header_frameworks=False, allow_new_header_fields=(), allow_new_header_members=(), allow_new_swift_frameworks=(),
          allow_new_host_frameworks=()):
    settings = set()
    for scope, load in [('host', lambda p: catalog.load(p / 'host/coverage.json')),
                        ('swift', catalog.load_swift), ('headers', catalog.load_headers)]:
        old, new = load(previous), load(current)
        settings.add((new['sdk'], new['minimum']))
        if len(settings) != 1:
            raise ValueError('Inconsistent SDK or deployment target across audit reports')
        verified = ()
        if scope == 'host' and allow_new_swift_frameworks:
            verified = new_host_imports(old, new, catalog.load_swift(previous),
                                        catalog.load_swift(current), allow_new_swift_frameworks)
        counts = compare(old, new, verified_host_imports=verified, allow_new_header_frameworks=allow_new_header_frameworks, allow_new_header_fields=allow_new_header_fields, allow_new_header_members=allow_new_header_members,
                         allow_new_swift_frameworks=allow_new_swift_frameworks,
                         allow_new_host_frameworks=allow_new_host_frameworks)
        if new['total'] > old['total']:
            added = new['members'].keys() - old['members'].keys()
            print(f'Additional public {scope} symbols', dict(sorted(Counter(new['members'][k]['module'] for k in added).items())))
        print(f"{scope} {new['total'] - new['pending']}/{new['total']}, "
              f"{sum(counts.values())} new mappings {dict(sorted(counts.items()))}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('current', type=Path)
    parser.add_argument('--allow-new-header-frameworks', action='store_true',
                        help='Allow new header frameworks while checking all earlier symbols')
    parser.add_argument('--allow-new-header-members', dest='header_members', action='append', default=[],
                        help='Expand an enum-only module or add a named public header import (umbrella:source)')
    parser.add_argument('--allow-new-header-fields', dest='header_fields', action='append', default=[],
                        help='Add the first audited global variables of a named enum-only framework (repeatable)')
    parser.add_argument('--allow-new-host-framework', dest='host_frameworks', action='append', default=[],
                        help='Include a new host framework by exact name (repeatable)')
    parser.add_argument('--allow-new-swift-framework', dest='swift_frameworks', action='append', default=[],
                        help='Include this new Swift framework when comparing inventories (repeatable)')
    args = parser.parse_args()
    try:
        check(args.previous, args.current, allow_new_header_frameworks=args.allow_new_header_frameworks, allow_new_header_fields=args.header_fields, allow_new_header_members=args.header_members,
              allow_new_swift_frameworks=args.swift_frameworks,
              allow_new_host_frameworks=args.host_frameworks)
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, str(error) + '\n')
