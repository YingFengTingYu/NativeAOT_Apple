"""Checked closed specializations of SwiftUI's public scene constructors."""
from hashlib import sha256
from itertools import product
from pathlib import Path


def scene_symbol(identifier):
    return 'vsb' + sha256(('SwiftUI:' + identifier).encode()).hexdigest()[:16]


LAYER_BUILDERS = {'ImmersiveSpaceContentBuilder': 'Layer', 'CompositorContentBuilder': 'Compositor'}


def signature(owner, title, identified, mode, attribute='ContentBuilder'):
    # Match the complete normalized public declaration, including constraints.
    # ContentBuilder, ImmersiveSpaceContentBuilder and CompositorContentBuilder
    # can have identical selector spellings and must never substitute for one another.
    window = owner == 'WindowGroup'
    value = mode != 'plain'
    default = mode == 'default'
    data = 'D' if window else 'Data'
    content = ('C' if value else 'Content') if window else 'V'
    parameters, labels, generics, constraints = [], [], [], []
    if title:
        label = {'LocalizedStringResource': 'titleResource', 'LocalizedStringKey': 'titleKey'}.get(title, 'title')
        parameters.append(f'_ {label}: {title}')
        labels.append('_')
        if title == 'S':
            generics.append('S')
            constraints.append('S : StringProtocol')
    if identified:
        parameters.append('id: String')
        labels.append('id')
    if attribute in LAYER_BUILDERS:
        if window or title:
            raise ValueError('Compositor layers require an ImmersiveSpace')
        compositor = attribute == 'CompositorContentBuilder'
        content = 'C' if compositor else 'Content'
        if compositor:
            generics.append('C')
            constraints.append('Content == CompositorContentBuilder.Content<C>')
        if not value:
            constraints.append('Data == Never')
        if compositor:
            constraints.append('C : CompositorContent')
    elif not window:
        generics.append('V')
        constraints.append('Content == ImmersiveSpaceViewContent<V>')
        if not value:
            constraints.append('Data == Never')
        constraints.append('V : View')
    if value:
        if window:
            generics.extend(['D', 'C'])
            constraints.insert(0, 'Content == PresentedWindowContent<D, C>')
            constraints.extend(['D : Decodable', 'D : Encodable', 'D : Hashable', 'C : View'])
        parameters.append(f'for type: {data}.Type' + (f' = {data}.self' if default else ''))
        labels.append('for')
    builder = 'content' if value or (not window and not identified) else 'makeContent'
    if attribute == 'CompositorContentBuilder':
        builder = 'makeContent'
    binding = 'Binding<' + data + ('>' if default else '?>') if value else ''
    parameters.append(f'@{attribute} {builder}: @escaping ({binding}) -> {content}')
    labels.append(builder)
    if default:
        parameters.append(f'defaultValue: @escaping () -> {data}')
        labels.append('defaultValue')
    name = owner + '.init(' + ':'.join(labels) + ':)'
    generic = '<' + ', '.join(generics) + '>' if generics else ''
    clause = ' where ' + ', '.join(constraints) if constraints else ''
    return name, f'nonisolated init{generic}(' + ', '.join(parameters) + ')' + clause, builder


def emit_factory(emitter, row, owner, title, identified, mode, builder, attribute):
    symbol = scene_symbol(row['id'])
    layer = LAYER_BUILDERS.get(attribute, '')
    method = ('Create' + layer if mode == 'plain' else 'For' + layer + 'Value') + ('WithId' if identified else '')
    info = dict(module='SwiftUI', name=row['name'], id=row['id'], status='swift-wrapper',
                managed=f'SwiftBindings.SwiftUI.{owner}.{method}',
                imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')})
    # Two existing IDs already have a public VisionApplication.Main adapter.
    # Preserve their original coverage identities for existing applications.
    if not any(r['id'] == row['id'] and r['module'] == 'SwiftUI' and r['status'] == 'adapter'
               for r in emitter.report):
        emitter.report.append(info)
    formals, abi, passed, native, inputs = [], [], [], [], []
    steps = ['global::UIKit.MainThread.VerifyAccess();']
    if title:
        formals.append(('string' if title == 'S' else title) + ' title')
        steps.append('ArgumentNullException.ThrowIfNull(title);')
        if title == 'S':
            steps.append('var text = Encoding.UTF8.GetBytes(title);')
            abi.extend(['[In] byte[] text', 'nint textLength'])
            passed.extend(['text', 'text.Length'])
            native.extend(['_ text: UnsafeRawPointer?', '_ textLength: Int'])
            inputs.append('vsbString(text, textLength)')
        else:
            abi.append('SwiftHandle title')
            passed.append('title.Handle')
            native.append('_ title: UnsafeMutableRawPointer')
            module = 'Foundation' if title == 'LocalizedStringResource' else 'SwiftUI'
            inputs.append(f'vsbBorrow(title, {module}.{title}.self).value')
    prefix = ''
    if identified:
        formals.append('string id')
        steps.extend(['ArgumentException.ThrowIfNullOrWhiteSpace(id);', 'var name = Encoding.UTF8.GetBytes(id);'])
        abi.extend(['[In] byte[] name', 'nint length'])
        passed.extend(['name', 'name.Length'])
        native.extend(['_ name: UnsafeRawPointer?', '_ length: Int'])
        prefix = 'let id = vsbString(name, length); '
        inputs.append('id: id')
    scene_type = 'SwiftUI.' + owner
    if layer:
        # CompositorLayer conforms to both protocols on newer systems.
        # Supplying the exact generic type prevents swiftc from switching builders.
        result = 'CompositorLayer' if layer == 'Layer' else 'CompositorContentBuilder.Content<CompositorLayer>'
        scene_type += f'<{result}, ' + ('Never' if mode == 'plain' else 'String') + '>'
        renderer = 'global::SwiftBindings.CompositorServices.LayerRenderer'
        if mode == 'plain':
            formals.append(f'Action<{renderer}> content')
            inputs.append(builder + ': { factory.layer(nil) }')
        else:
            formals.append(f'Action<SceneValueBinding, {renderer}> content')
            inputs.append('for: String.self')
            shape = 'required' if mode == 'default' else 'optional'
            inputs.append(builder + ': { value in factory.layer(.' + shape + '(value)) }')
    elif mode == 'plain':
        formals.append('Func<View> content')
        inputs.append(builder + ': { VSBRoot(content: factory.make(nil)) }')
    else:
        formals.append('Func<SceneValueBinding, View> content')
        inputs.append('for: String.self')
        shape = 'required' if mode == 'default' else 'optional'
        inputs.append('content: { value in VSBValueRoot(value: value) { factory.make(.' + shape + '($0)) } }')
    if mode == 'default':
        formals.append('Func<string> defaultValue')
        steps.append('ArgumentNullException.ThrowIfNull(defaultValue);')
        inputs.append('defaultValue: { factory.initial() }')
    initial = 'defaultValue' if mode == 'default' else 'null'
    steps.append('ArgumentNullException.ThrowIfNull(content);')
    steps.append(f'using var factory = SceneFactory.Retain(content, {initial});')
    abi.append('SwiftHandle factory')
    passed.append('factory')
    native.append('_ raw: UnsafeMutableRawPointer')
    identity = 'id' if identified else 'null'
    steps.append(f'return new {owner}({symbol}({", ".join(passed)}), {identity}, {str(mode != "plain").lower()});')
    emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}({", ".join(abi)});
    /*available:{symbol}*/public static {owner} {method}({", ".join(formals)}) {{
        /*guard:{symbol}*/{" ".join(steps)}
    }}''')
    minimum = row['introduced'] if row['status'] == 'introduced-later' else None
    emitter.wrappers[len(emitter.swift)] = (symbol, info, minimum)
    emitter.swift.append(f'@MainActor public func {symbol}({", ".join(native)}) -> UnsafeMutableRawPointer {{ '
                         + prefix + 'let factory = vsbBorrow(raw, VSBSceneFactory.self).value; '
                         + f'let scene = {scene_type}({", ".join(inputs)}); '
                         + 'return vsbRetain(VSBSceneDefinition(scene, id: ' + ('id' if identified else 'nil') + ')) }')


def append_placement(emitter, rows, selector):
    expected = ('nonisolated func defaultWindowPlacement(_ makePlacement: @escaping '
                '(WindowLayoutRoot, WindowPlacementContext) -> WindowPlacement) -> some Scene')
    candidates = [r for r in rows if r['name'] == selector and r['declaration'].strip() == expected
                  and r['kind'] == 'method' and r['status'] in ('available', 'introduced-later')]
    if len(candidates) != 1 or not candidates[0]['introduced']:
        raise ValueError('Missing default window placement declaration ' + selector)
    row, = candidates
    source = Path(__file__).resolve().parent / 'adapters'
    helpers, entry = (source / 'Placement.swift').read_text().split('// entry point\n')
    emitter.swift.append(helpers.replace('@minimum@', row['introduced']))
    emitter.managed.append((source / 'Placement.cs.in').read_text())
    symbol = 'vsbdefaultwindowplacement'
    info = dict(module='SwiftUI', name=selector, id=row['id'], status='swift-wrapper',
                managed='SwiftBindings.SwiftUI.SceneConfiguration.DefaultWindowPlacement',
                imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')})
    emitter.report.append(info)
    minimum = row['introduced'] if row['status'] == 'introduced-later' else None
    emitter.wrappers[len(emitter.swift)] = (symbol, info, minimum)
    emitter.swift.append(entry)


def append(emitter, rows, settings):
    by_signature = {}
    for row in rows:
        if row['kind'] == 'init' and row['status'] in ('available', 'introduced-later'):
            decl = row['declaration'].strip().removeprefix('@export(implementation) ')
            by_signature.setdefault((row['name'], decl), []).append(row)
    emitter.managed.append('namespace SwiftBindings.SwiftUI {')
    append_value_semantics(emitter, rows, settings.get('enums', {}))
    if settings.get('placement'):
        append_placement(emitter, rows, settings['placement'])
    for owner, titles in settings['factories'].items():
        if owner not in ('WindowGroup', 'ImmersiveSpace') or (owner == 'ImmersiveSpace' and titles):
            raise ValueError('Unsupported SwiftUI scene factory ' + owner)
        emitter.managed.append(f'public sealed partial class {owner} {{')
        attributes = ['ContentBuilder']
        if owner == 'ImmersiveSpace':
            for kind in settings.get('layerBuilders', []):
                if kind not in LAYER_BUILDERS or kind in attributes:
                    raise ValueError('Invalid immersive content builder ' + kind)
                attributes.append(kind)
        for title, identified, mode, attribute in product(
                [None, *titles], [False, True], ['plain', 'optional', 'default'], attributes):
            name, declaration, builder = signature(owner, title, identified, mode, attribute)
            matches = by_signature.get((name, declaration), [])
            if len(matches) != 1:
                raise ValueError(f'Expected one public {name}: {declaration}, found {len(matches)}')
            emit_factory(emitter, matches[0], owner, title, identified, mode, builder, attribute)
        emitter.managed.append('}')
    emitter.managed.append('}')


def append_value_semantics(emitter, rows, settings):
    # The two callback enums already have public C# values. Keep those names
    # and marshal them by case, never by assuming a Swift enum's ABI layout.
    for owner, spec in settings.items():
        managed = spec['managed']
        extensions = managed + 'Extensions'
        helper = 'vsbRead' + managed
        cases = []
        for index, name in enumerate(spec['cases'], 1):
            if not any(r['name'] == owner + '.' + name and r['kind'] == 'enum.case'
                       and r['status'] == 'available' for r in rows):
                raise ValueError('Missing SwiftUI case ' + owner + '.' + name)
            cases.append(f'case {index}: return .{name}')
        emitter.swift.append(f'private func {helper}(_ index: UInt8) -> SwiftUI.{owner} {{ switch index {{ '
                             + '; '.join(cases) + '; default: preconditionFailure("Invalid case") } }')
        emitter.managed.append(f'public static class {extensions} {{')
        emitter.managed.append(f'    private static byte Code({managed} value) => value switch {{')
        for index, name in enumerate(spec['cases'], 1):
            emitter.managed.append(f'        {managed}.{name[:1].upper() + name[1:]} => {index},')
        emitter.managed.append('        _ => throw new ArgumentOutOfRangeException(nameof(value)) };')
        operations = [
            ('hash(into:)', 'func hash(into hasher: inout Hasher)', 'HashInto'),
            ('hashValue', 'var hashValue: Int { get }', 'GetSwiftHashValue'),
            ('==(_:_:)', f'static func == (a: {owner}, b: {owner}) -> Bool', 'AreEqual'),
        ]
        if spec.get('ordered'):
            operations.append(('<(_:_:)', f'static func < (a: {owner}, b: {owner}) -> Bool', 'LessThan'))
        for selector, declaration, method in operations:
            target = owner + '.' + selector
            candidates = [r for r in rows if r['name'] == target and r['status'] == 'available'
                          and r['declaration'].strip() == declaration]
            if len(candidates) != 1:
                raise ValueError(f'Expected exactly one supported {target}, found {len(candidates)}')
            row, = candidates
            symbol = scene_symbol(row['id'])
            info = dict(module='SwiftUI', name=target, id=row['id'], status='swift-wrapper',
                        managed=f'SwiftBindings.SwiftUI.{extensions}.{method}',
                        imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')})
            emitter.report.append(info)
            emitter.wrappers[len(emitter.swift)] = (symbol, info, None)
            if method == 'HashInto':
                signature = '_ value: UInt8, _ hasher: UnsafeMutableRawPointer'
                native_type, result, exported = 'Void', 'void', 'void'
                operation = helper + '(value).hash(into: &vsbBorrow(hasher, Swift.Hasher.self).value)'
                parameters = 'byte value, SwiftHandle hasher'
                extra = ', global::SwiftBindings.SwiftHasher hasher'
                body = ('ArgumentNullException.ThrowIfNull(hasher); lock (hasher.Handle) '
                        + symbol + '(Code(value), hasher.Handle);')
            elif method == 'GetSwiftHashValue':
                signature = '_ value: UInt8'
                native_type, result, exported = 'Int', 'nint', 'nint'
                operation = helper + '(value).hashValue'
                parameters, extra = 'byte value', ''
                body = 'return ' + symbol + '(Code(value));'
            else:
                signature = '_ value: UInt8, _ other: UInt8'
                native_type, result, exported = 'UInt8', 'byte', 'bool'
                op = '==' if method == 'AreEqual' else '<'
                operation = f'{helper}(value) {op} {helper}(other) ? 1 : 0'
                parameters, extra = 'byte value, byte other', f', {managed} other'
                body = 'return ' + symbol + '(Code(value), Code(other)) != 0;'
            emitter.swift.append(f'public func {symbol}({signature}) -> {native_type} {{ {operation} }}')
            emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {result} {symbol}({parameters});
    /*available:{symbol}*/public static {exported} {method}(this {managed} value{extra}) {{
        /*guard:{symbol}*/{body}
    }}''')
        emitter.managed.append('}')
