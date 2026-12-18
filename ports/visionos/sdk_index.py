#!/usr/bin/env python3
"""Index SDK frameworks independently of the list of bindings we know how to build."""
import argparse
import concurrent.futures
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
from collections import Counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'apple'))
from config import ROOT, TARGETS, MINIMUM, sdk_version

OUTPUT = ROOT / 'artifacts/obj/apple/visionos-index'
PRIORITY = ('UIKit', 'MetalKit', 'Metal', 'QuartzCore', 'UserNotifications', 'AVFAudio', 'GameController',
            'Foundation', 'SwiftUI', 'SwiftUICore', 'RealityKit', 'RealityFoundation', 'ARKit', 'CompositorServices',
            'Spatial', 'WebKit')
STATES = ('available', 'introduced-later', 'deprecated', 'unavailable')


def exported_headers(path):
    """Also scan MPS subframeworks exposed by the public umbrella."""
    headers = sorted((path / 'Headers').rglob('*.h'))
    if path.stem != 'MetalPerformanceShaders':
        return headers
    umbrella = path / 'Headers' / (path.stem + '.h')
    if umbrella not in headers:
        return headers
    names = set(re.findall(r'^\s*#\s*import\s*<(MPS\w+)/\1\.h>', umbrella.read_text(), re.M))
    for name in sorted(names):
        public = path / 'Frameworks' / (name + '.framework') / 'Headers'
        if not (public / (name + '.h')).is_file():
            raise ValueError('Missing public subframework ' + name)
        headers.extend(sorted(public.rglob('*.h')))
    return headers


def discover(root):
    # Keep cross-import overlays, even if their module name starts with '_'.
    jobs = {}
    # Some public frameworks re-export declarations from a subframework
    # (UIKit/UICoordinateSpace, for example). Keep the original owner.
    paths = [path for base in ('Frameworks', 'SubFrameworks')
             for path in (root / 'System/Library' / base).glob('*.framework')]
    for path in sorted(paths):
        headers = exported_headers(path)
        if headers or not list((path / 'Modules').glob('*.swiftmodule')):
            jobs['clang', path.stem] = headers
        for module in (path / 'Modules').glob('*.swiftmodule'):
            jobs['swift', module.stem] = []
    for module in (root / 'usr/lib/swift').glob('*.swiftmodule'):
        # Standalone public Swift overlays can exist without a namesake .framework.
        if not module.name.startswith('_') and not module.stem.endswith('Private'):
            jobs['swift', module.stem] = []
    return jobs


def state(symbol, floor):
    status, version = 0, (0, 0, 0)
    for attr in symbol.get('availability', []):
        if attr.get('domain', '*').lower() not in ('xros', 'visionos', '*'):
            continue
        if attr.get('isUnconditionallyUnavailable') or 'obsoleted' in attr:
            status = 3
        elif attr.get('isUnconditionallyDeprecated') or 'deprecated' in attr:
            status = max(status, 2)
        version = max(version, tuple(attr.get('introduced', {}).get(k, 0) for k in ('major', 'minor', 'patch')))
    return max(status, int(version > floor)), version


def index(symbols, minimum):
    floor = tuple(map(int, (minimum + '.0.0').split('.')[:3]))
    owners = {}
    for s in symbols:
        if s['kind']['identifier'].split('.')[-1] in ('enum', 'class', 'struct', 'actor', 'protocol'):
            owners[tuple(s['pathComponents'])] = state(s, floor)
    rows = {}
    for s in symbols:
        path = s['pathComponents']
        if not path or s.get('accessLevel') not in ('open', 'public') or any(p.startswith('_') for p in path):
            continue
        rank, version = state(s, floor)
        for level in range(1, len(path)):
            owner = owners.get(tuple(path[:level]))
            if owner:
                rank, version = max(rank, owner[0]), max(version, owner[1])
        key = s['identifier']['precise']
        row = dict(name='.'.join(path), kind=s['kind']['identifier'], status=STATES[rank],
                   introduced='.'.join(map(str, version)),
                   declaration=''.join(f['spelling'] for f in s.get('declarationFragments', [])))
        if s.get('swiftGenerics') or s.get('swiftExtension', {}).get('constraints'):
            row['generic'] = True
        if key in rows and rows[key] != row:
            # One overlay can re-export a constrained member from another graph.
            previous = rows[key]
            alternatives = previous.setdefault('alternatives', [])
            if row not in alternatives and row != {k: v for k, v in previous.items() if k != 'alternatives'}:
                alternatives.append(row)
        else:
            rows[key] = row
    return rows


def scan(root, triple, language, module, headers):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        search = root / 'System/Library/SubFrameworks'
        if language == 'swift':
            command = ['xcrun', 'swift-symbolgraph-extract', '-module-name', module, '-sdk', root,
                       '-target', triple, '-Fsystem', search, '-minimum-access-level', 'public', '-skip-synthesized-members',
                       '-skip-inherited-docs', '-active-platform-availability-only', '-output-dir', folder]
        else:
            if not headers:
                raise ValueError('No public headers in framework')
            nested = root / 'System/Library/Frameworks' / (module + '.framework') / 'Frameworks'
            extra = ['-iframework', nested] if module == 'MetalPerformanceShaders' and nested.is_dir() else []
            command = ['xcrun', 'clang', '-target', triple, '-isysroot', root, '-iframework', search, *extra, '-extract-api',
                       '-x', 'objective-c-header', '-fobjc-arc', '-fblocks', '-o', folder / 'api.json', *headers]
        result = subprocess.run(command, capture_output=True, text=True, timeout=180)
        if result.returncode and language == 'clang':
            # Some frameworks require loading their umbrella before individual
            # declarations. Keep all headers as inputs so Clang indexes each one.
            umbrella = next((h for h in headers if h.name == module + '.h'), None)
            if umbrella in headers:
                ordered = [umbrella, *(h for h in headers if h != umbrella)]
                result = subprocess.run([*command[:-len(headers)], *ordered], capture_output=True, text=True, timeout=180)
        if result.returncode or not list(folder.glob('*.json')):
            errors = result.stderr.splitlines()
            detail = next((line for line in errors if 'error:' in line), errors[0] if errors else 'No graph emitted')
            raise ValueError(detail.replace(str(root), '$SDKROOT').replace(tmp, '$TMP')[:500])
        symbols = []
        for file in sorted(folder.glob('*.json')):
            symbols.extend(json.loads(file.read_text())['symbols'])
        return index(symbols, MINIMUM)


def collect(output, workers, refresh):
    tasks = []
    compiler = subprocess.check_output(['xcrun', 'swiftc', '--version'], text=True).splitlines()[0]
    extractor = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    for rid, (sdk, triple) in TARGETS.items():
        root = Path(subprocess.check_output(['xcrun', '--sdk', sdk, '--show-sdk-path'], text=True).strip())
        build = subprocess.check_output(['xcrun', '--sdk', sdk, '--show-sdk-build-version'], text=True).strip()
        common = dict(target=rid, triple=triple, minimum=MINIMUM, sdk=sdk_version(sdk), build=build,
                      compiler=compiler, extractor=extractor)
        for (language, module), headers in discover(root).items():
            tasks.append((dict(**common, language=language, module=module), root, headers))

    def run(task):
        spec, root, headers = task
        language, module = spec['language'], spec['module']
        path = output / spec['target'] / language / (module + '.json')
        path.parent.mkdir(parents=True, exist_ok=True)
        if not refresh and path.is_file() and (language != "clang" or headers):
            try:
                cache = json.loads(path.read_text())
            except json.JSONDecodeError:
                cache = {}
            if cache.get('source') == spec and 'error' not in cache:
                return dict(**spec, counts=cache['counts'])
        if language == 'clang' and not headers:
            path.unlink(missing_ok=True)
            return dict(**spec, counts={}, empty='Framework has no public headers or Swift module')
        try:
            symbols = scan(root, spec['triple'], language, module, headers)
            doc = dict(source=spec, symbols=symbols, counts=Counter(r['status'] for r in symbols.values()))
        except (ValueError, OSError, subprocess.TimeoutExpired) as error:
            doc = dict(source=spec, error=str(error), counts={})
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(doc, ensure_ascii=False, sort_keys=True))
        temp.replace(path)
        if 'error' in doc:
            print(spec['target'], language, module, doc['error'], flush=True)
            return dict(**spec, error=doc['error'], counts={})
        return dict(**spec, counts=doc['counts'])

    ranks = {module: i for i, module in enumerate(PRIORITY)}
    tasks.sort(key=lambda t: (ranks.get(t[0]['module'], len(ranks)), t[0]['module'], t[0]['language']))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = []
        for item in pool.map(run, tasks):
            jobs.append(item)
            if len(jobs) % 50 == 0:
                print(f'{len(jobs)}/{len(tasks)} graphs processed', flush=True)
    (output / 'modules.json').write_text(json.dumps(jobs, sort_keys=True, indent=2) + '\n')
    for rid in TARGETS:
        for language in ('clang', 'swift'):
            group = [r for r in jobs if r['language'] == language and r['target'] == rid]
            total = sum((Counter(r['counts']) for r in group), Counter())
            print(rid, language, len(group), 'modules,', sum('error' in r for r in group), 'failed,', dict(total))
    return jobs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--jobs', type=int, default=3)
    parser.add_argument('--refresh', action='store_true')
    args = parser.parse_args()
    if any('error' in row for row in collect(args.output, args.jobs, args.refresh)):
        raise SystemExit('Unindexed modules are recorded in modules.json')
