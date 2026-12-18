"""Plug in checked wrappers for framework signatures requiring protocol or generic specialization."""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent / 'adapters'


_OPAQUE_BODY = '@MainActor @preconcurrency var body: some View { get }'
BODIES = {
    ('RealityKit', 'RealityView.body'): (_OPAQUE_BODY, 'vsbrealitybody', 'get'),
    ('RealityKit', 'RealityViewContent.Body.body'): (_OPAQUE_BODY, 'vsbcontentbody', 'get'),
    ('SwiftUI', 'View.body'): ('@ContentBuilder @MainActor @preconcurrency var body: Self.Body { get }',
                               'vsbviewbody', 'call'),
}


def document_providers(template):
    """One AOT-safe cancellation and completion path, with separate unmanaged entry points per payload."""
    variants = [
        ('Url', 'SwiftFoundationUrl', 'a URL', 'global::Foundation.ObjCHandle url',
         'global::Foundation.SwiftFoundation.Borrow(result)', 'global::Foundation.SwiftFoundation.Borrow(null)',
         'global::Foundation.SwiftFoundation.AdoptUrl(value)'),
        ('Data', 'byte[]', 'a regular file snapshot', '[In] byte[] bytes, nint size',
         'result ?? [], result?.Length ?? -1', '[], -1', 'SwiftHandle.ReadValues<byte>(value)'),
    ]
    for label, result, doc, signature, argument, empty, finish in variants:
        yield (template.replace('@Provider@', 'Document' + label + 'Provider')
               .replace('@Payload@', result).replace('@summary@', doc).replace('@native@', label.lower())
               .replace('@parameter@', signature).replace('@argument@', argument)
               .replace('@empty@', empty).replace('@finish@', finish))


def append(emitter, name, rows, mapping, selection, scene_settings=None):
    by_name = {}
    for row in rows:
        if row['status'] in ('available', 'introduced-later'):
            by_name.setdefault(row['name'], []).append(row)
    source = (HERE / (name + '.swift')).read_text()
    managed = (HERE / (name + '.cs.in')).read_text()
    if name in ('RealityKit', 'SwiftUI'):
        support = (HERE / 'ViewBody.swift').read_text()
        if support not in emitter.swift:
            emitter.swift.append(support)
    if name == 'SwiftUI':
        managed += '\n' + (HERE / 'ViewBody.cs.in').read_text()
    if name == 'RealityKit':
        source += '\n' + (HERE / 'RealityBody.swift').read_text()
        managed += '\n' + (HERE / 'RealityBody.cs.in').read_text()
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
        import value_bindings
        value_bindings.append(emitter, by_name, selection)
        import focus
        focus.append(emitter)
        for adapter in ('Scenes', 'LayerFrames', 'TextState', 'Button', 'SearchTokens', 'Lists', 'Tables', 'Rotors', 'Geometry', 'ViewQuery', 'Effects', 'Triggers', 'Preferences', 'ViewTasks', 'DocumentURL', 'Drag', 'Providers', 'FocusedText', 'EnvironmentText'):
            source += '\n' + (HERE / (adapter + '.swift')).read_text()
            code = (HERE / (adapter + '.cs.in')).read_text()
            managed += '\n' + ('\n'.join(document_providers(code)) if adapter == 'DocumentURL' else code)
        import table_builders
        source = source.replace('// ACCESSORS', table_builders.accessors())
    # A single wrapper may use several declarations at different SDK floors.
    introduction = re.compile(r'@introduced\(([^@\n]+)\)@')
    guarded = {item for group in introduction.findall(source) for item in group.split('|')}
    for selector, method in mapping.items():
        selector, _, signature = selector.partition('|')
        matches = [r for r in by_name.get(selector, []) if signature in r['declaration']]
        if len(matches) != 1:
            raise ValueError(f'Expected one public {name}.{selector}, got {len(matches)}')
        row = matches[0]
        if row['status'] == 'introduced-later' and selector not in guarded:
            raise ValueError(f'Missing runtime availability guard for {selector}')
        member = method.removesuffix('..ctor').split('.')[-1]
        token = r'public\s+' + re.escape(member) + r'\s*\(' if method.endswith('..ctor') else r'\b' + re.escape(member) + r'\b'
        if not re.search(token, managed):
            raise ValueError(f'Missing managed adapter for {selector}')
        entry = dict(module=name, name=selector, id=row['id'], status='adapter',
                     managed=f'SwiftBindings.{name}.{method}')
        factories = {'NavigationStack.Create': 'vsbnavstack', 'NavigationStack.CreateTextPath': 'vsbtextnavstack',
                     'Button.Create': 'vsbbutton', 'Button.CreateLocalized': 'vsbbuttonkey',
                     'Button.CreateResource': 'vsbbuttonresource', 'TextField.Create': 'vsbtextfield',
                     'ForEach.Create': 'vsbrows', 'VStack.Create': 'vsbstack',
                     'ScrollView.Create': 'vsbscrollview', 'ScrollView.CreateWithIndicators': 'vsbscrollindicators',
                     'GeometryReader.Create': 'vsbgeometryreader', 'GeometryReader3D.Create': 'vsbgeometryreader3d'}
        if name == 'SwiftUI' and method in factories:
            symbol = factories[method]
            entry.update(status='swift-wrapper', imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')})
        if (name, selector) in BODIES:
            signature, symbol, role = BODIES[name, selector]
            if row['kind'] != 'property' or row['declaration'].strip() != signature:
                raise ValueError('Unexpected body declaration for ' + selector)
            entry.update(status='swift-wrapper', imports={role: dict(method=symbol, entryPoint='@' + symbol + '@')})
        emitter.report.append(entry)

    def version(match):
        from symbols import version as parse_version
        versions = []
        for name in match[1].split('|'):
            row, = by_name[name]
            versions.append(row['introduced'])
        return max(versions, key=parse_version)

    emitter.swift.append(introduction.sub(version, source))
    emitter.managed.append(managed)
    if scene_settings:
        import scenes
        scenes.append(emitter, rows, scene_settings)
