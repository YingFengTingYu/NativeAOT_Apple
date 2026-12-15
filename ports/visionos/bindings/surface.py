#!/usr/bin/env python3
"""Index public Objective-C headers for the selected XROS SDK without retaining SDK files."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'apple'))
from config import MINIMUM, ROOT, TARGETS, sdk_version

OUTPUT = ROOT / 'artifacts/obj/apple/visionos-api'


def availability(symbol):
    floor = tuple(int(v) for v in MINIMUM.split('.'))
    status = 'available'
    for attr in symbol.get('availability', []):
        if attr.get('domain', 'xros') not in ('xros', 'visionOS', '*'):
            continue
        if attr.get('isUnconditionallyUnavailable') or attr.get('obsoleted'):
            return 'unavailable'
        if attr.get('isUnconditionallyDeprecated') or attr.get('deprecated'):
            return 'deprecated'
        version = attr.get('introduced', {})
        if (version.get('major', 0), version.get('minor', 0)) > floor:
            status = 'introduced-later'
    return status


def introduction(symbol):
    versions = (item['introduced'] for item in symbol.get('availability', [])
                if 'introduced' in item and item.get('domain') in ('xros', 'visionOS', '*'))
    return max((tuple(v.get(k, 0) for k in ('major', 'minor', 'patch')) for v in versions), default=(0, 0, 0))


def index(framework):
    if not re.fullmatch('[a-zA-Z][a-zA-Z0-9_]*', framework):
        raise ValueError('Invalid framework name')
    sdk, triple = TARGETS['visionos-arm64']
    sysroot = Path(subprocess.check_output(['xcrun', '--sdk', sdk, '--show-sdk-path'], text=True).strip())
    headers = sorted((sysroot / 'System/Library/Frameworks' / (framework + '.framework') / 'Headers').glob('*.h'))
    if not headers:
        raise ValueError(f'No public Objective-C headers in {framework}')
    with tempfile.TemporaryDirectory() as tmp:
        graph = Path(tmp) / 'surface.json'
        subprocess.run(['xcrun', 'clang', '-target', triple, '-isysroot', sysroot, '-extract-api',
                        '-x', 'objective-c-header', '-fobjc-arc', '-fblocks', '-o', graph, *headers], check=True)
        symbols = json.loads(graph.read_text())['symbols']
    owners = {s['pathComponents'][0]: s for s in symbols if
              s['kind']['identifier'] in ('objective-c.class', 'objective-c.protocol')}
    # Clang's declaration fragments can drop the ellipsis. Recover it from the public
    # declaration location so a variadic call never becomes a fixed-arity P/Invoke.
    variadic = set()
    for header in headers:
        source = header.read_text()
        for match in re.finditer(r'^[ \t]*[+-]\s*\([^;]*?,\s*\.\.\.', source, re.M):
            variadic.add((header.name, source.count('\n', 0, match.start())))
    rows = []
    for symbol in symbols:
        path = symbol['pathComponents']
        if symbol.get('accessLevel') != 'public' or any(part.startswith('_') for part in path):
            continue
        state = availability(symbol)
        introduced = introduction(symbol)
        if len(path) > 1 and path[0] in owners:
            owner = owners[path[0]]
            introduced = max(introduced, introduction(owner))
            order = ('available', 'introduced-later', 'deprecated', 'unavailable')
            state = max(state, availability(owner), key=order.index)
        declaration = ''.join(s['spelling'] for s in symbol.get('declarationFragments', []))
        location = symbol.get('location', {})
        file = Path(unquote(urlparse(location.get('uri', '')).path)).name
        if (file, location.get('position', {}).get('line')) in variadic and '...' not in declaration:
            declaration = declaration.rstrip(';') + ', ...;'
        rows.append(dict(introduced='.'.join(map(str, introduced)), name='.'.join(path), id=symbol['identifier']['precise'],
                         kind=symbol['kind']['identifier'].removeprefix('objective-c.'), status=state,
                         declaration=declaration))
    if not rows:
        raise ValueError(f'No API extracted from {framework}')
    return {'sdk': sdk_version(sdk), 'minimum': MINIMUM, 'framework': framework,
            'symbols': sorted(rows, key=lambda item: item['id'])}


def extract(framework, output):
    data = index(framework)
    output.mkdir(parents=True, exist_ok=True)
    (output / (framework + '.json')).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    print(framework, data['sdk'], dict(Counter(row['status'] for row in data['symbols'])))
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('framework', nargs='*', default=list(json.loads((HERE / 'types.json').read_text())['frameworks']))
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    for name in args.framework:
        extract(name, args.output)
