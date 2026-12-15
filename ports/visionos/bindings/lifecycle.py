"""Verify the managed/native UIKit transition table and index actual delegate selectors."""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
DELEGATES = ('UIApplicationDelegate', 'UISceneDelegate', 'UIWindowSceneDelegate')


def lifecycle(directory):
    managed = (HERE / 'Platform/Application.cs').read_text()
    native = (HERE / 'sdk/native/host.m').read_text()
    entries = re.search(r'private enum Transition\s*\{([^}]+)\}', managed)[1]
    events = [v.strip() for v in entries.split(',')]
    constants = re.search(r'NS_ENUM\(int, VisionTransition\)\s*\{([^}]+)\}', native)[1]
    if ['VT' + e for e in events] != [v.strip() for v in constants.split(',')]:
        raise ValueError('The Objective-C and managed transition tables do not agree.')
    callbacks = {}
    # Keep nested block bodies and aggregate initializers inside their method.
    methods = re.split(r'(?=^- \()|^@end', native, flags=re.M)
    for method in methods:
        match = re.match(r'^- \([^)]*\)([^{]+)\{', method)
        if not match:
            continue
        signature, body = match[1], method[match.end():]
        match = re.search(r'deliver\(VT(\w+),', body)
        if not match:
            continue
        event = match[1]
        selector = ''.join(re.findall(r'(\w+:)', signature)) or signature.strip()
        if event not in events or not re.search(r'Transition\.' + event + r'\b', managed):
            raise ValueError(f'No managed handler for {selector}: {event}')
        callbacks[selector] = event
    if set(events) != set(callbacks.values()):
        raise ValueError('One or more transitions have no UIKit callback.')
    graph = json.loads((directory / 'UIKit.json').read_text())
    routed, pending = {}, {}
    for row in graph['symbols']:
        owner, _, selector = row['name'].partition('.')
        if owner not in DELEGATES or row['kind'] != 'method' or row['status'] not in ('available', 'introduced-later'):
            continue
        if selector in callbacks:
            routed[row['name']] = callbacks[selector]
        else:
            pending[row['name']] = row['status']
    if set(routed.values()) != set(events):
        raise ValueError('A UIKit transition is missing from public delegate declarations.')
    for owner in DELEGATES:
        n = sum(k.startswith(owner + '.') for k in routed)
        total = n + sum(k.startswith(owner + '.') for k in pending)
        print(f'{owner}: {n}/{total} selectors routed')
    # The window property is backed by accessors, not a lifecycle transition.
    for owner, prefix in [('UIWindowSceneDelegate', 'DelegateWindow'), ('UIApplicationDelegate', 'AppDelegateWindow')]:
        if not all(f'{name}(' in managed and f'{name}(' in native for name in ('NA' + prefix, 'NASet' + prefix)):
            raise ValueError(f'Missing {owner} window accessors')
        if not any(r['name'] == owner + '.window' and r['status'] == 'available' for r in graph['symbols']):
            raise ValueError(f'{owner}.window is no longer available')
        routed[owner + '.window'] = owner + '.Window'
    report = dict(sdk=graph['sdk'], minimum=graph['minimum'], routed=routed, pending=pending)
    (directory / 'lifecycle.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    return report
