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
            if row['kind'] == 'init':
                alternatives = [s for s, r in canonical.items() if s.startswith(owner + '(im)')
                                and r['kind'] == 'init' and r['path'][:-1] == row['path'][:-1]
                                and r['parameters'] == row['parameters'] and r['name'] != row['name']]
                # Confirm the alternate import via an actual synthesized
                # initializer with the same labels, independent of selector kind.
                twins = {p['id'].partition('::SYNTHESIZED::')[0] for p in rows
                         if p['name'] == row['name'] and p['parameters'] == row['parameters']
                         and p['id'].endswith('::SYNTHESIZED::' + owner)}
                twins = {s for s in twins if s in canonical and canonical[s]['name'] != row['name']}
                if len(twins) == 1:
                    found[row['id']] = twins.pop()
                elif len(alternatives) == 1 and selector.startswith(owner + '(cm)'):
                    found[row['id']] = alternatives[0]
            continue
        peer = canonical[selector]
        if (row['kind'] == peer['kind'] and row['path'][:-1] == peer['path'][:-1] and
                row['name'] != peer['name']):
            found[row['id']] = selector
    return found


def obsolete_factories(rows):
    # Foundation imports these factories only as legacy Swift spellings.
    # Keep those original USRs pending, even if contentsOf: resolves to
    # another initializer. Do not infer an equivalence from labels alone.
    selectors = set()
    for owner, factory in (("NSMutableArray", "array"), ("NSMutableDictionary", "dictionary")):
        key = f'c:objc(cs){owner}(cm){factory}WithContentsOfURL:::SYNTHESIZED::c:objc(cs){owner}'
        matches = [r for r in rows if r['id'] == key]
        if (len(matches) != 1 or matches[0]['name'] != owner + '.init(contentsOfURL:)' or
                matches[0]['parameters'] != ['URL'] or matches[0]['kind'] != 'init'):
            raise ValueError('Recheck legacy URL constructor for ' + owner)
        selectors.add(key)
    return selectors


def unavailable_imports(module, rows):
    # Swift imports both AVURLAsset and AVFragmentedAsset factories with
    # the same constructor labels on the subclass. Do not select the other
    # factory by guessing. NSFileVersion has a callable class method but
    # its old synthesized initializer is explicitly rejected by swiftc.
    if module == 'AVFoundation':
        owner = 'c:objc(cs)AVFragmentedAsset'
        key = owner + '(cm)fragmentedAssetWithURL:options:::SYNTHESIZED::' + owner
        expected = 'convenience init(URL: URL, options: [String : Any]? = nil)'
        reason = 'ambiguous-swift-import'
    elif module == 'Foundation':
        owner = 'c:objc(cs)NSFileVersion'
        key = owner + '(cm)versionOfItemAtURL:forPersistentIdentifier:::SYNTHESIZED::' + owner
        expected = 'init?(ofItemAtURL url: URL, forPersistentIdentifier persistentIdentifier: Any)'
        reason = 'renamed-swift-import'
    else:
        return {}
    if [r['declaration'] for r in rows if r['id'] == key] != [expected]:
        raise ValueError('Review synthesized factory import ' + key)
    return {key: reason}
