"""Identify alternate Swift spellings for an imported Objective-C selector."""


def renamed(rows):
    canonical = {r['id']: r for r in rows if r['id'].startswith('c:objc(')
                 and '::SYNTHESIZED::' not in r['id']
                 and r['status'] in ('available', 'introduced-later')}
    found = {}
    for row in rows:
        selector, separator, owner = row['id'].partition('::SYNTHESIZED::')
        if not separator or not selector.startswith('c:objc(') or not selector.startswith(owner + '('):
            continue
        if selector not in canonical:
            # A class factory may be imported as a convenience initializer and
            # collapsed into an instance initializer with the same signature.
            if row['kind'] == 'init' and selector.startswith(owner + '(cm)'):
                alternatives = [s for s, r in canonical.items() if s.startswith(owner + '(im)')
                                and r['kind'] == 'init' and r['path'][:-1] == row['path'][:-1]
                                and r['parameters'] == row['parameters'] and r['name'] != row['name']]
                if len(alternatives) == 1:
                    found[row['id']] = alternatives[0]
            continue
        peer = canonical[selector]
        if (row['kind'] == peer['kind'] and row['path'][:-1] == peer['path'][:-1] and
                row['name'] != peer['name']):
            found[row['id']] = selector
    return found
