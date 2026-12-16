"""Build a standalone, offline index from macios's verified host symbol inventory."""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def pending(member):
    return any(target['status'] == 'pending' for target in member['targets'].values())


def validate(doc):
    members = doc['members']
    if not members or any(not r['targets'] for r in members.values()):
        raise ValueError('No target evidence for one or more host symbols')
    for member in members.values():
        for target in member['targets'].values():
            if target['status'] not in {'bgen', 'bgen-override', 'swift-wrapper', 'swift-async',
                                       'direct', 'adapter', 'pending'} or not target.get('detail'):
                raise ValueError('Unknown host status or missing member evidence')
    if doc['total'] != len(members) or doc['pending'] != sum(map(pending, members.values())):
        raise ValueError('Host summary disagrees with its individual symbols')


def render(current, previous=None):
    validate(current)
    added = []
    if previous is not None:
        validate(previous)
        before = previous['members']
        after = current['members']
        if (current['sdk'] != previous['sdk'] or current['minimum'] != previous['minimum']
                or before.keys() != after.keys()
                or any(before[k]['targets'].keys() != after[k]['targets'].keys() for k in after)):
            raise ValueError('Compare inventories for the same SDK, deployment floor, IDs and targets')
        added = [key for key in after if pending(before[key]) and not pending(after[key])]
    data = dict(version=current.get('workload'), baseline=previous.get('workload') if previous else None,
                sdk=current['sdk'], minimum=current['minimum'], members=current['members'],
                added=added if previous is not None else None)
    # Never let a native declaration terminate the containing script element.
    safe = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    return (HERE / 'catalog.html').read_text(encoding='utf-8').replace('@@DATA@@', safe)


def load(path):
    doc = json.loads(path.read_bytes())
    release = path.parent.parent / 'release.json'
    if path.parent.name == 'host' and release.is_file():
        record = json.loads(release.read_bytes())
        if (record['xcodeSDK'], record['selected'], record['pending']) != (doc['sdk'], doc['total'], doc['pending']):
            raise ValueError('Release receipt does not match the host inventory')
        doc['workload'] = record['workload']
    return doc


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inventory', type=Path, help='macios visionos/obj/host/coverage.json')
    parser.add_argument('output', type=Path, help='Output HTML file')
    parser.add_argument('--previous', type=Path, help='Earlier coverage.json for the same public symbols')
    args = parser.parse_args()
    if args.output.suffix.lower() != '.html' or args.output.resolve() == (HERE / 'catalog.html').resolve():
        parser.error('Choose a separate .html file for the output')
    old = load(args.previous) if args.previous else None
    args.output.write_text(render(load(args.inventory), old), encoding='utf-8')
