"""Plug in checked wrappers for framework signatures requiring protocol or generic specialization."""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent / 'adapters'


def append(emitter, name, rows, mapping, selection, scene_settings=None):
    by_name = {}
    for row in rows:
        if row['status'] in ('available', 'introduced-later'):
            by_name.setdefault(row['name'], []).append(row)
    source = (HERE / (name + '.swift')).read_text()
    managed = (HERE / (name + '.cs.in')).read_text()
    if name == 'ARKit':
        # Use the same provider order for Swift dynamic casts and managed constructors.
        providers = sorted((r for r in rows if r['provider'] and r['name'] in selection),
                           key=lambda r: r['name'])
        if not providers:
            raise ValueError('Missing ARKit data provider conformances')
        casts, cases = [], []
        for index, provider in enumerate(providers, 1):
            typ = provider['name']
            guard = f"#available(visionOS {provider['introduced']}, *), " if provider['status'] == 'introduced-later' else ''
            casts.append(f'    if {guard}let value = provider as? ARKit.{typ} {{ kind.pointee = {index}; return vsbRetain(value) }}')
            cases.append(f'                        {index} => new {typ}(raw),')
        source = source.replace('@providerTypes@', '\n'.join(casts))
        managed = managed.replace('@providerTypes@', '\n'.join(cases))
    if scene_settings:
        if name != 'SwiftUI':
            raise ValueError('Only SwiftUI has supported scene factories')
        for adapter in ('Scenes', 'LayerFrames', 'TextState', 'SearchTokens', 'Rotors', 'Geometry', 'ViewQuery'):
            source += '\n' + (HERE / (adapter + '.swift')).read_text()
            managed += '\n' + (HERE / (adapter + '.cs.in')).read_text()
    for selector, method in mapping.items():
        selector, _, signature = selector.partition('|')
        matches = [r for r in by_name.get(selector, []) if signature in r['declaration']]
        if len(matches) != 1:
            raise ValueError(f'Expected one public {name}.{selector}, got {len(matches)}')
        row = matches[0]
        if row['status'] == 'introduced-later' and '@introduced(' + selector + ')@' not in source:
            raise ValueError(f'Missing runtime availability guard for {selector}')
        member = method.removesuffix('..ctor').split('.')[-1]
        token = r'public\s+' + re.escape(member) + r'\s*\(' if method.endswith('..ctor') else r'\b' + re.escape(member) + r'\b'
        if not re.search(token, managed):
            raise ValueError(f'Missing managed adapter for {selector}')
        entry = dict(module=name, name=selector, id=row['id'], status='adapter',
                     managed=f'SwiftBindings.{name}.{method}')
        factories = {'NavigationStack.Create': 'vsbnavstack', 'TextField.Create': 'vsbtextfield',
                     'GeometryReader.Create': 'vsbgeometryreader', 'GeometryReader3D.Create': 'vsbgeometryreader3d'}
        if name == 'SwiftUI' and method in factories:
            symbol = factories[method]
            entry.update(status='swift-wrapper', imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')})
        emitter.report.append(entry)

    def version(match):
        row, = by_name[match[1]]
        return row['introduced']

    emitter.swift.append(re.sub(r'@introduced\(([^)]+)\)@', version, source))
    emitter.managed.append(managed)
    if scene_settings:
        import scenes
        scenes.append(emitter, rows, scene_settings)
