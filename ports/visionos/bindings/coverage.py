#!/usr/bin/env python3
"""Report generated member coverage and detect lost public selectors after an SDK update."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from generate import MODULES
from lifecycle import lifecycle
from surface import OUTPUT

MEMBERS = {'method', 'type.method', 'property', 'type.property'}


def coverage(directory):
    bound = json.loads((directory / 'bound.json').read_text())
    summary, missing, found = {}, {}, {}
    for module in MODULES:
        inventory = json.loads((directory / (module + '.json')).read_text())
        counts = Counter()
        for row in inventory['symbols']:
            if row['kind'] not in MEMBERS:
                continue
            symbol, name = row['id'], row['name']
            if (name in ('NSDictionary.dictionaryWithObjectsAndKeys:', 'NSPredicate.predicateWithFormat:')
                    or name.startswith('NSAttributedString.localizedAttributedStringWithFormat:')):
                if '...' not in row['declaration']:
                    raise ValueError('Expected a variadic declaration in the public header: ' + name)
            if '...' in row['declaration'] and name != 'NSPredicate.predicateWithFormat:' and symbol in bound:
                raise ValueError('Variadic selector has no tested argument adapter: ' + name)
            if row['status'] in ('available', 'introduced-later') and bound.get(symbol) == name:
                counts['generated' if row['status'] == 'available' else 'generated-later'] += 1
                found[symbol] = name
            elif row['status'] not in ('available', 'introduced-later'):
                counts[row['status']] += 1
            else:
                reason = 'owner-outside-binding-set' if name.partition('.')[0] not in MODULES[module] else 'not-generated'
                counts[reason if row['status'] == 'available' else 'introduced-later'] += 1
                missing[symbol] = {'module': module, 'name': name, 'kind': row['kind'], 'reason': reason,
                                   'status': row['status'], 'introduced': row.get('introduced')}
        total = counts['generated'] + counts['not-generated'] + counts['owner-outside-binding-set']
        summary[module] = {'sdk': inventory['sdk'], 'minimum': inventory['minimum'],
                           'available': total, 'public': total + counts['introduced-later'] + counts['generated-later'],
                           'bound': counts['generated'] + counts['generated-later'], 'counts': dict(counts)}
        print(f"{module}: {counts['generated']}/{total} available Objective-C members generated")
    if found != bound:
        raise ValueError('Generated bindings outside the available symbol inventory: ' + str(bound.keys() - found.keys()))
    report = {'frameworks': summary, 'notGenerated': missing}
    (directory / 'coverage.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    return bound


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, help='Previous pack bound.json from before the SDK change')
    args = parser.parse_args()
    current = coverage(OUTPUT)
    lifecycle(OUTPUT)
    if args.baseline:
        previous = json.loads(args.baseline.read_text())
        lost = {name for key, name in previous.items() if current.get(key) != name}
        if lost:
            sys.exit('Removed or renamed selectors: ' + ', '.join(sorted(lost)))
        print(f'Preserved {len(previous)} baseline members')
