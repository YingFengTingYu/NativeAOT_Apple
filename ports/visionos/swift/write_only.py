"""Check write-only Swift overlay declarations against the SDK that is being built."""
from pathlib import Path
import re

SCROLL = 'c:objc(cs)UIScrollView(py)scrollIndicatorInsets'
RENDERER = 's:So27AVSampleBufferVideoRendererC12AVFoundationE27presentationTimeExpectationAbCE012PresentationgH0Ovp'
PROPERTIES = {
    'UIKit': (SCROLL, 'UIScrollView.scrollIndicatorInsets', 'UIEdgeInsets'),
    'AVFoundation': (RENDERER, 'AVSampleBufferVideoRenderer.presentationTimeExpectation',
                     'AVSampleBufferVideoRenderer.PresentationTimeExpectation'),
}


def check_scroll(header):
    if not (re.search(r'@property\((?![^)\n]*\breadonly\b)[^)\n]*\)\s+UIEdgeInsets\s+scrollIndicatorInsets;', header)
            and re.search(r'-\s*\(UIEdgeInsets\)scrollIndicatorInsets[^\n]*API_UNAVAILABLE\(visionos\)', header)):
        raise ValueError('Review the visionOS UIScrollView getter')


def verify(target, module, rows):
    key, name, result = PROPERTIES[module]
    matches = [r for r in rows if r['id'] == key]
    if len(matches) != 1 or (matches[0]['name'], matches[0]['kind'], matches[0]['result']) != (name, 'property', result):
        raise ValueError('Review Swift write-only property ' + name)
    if module == 'UIKit':
        sdk = Path(target.flags[target.flags.index('-sdk') + 1])
        check_scroll((sdk / 'System/Library/Frameworks/UIKit.framework/Headers/UIScrollView.h').read_text())
    else:
        from move_only import interfaces
        from overlay_getters import check
        for text in interfaces(target, module):
            check(text)
    return key


def supported(record):
    module = record['module']
    return (module in PROPERTIES and record.get('writeOnly') is True and
            (record['id'], record['name']) == PROPERTIES[module][:2] and
            record['status'] == 'swift-wrapper' and set(record['imports']) == {'set'})


def audit(records, spec, source):
    """Check the generated call site as well as the platform's accessors."""
    expected = {PROPERTIES[m][0] for m in PROPERTIES if spec.get(m, {}).get('writeOnly')}
    seen = set()
    for row in records:
        if not row.get('writeOnly') and row['id'] not in expected:
            continue
        if not supported(row) or row['id'] in seen:
            raise ValueError('Unexpected write-only projection for ' + row['id'])
        seen.add(row['id'])
        module = row['module']
        _, name, typ = PROPERTIES[module]
        owner, prop = name.split('.')
        method = row['imports']['set']['method']
        lines = [line for line in source.splitlines() if 'public func ' + method + '(' in line]
        assignment = (f'vsbBorrow(me, {module}.{owner}.self).value.`{prop}` = '
                      f'vsbBorrow(a0, {module}.{typ}.self).value')
        if len(lines) != 1 or assignment not in lines[0]:
            raise ValueError('Incorrect write-only dispatch for ' + name)
    if seen != expected:
        raise ValueError('Missing write-only projection')
