"""Classify public call restrictions consistently across the host audit and offline catalog."""

INVALID_INIT = 'Foundation:c:objc(cs)NSNotification(im)init'


def breakdown(doc):
    """Count each symbol once, retaining gaps on any applicable target."""
    counts = dict(mappedWithoutAccessRestriction=0, mappedWithInputRestriction=0,
                  mappedWithoutPublicReceiver=0, invalidInitializers=0, unmapped=0)
    for key, row in doc['members'].items():
        targets = list(row['targets'].values())
        kinds = {t.get('access', {}).get('kind') for t in targets}
        if not targets:
            raise ValueError('Missing target for ' + key)
        if any(t['status'] == 'pending' for t in targets):
            invalid = (key == INVALID_INIT and kinds == {'invalid-initializer'} and
                       all(t['status'] == 'pending' for t in targets))
            counts['invalidInitializers' if invalid else 'unmapped'] += 1
        elif 'no-public-collection' in kinds:
            counts['mappedWithoutPublicReceiver'] += 1
        elif 'localized-action-keys' in kinds:
            counts['mappedWithInputRestriction'] += 1
        elif kinds == {None}:
            counts['mappedWithoutAccessRestriction'] += 1
        else:
            raise ValueError('Unknown access restriction for ' + key)
    return counts
