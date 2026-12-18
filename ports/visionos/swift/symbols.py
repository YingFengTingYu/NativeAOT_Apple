"""Read the public, target-specific Swift symbol graph emitted by the active Xcode."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import reality_animation

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if not (Path(sys.path[0]) / 'config.py').exists():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'apple'))
from config import MINIMUM, TARGETS, sdk_version

KINDS = {'func', 'init', 'property', 'type.property', 'method', 'type.method'}
MEMBERS = KINDS | {'enum.case', 'var', 'func.op', 'subscript', 'type.subscript'}


def identifier(value):
    if not re.fullmatch('[A-Za-z][A-Za-z0-9_]*', value):
        raise ValueError(f'Expected a Swift identifier: {value!r}')
    return value


def version(text):
    if not re.fullmatch(r'\d+\.\d+(\.\d+)?', text):
        raise ValueError(f'Invalid deployment version {text}')
    return tuple(map(int, (text + '.0').split('.')[:3]))


def availability(symbol, minimum):
    for attr in symbol.get('availability', []):
        if attr.get('domain', '*').lower() not in ('*', 'visionos', 'xros'):
            continue
        if attr.get('isUnconditionallyUnavailable') or 'obsoleted' in attr:
            return 'unavailable'
        if attr.get('isUnconditionallyDeprecated') or 'deprecated' in attr:
            return 'deprecated'
        introduced = attr.get('introduced', {})
        if tuple(introduced.get(k, 0) for k in ('major', 'minor', 'patch')) > version(minimum):
            return 'introduced-later'
    return 'available'


def spelling(fragments):
    return ''.join(part['spelling'] for part in fragments)


def concrete_self(symbol):
    return self_constraint(symbol, 'sameType')


def self_constraint(symbol, constraint):
    # The extension and generic signature may repeat the same condition.
    # Never specialize an extension with additional requirements.
    extension = symbol.get('swiftExtension', {})
    generics = symbol.get('swiftGenerics', {})
    conditions = extension.get('constraints', []) + generics.get('constraints', [])
    if extension.get('typeKind') != 'swift.protocol' or not conditions or generics.get('parameters'):
        return None
    first = conditions[0]
    if first.get('kind') == constraint and first.get('lhs') == 'Self' and all(c == first for c in conditions):
        return first.get('rhsPrecise')
    return None


def inventory(graph, minimum):
    # In framework graphs a same-module relationship need not have a targetFallback.
    local_views = {s['identifier']['precise'] for s in graph['symbols']
                   if s['pathComponents'] == ['View'] and graph['module']['name'] in ('SwiftUI', 'SwiftUICore')}
    views = {r['source'] for r in graph.get('relationships', []) if r['kind'] == 'conformsTo'
             and (r['target'] in local_views or r.get('targetFallback') in ('SwiftUI.View', 'SwiftUICore.View'))}
    actions = {edge['source'] for edge in graph.get('relationships', []) if edge['kind'] == 'conformsTo'
               and edge['target'] == reality_animation.ACTION_ID and not edge.get('swiftConstraints')}
    provider_ids = {s['identifier']['precise'] for s in graph['symbols']
                    if s['pathComponents'] == ['DataProvider'] and graph['module']['name'] == 'ARKit'}
    providers = {r['source'] for r in graph.get('relationships', []) if r['kind'] == 'conformsTo'
                 and r['target'] in provider_ids}
    anchor_protocols = {}
    if graph.get('module', {}).get('name') == 'ARKit':
        for edge in graph.get('relationships', []):
            if edge['kind'] == 'conformsTo' and not edge.get('swiftConstraints'):
                anchor_protocols.setdefault(edge['source'], set()).add(edge['target'])
    anchor_ids = {s['identifier']['precise'] for s in graph['symbols']
                  if s['pathComponents'] == ['Anchor'] and graph['module']['name'] == 'ARKit'}
    anchors = {edge['source'] for edge in graph.get('relationships', []) if edge['kind'] == 'conformsTo'
               and edge['target'] in anchor_ids and not edge.get('swiftConstraints')}
    # The symbol graph declares Component in RealityFoundation but conforming
    # types may also live in the RealityKit overlay.
    component_ids = {s['identifier']['precise'] for s in graph['symbols']
                     if s['pathComponents'] == ['Component'] and graph['module']['name'] in ('RealityKit', 'RealityFoundation')}
    components = {rel['source'] for rel in graph.get('relationships', [])
                  if rel['kind'] == 'conformsTo' and not rel.get('swiftConstraints')
                  and (rel['target'] in component_ids or rel.get('targetFallback') in (
                       'RealityKit.Component', 'RealityFoundation.Component'))}
    ui_protocols, effect_protocols = {}, {}
    framework = graph.get('module', {}).get('name')
    if framework in ('SwiftUI', 'SwiftUICore', 'Symbols'):
        local = {s['identifier']['precise']: s['pathComponents'][0] for s in graph['symbols']
                 if s['kind']['identifier'] == 'swift.protocol' and len(s['pathComponents']) == 1}
        for edge in graph.get('relationships', []):
            if edge['kind'] != 'conformsTo' or edge.get('swiftConstraints'):
                continue
            target = local.get(edge['target'])
            if framework == 'Symbols':
                if target:
                    effect_protocols.setdefault(edge['source'], set()).add(target)
                continue
            if not target:
                module, _, name = edge.get('targetFallback', '').partition('.')
                if module not in ('SwiftUI', 'SwiftUICore') or '.' in name:
                    continue
                target = name
            ui_protocols.setdefault(edge['source'], set()).add(target)
    # Preserve exact base declaration IDs, including Objective-C selectors.
    # A name alone cannot establish that an inherited wrapper dispatches here.
    overrides = {}
    for edge in graph.get('relationships', []):
        if edge['kind'] == 'overrides':
            overrides.setdefault(edge['source'], set()).add(edge['target'])
    rows = []
    for symbol in graph['symbols']:
        path = symbol['pathComponents']
        if (symbol.get('accessLevel') not in ('public', 'open') or not path
                or any(name.startswith('_') for name in path)):
            continue
        signature = symbol.get('functionSignature', {})
        declaration = spelling(symbol.get('declarationFragments', []))
        kind = symbol['kind']['identifier'].removeprefix('swift.')
        parameters = [spelling(arg['declarationFragments']).partition(':')[2].strip()
                      for arg in signature.get('parameters', [])]
        result = spelling(signature.get('returns', [])) or 'Void'
        if kind.endswith('property') or kind == 'var':
            # Availability attributes can contain colons before the actual type.
            # Match the declared property, preserving colons inside types such as dictionaries.
            prefixes = list(re.finditer(r'\b(?:let|var)\s+`?' + re.escape(path[-1]) + r'`?\s*:\s*', declaration))
            result = declaration[prefixes[-1].end():].split('{', 1)[0].strip() if prefixes else ''
        introduction = max((tuple(a['introduced'].get(k, 0) for k in ('major', 'minor', 'patch'))
                            for a in symbol.get('availability', []) if 'introduced' in a and
                            a.get('domain', '*').lower() in ('visionos', 'xros')), default=None)
        rows.append(dict(introduced='.'.join(map(str, introduction)) if introduction else None,
                         name='.'.join(path), path=path, id=symbol['identifier']['precise'], kind=kind,
                         view=symbol['identifier']['precise'] in views,
                         provider=symbol['identifier']['precise'] in providers,
                         ui_protocols=sorted(ui_protocols.get(symbol['identifier']['precise'], ())),
                         component=symbol['identifier']['precise'] in components,
                         declaration=declaration, parameters=parameters, result=result,
                         overrides=sorted(overrides.get(symbol['identifier']['precise'], ())),
                         concrete_self=concrete_self(symbol),
                         required_conformance=self_constraint(symbol, 'conformance'),
                         generic=bool(symbol.get('swiftGenerics') or symbol.get('swiftExtension', {}).get('constraints')),
                         status=availability(symbol, minimum)))
        if kind == 'init' and path[-1] == 'init(_:)':
            element = reality_animation.sequence_element(symbol, '.'.join(path[:-1]))
            if element:
                rows[-1]['sequenceElement'] = element
        if path[0] == 'MeshBuffer' and len(path) == 2 and kind == 'init':
            rows[-1]['meshGenerics'] = (symbol.get('swiftGenerics', {}), symbol.get('swiftExtension', {}))
        if path[0] == 'ModifiedContent' and len(path) == 2 and path[1].startswith('accessibility'):
            import attachment_view
            rows[-1]['attachment'] = attachment_view.specialization(symbol)
        if symbol['identifier']['precise'] in actions:
            rows[-1]['entityAction'] = True
        if path[0] == 'TableColumn' and kind == 'init':
            rows[-1]['tableSort'] = [(c['kind'], c.get('rhsPrecise')) for c in
                                     symbol.get('swiftExtension', {}).get('constraints', []) if c['lhs'] == 'Sort']
        if path[0] in reality_animation.ACTION_OWNERS:
            rows[-1]['actionConstraint'] = reality_animation.action_constraint(symbol)
        if path[0] in reality_animation.OWNERS:
            rows[-1]['animationValues'] = [v for v in reality_animation.VALUES if reality_animation.constraints(symbol, v)]
        if framework == 'ARKit' and symbol['identifier']['precise'] in anchors:
            rows[-1]['arkit_anchor'] = True
        if framework == 'ARKit' and kind in ('struct', 'class'):
            rows[-1]['anchorProtocols'] = sorted(anchor_protocols.get(rows[-1]['id'], ()))
        if framework == 'Symbols':
            rows[-1]['effect_protocols'] = sorted(effect_protocols.get(rows[-1]['id'], ()))
    owners = {r['path'][0]: r for r in rows if len(r['path']) == 1}
    for row in rows:
        parent = owners.get(row['path'][0])
        if parent and row['status'] in ('available', 'introduced-later'):
            if parent['status'] != 'available':
                row['status'] = parent['status']
            if parent['introduced'] and version(parent['introduced']) > version(row['introduced'] or '0.0'):
                row['introduced'] = parent['introduced']
    return sorted(rows, key=lambda r: (r['name'], r['id']))


class Target:
    def __init__(self, rid, minimum):
        self.rid, self.minimum = rid, minimum
        self.sdk, triple = TARGETS[rid]
        self.sdk_version = sdk_version(self.sdk)
        if not version(MINIMUM) <= version(minimum) <= version(self.sdk_version):
            raise ValueError(f'Unsupported deployment target {minimum}')
        self.triple = triple.replace('xros' + MINIMUM, 'xros' + minimum)
        sdk = subprocess.check_output(['xcrun', '--sdk', self.sdk, '--show-sdk-path'], text=True).strip()
        self.flags = ['-target', self.triple, '-sdk', sdk]

    def inspect(self, module, search=None, *, extensions=False, value_overlay=None):
        identifier(module)
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(['xcrun', 'swift-symbolgraph-extract', '-module-name', module, *self.flags,
                            *(['-I', search] if search else []), '-minimum-access-level', 'public',
                            '-skip-synthesized-members', '-skip-inherited-docs', '-active-platform-availability-only',
                            '-output-dir', folder], check=True)
            main = Path(folder) / (module + '.symbols.json')
            graph = json.loads(main.read_text())
            if value_overlay:
                import value_overlay as overlays
                overlay = overlays.load(self, Path(folder), module, value_overlay)
            if extensions:
                # The compiler emits separate graphs for extensions and cross-import overlays.
                for file in sorted(Path(folder).glob('*.symbols.json')):
                    if file != main:
                        extra = json.loads(file.read_text())
                        graph['symbols'].extend(extra['symbols'])
                        graph['relationships'].extend(extra['relationships'])
        if graph['module']['name'] != module:
            raise ValueError(f'Unexpected module {graph["module"]["name"]}')
        primary = inventory(graph, self.minimum)
        if value_overlay:
            return overlays.select(primary, inventory(overlay, self.minimum))
        return primary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('module', nargs='+')
    parser.add_argument('--rid', choices=TARGETS, default='visionossimulator-arm64')
    parser.add_argument('--minimum', default=MINIMUM)
    parser.add_argument('-I', '--search', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    target = Target(args.rid, args.minimum)
    args.output.mkdir(parents=True, exist_ok=True)
    for module in args.module:
        rows = target.inspect(module, args.search)
        result = dict(module=module, target=target.triple, sdk=target.sdk_version, symbols=rows)
        (args.output / (module + '.json')).write_text(json.dumps(result, indent=2) + '\n')
        print(module, dict(Counter(row['status'] for row in rows)))
