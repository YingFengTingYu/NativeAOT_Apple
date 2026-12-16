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


def compare(previous, current):
    catalog.validate(previous)
    catalog.validate(current)
    catalog.same_surface(previous, current)
    before, after = previous['members'], current['members']
    gained, losses = Counter(), []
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
            if target['status'] == 'pending':
                continue
            updated = new['targets'][rid]
            label = f'{rid} {key}'
            if updated['status'] == 'pending':
                losses.append(f'{label} became pending')
                continue
            removed = exports(target['detail']) - exports(updated['detail'])
            if removed:
                losses.append(f'{label} lost exports {sorted(removed)}')
            now = requirements(updated)
            for role, version in requirements(target).items():
                if role not in now:
                    losses.append(f'{label} lost {role}')
                elif now[role] > version:
                    losses.append(f'{label} requires a later OS for {role}')
    if losses:
        raise ValueError('Binding regressions\n' + '\n'.join(sorted(losses)))
    return gained


def check(previous, current):
    settings = set()
    for scope, load in [('host', lambda p: catalog.load(p / 'host/coverage.json')),
                        ('swift', catalog.load_swift), ('headers', catalog.load_headers)]:
        old, new = load(previous), load(current)
        settings.add((new['sdk'], new['minimum']))
        if len(settings) != 1:
            raise ValueError('Inconsistent SDK or deployment target across audit reports')
        counts = compare(old, new)
        print(f"{scope} {new['total'] - new['pending']}/{new['total']}, "
              f"{sum(counts.values())} new mappings {dict(sorted(counts.items()))}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('current', type=Path)
    args = parser.parse_args()
    try:
        check(args.previous, args.current)
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, str(error) + '\n')
