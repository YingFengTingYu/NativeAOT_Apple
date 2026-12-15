"""Checked closed specializations of SwiftUI's public View-based scene constructors."""
from hashlib import sha256
from itertools import product


def signature(owner, title, identified, mode):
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
    if not window:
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
    binding = 'Binding<' + data + ('>' if default else '?>') if value else ''
    parameters.append(f'@ContentBuilder {builder}: @escaping ({binding}) -> {content}')
    labels.append(builder)
    if default:
        parameters.append(f'defaultValue: @escaping () -> {data}')
        labels.append('defaultValue')
    name = owner + '.init(' + ':'.join(labels) + ':)'
    generic = '<' + ', '.join(generics) + '>' if generics else ''
    clause = ' where ' + ', '.join(constraints) if constraints else ''
    return name, f'nonisolated init{generic}(' + ', '.join(parameters) + ')' + clause, builder


def emit_factory(emitter, row, owner, title, identified, mode, builder):
    symbol = 'vsb' + sha256(('SwiftUI:' + row['id']).encode()).hexdigest()[:16]
    method = ('Create' if mode == 'plain' else 'ForValue') + ('WithId' if identified else '')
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
    if mode == 'plain':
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
                         + f'let scene = SwiftUI.{owner}({", ".join(inputs)}); '
                         + 'return vsbRetain(VSBSceneDefinition(scene, id: ' + ('id' if identified else 'nil') + ')) }')


def append(emitter, rows, settings):
    by_signature = {}
    for row in rows:
        if row['kind'] == 'init' and row['status'] in ('available', 'introduced-later'):
            decl = row['declaration'].strip().removeprefix('@export(implementation) ')
            by_signature.setdefault((row['name'], decl), []).append(row)
    emitter.managed.append('namespace SwiftBindings.SwiftUI {')
    for owner, titles in settings.items():
        if owner not in ('WindowGroup', 'ImmersiveSpace') or (owner == 'ImmersiveSpace' and titles):
            raise ValueError('Unsupported SwiftUI scene factory ' + owner)
        emitter.managed.append(f'public sealed partial class {owner} {{')
        for title, identified, mode in product([None, *titles], [False, True], ['plain', 'optional', 'default']):
            name, declaration, builder = signature(owner, title, identified, mode)
            matches = by_signature.get((name, declaration), [])
            if len(matches) != 1:
                raise ValueError(f'Expected one public {name}: {declaration}, found {len(matches)}')
            emit_factory(emitter, matches[0], owner, title, identified, mode, builder)
        emitter.managed.append('}')
    emitter.managed.append('}')
