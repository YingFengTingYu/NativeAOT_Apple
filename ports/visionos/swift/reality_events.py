"""Project RealityKit event metatypes and validate each subscription overload separately."""
from emit import HERE, managed_name
from symbols import version

# Each path has a separate P/Invoke so both the C# IL and compiler SIL can
# establish which overload the wrapper used, including protocol defaults.
PATHS = {
    'Scene.subscribe(to:on:_:)': 'scenesubscribe',
    'Scene.subscribe(to:on:componentType:_:)': 'scenecomponent',
    'Scene.publisher(for:on:)': 'scenepublisher',
    'Scene.publisher(for:on:componentType:)': 'scenecomponentpublisher',
    'Scene.Publisher.receive(subscriber:)': 'receive',
    'RealityViewContent.subscribe(to:on:componentType:_:)': 'contentsubscribe',
    'RealityViewContentProtocol.subscribe(to:componentType:_:)': 'protocolcomponent',
    'RealityViewContentProtocol.subscribe(to:on:_:)': 'protocolsource',
    'RealityViewContentProtocol.subscribe(to:on:componentType:_:)': 'protocolsubscribe',
}


def lookup(rows, name, kind):
    found = [row for row in rows if row['name'] == name and row['kind'] in (kind if isinstance(kind, tuple) else (kind,))
             and row['status'] in ('available', 'introduced-later')]
    if len(found) != 1:
        raise ValueError(f'Expected one available RealityKit {kind} for {name}')
    return found[0]


def tokens(rows, settings, types):
    swift, managed = [], []
    index = 0
    for group, names in settings.items():
        component = group == 'components'
        if not component:
            managed.append(f'    public static class {group}\n    {{')
        for name in names:
            index += 1
            typ = name if component else group + '.' + name
            row = lookup(rows, typ, ('struct', 'class', 'enum') if component else ('struct',))
            if row['generic'] or (not component and typ not in types):
                raise ValueError('Missing concrete RealityKit projection for ' + typ)
            alias = managed_name(typ)
            if component:
                prop = f'ComponentType {alias} => new(New({index}));'
            else:
                prop = f'RealityEvent<{alias}> {name} => new({index}, static raw => new {alias}(raw));'
            native = 'type = ' if component else 'return '
            native += f'RealityKit.{typ}.self'
            if row['status'] == 'introduced-later':
                introduced = row['introduced']
                floor = ', '.join(map(str, version(introduced)))
                prop = prop.replace(' => ', ' { get { global::VisionOS.Platform.Require(' + floor + '); return ', 1) + ' } }'
                managed.append(f'        [global::System.Runtime.Versioning.SupportedOSPlatform("visionos{introduced.removesuffix(".0")}")]')
                native = (f'if #available(visionOS {introduced}, *) {{ {native} }} '
                          'else { preconditionFailure("Missing version guard") }')
            managed.append('        public static ' + prop)
            swift.append(f'    case {index}: {native}')
        if not component:
            managed.append('    }')
    return '\n'.join(swift), '\n'.join(managed)


def append_events(emitter, module, rows, settings, types):
    if module != 'RealityKit':
        raise ValueError('Event projection requires RealityKit')
    swift = (HERE / 'adapters/Events.swift').read_text()
    managed = (HERE / 'adapters/Events.cs.in').read_text()
    for key, groups in [('events', {k: v for k, v in settings.items() if k != 'components'}),
                        ('components', {'components': settings['components']})]:
        cases, properties = tokens(rows, groups, types)
        swift = swift.replace('@' + key + '@', cases)
        managed = managed.replace('@' + key + '@', properties)
    emitter.swift.append(swift)
    emitter.managed.append(managed)
    for name, path in PATHS.items():
        row = lookup(rows, name, 'method')
        if not row['generic'] or row['status'] != 'available':
            raise ValueError('Review RealityKit event signature ' + name)
        emit_path(emitter, row, path)


def emit_path(emitter, row, path):
    name = row['name']
    owner = 'ScenePublisher' if path == 'receive' else row['path'][0]
    publisher = '.publisher(' in name
    protocol = owner == 'RealityViewContentProtocol'
    scene = owner == 'Scene'
    receive = owner == 'ScenePublisher'
    extension = protocol or receive
    method = 'Receive' if receive else ('Publisher' if publisher else 'Subscribe')
    symbol = 'vsbrk' + path
    native = ['_ raw: UnsafeMutableRawPointer']
    abi = ['SwiftHandle raw']
    steps = ['global::UIKit.MainThread.VerifyAccess();']
    setup = []
    formals, args = [], []
    if extension:
        formals.append('this ScenePublisher<T> publisher' if receive else 'this IRealityViewContent content')
        steps.append('ArgumentNullException.ThrowIfNull(' + ('publisher' if receive else 'content') + ');')
        args.append('publisher.Handle' if receive else 'content.Content')
    else:
        args.append('Handle' if scene else 'handle')
    if not receive:
        formals.append('RealityEvent<T> type')
        steps.append('ArgumentNullException.ThrowIfNull(type);')
        native.append('_ kind: Int')
        abi.append('nint kind')
        args.append('type.Kind')
        setup.append('let host = vsbBorrow(raw, ' + ('RealityKit.Scene' if scene else 'RealityViewContent') + '.self).value')
    if not publisher:
        formals.append('Action<T> handler')
        steps.append('using var sink = EventSubscription.Retain(' + ('publisher.Type' if receive else 'type') +
                     ', handler, out var receive);')
        native.append('_ listener: UnsafeMutableRawPointer')
        abi.append('SwiftHandle sink')
        args.append('sink')
        setup.append('let sink = vsbBorrow(listener, VSBEventSink.self).value')
    options = []
    if ':on:' in name:
        formals.append('IEventSource? source' + (' = null' if scene and 'componentType:' not in name else ''))
        native.append('_ source: UnsafeMutableRawPointer?')
        abi.append('SwiftHandle source')
        args.append('source?.Source ?? SwiftHandle.Nil')
        options.append('on: vsbSource(source)')
    if 'componentType:' in name:
        formals.append('ComponentType? component' + (' = null' if path == 'protocolcomponent' else ''))
        native.append('_ component: UnsafeMutableRawPointer?')
        abi.append('SwiftHandle component')
        args.append('component?.Handle ?? SwiftHandle.Nil')
        options.append('componentType: vsbComponent(component)')
    if receive:
        setup.append('return vsbRetain(vsbBorrow(raw, (any VSBPublisher).self).value.receive(sink))')
    else:
        host = 'context' if protocol else 'host'
        call = host + ('.publisher(for: event, ' if publisher else '.subscribe(to: event, ') + ', '.join(options) + ')'
        if publisher:
            action = f'return vsbStorePublisher({call})'
        else:
            action = ('let token = ' + call + ' { [weak sink] value in sink?.send(value) }\n'
                      '        return vsbRetain(VSBEventRegistration(sink, token.cancel))')
        generic = 'C: RealityViewContentProtocol, ' if protocol else ''
        first = '_ context: C, ' if protocol else ''
        setup.append(f'func connect<{generic}E: RealityKit.Event>({first}_ event: E.Type) -> UnsafeMutableRawPointer {{\n'
                     f'        {action}\n    }}')
        setup.append('return connect(' + ('host, ' if protocol else '') + 'vsbEventType(kind))')
    emitter.swift.append(f'@MainActor public func {symbol}({", ".join(native)}) -> UnsafeMutableRawPointer {{\n    '
                         + '\n    '.join(setup) + '\n}')
    result = 'ScenePublisher<T>' if publisher else 'EventSubscription'
    steps.append(f'return new {result}({symbol}({", ".join(args)}), ' + ('type' if publisher else 'receive') + ');')
    declaration = 'static partial' if extension else 'sealed partial'
    emitter.managed.append(f'''namespace SwiftBindings.RealityKit {{
public {declaration} class {owner} {{
    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}({", ".join(abi)});

    public {"static " if extension else ""}{result} {method}<T>({", ".join(formals)}) where T : class, IDisposable
    {{
        {chr(10).join("        " + line for line in steps).lstrip()}
    }}
}}
}}''')
    emitter.report.append(dict(module='RealityKit', name=name, id=row['id'], status='swift-wrapper',
                               managed=f'SwiftBindings.RealityKit.{owner}.{method}',
                               imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')}))
