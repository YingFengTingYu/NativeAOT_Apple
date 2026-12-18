"""Close SwiftUI Tab builders over Never, String and Optional<String> selections."""
import hashlib

# All three have distinct Swift types even though the C ABI uses opaque pointers.
FAMILIES = {'Never': 'Tab', 'String': 'StringTab', 'String?': 'OptionalStringTab'}


def plan(name, text, params):
    """Require the full declaration including label, result builder and same-type constraints."""
    if not name.startswith('Tab.init('):
        return
    labels = name[len('Tab.init('):-1].split(':')[:-1]
    if len(params) != len(labels) or not labels or len(set(labels)) != len(labels):
        return
    kinds = dict(zip(labels, params))
    title = kinds.get('_')
    role = 'role' in kinds
    label = 'label' in kinds
    if title and (label or labels[1:2] not in (['image'], ['systemImage'])):
        return
    args, lowered, generic, constraints = [], [], [], []
    if title:
        spelling = {'S': 'title', 'LocalizedStringKey': 'titleKey', 'LocalizedStringResource': 'titleResource'}
        if title not in spelling:
            return
        if title == 'S':
            generic.append('S')
        image = labels[1]
        args += [f'_ {spelling[title]}: {title}', image + ': String']
        lowered += [('_', 'String' if title == 'S' else title), (image, 'String')]
    value = kinds.get('value')
    optional = 'T' if title else 'V'
    if value == optional:
        generic.append(optional)
        constraints.append(f'Value == {optional}?')
    elif value not in (None, 'Value'):
        return
    selection = 'Never' if value is None else 'String' if value == 'Value' else 'String?'
    if value:
        args.append('value: ' + value)
        lowered.append(('value', 'String'))
    if role:
        args.append('role: TabRole?')
        lowered.append(('role', 'TabRole?'))
    args.append('@ContentBuilder content: () -> Content')
    lowered.append(('content', 'view'))
    if label:
        args.append('@ContentBuilder label: () -> Label')
        lowered.append(('label', 'view'))
        label_type = 'AnyView'
    else:
        label_type = 'DefaultTabLabel' if title or role else 'EmptyView'
        constraints.append('Label == ' + label_type)
    if title == 'S':
        constraints.append('S : StringProtocol')
    if value == optional:
        constraints.append(optional + ' : Hashable')
    prefix = 'nonisolated ' if value else ''
    signature = prefix + 'init' + ('<' + ', '.join(generic) + '>' if generic else '')
    signature += '(' + ', '.join(args) + ')'
    if constraints:
        signature += ' where ' + ', '.join(constraints)
    if text.strip() != signature or [k for k, _ in lowered] != labels:
        return
    expected = {'image': 'String', 'systemImage': 'String', 'role': 'TabRole?', 'content': '() -> Content',
                'label': '() -> Label', 'value': value, '_': title}
    if any(expected[k] != v for k, v in kinds.items()):
        return
    return lowered, {'Value': selection, 'Content': 'AnyView', 'Label': label_type}


def handles(emitter):
    for name in FAMILIES.values():
        emitter.managed.append(f'''namespace SwiftBindings.SwiftUI {{
    public sealed partial class {name} : IDisposable {{
        internal SwiftHandle Handle {{ get; }}
        internal {name}(nint retained) => Handle = new SwiftHandle(retained);
        public void Dispose() => Handle.Dispose();
    }}
}}''')


def view_plan(declaration):
    if declaration == ('nonisolated init<C>(@TabContentBuilder<Never> content: () -> C) where SelectionValue == Never, '
                       'Content == TabContentBuilder<Never>.Content<C>, C : TabContent'):
        return {'SelectionValue': 'Never'}
    if declaration == ('nonisolated init<C>(selection: Binding<SelectionValue>, @TabContentBuilder<SelectionValue> '
                       'content: () -> C) where Content == TabContentBuilder<SelectionValue>.Content<C>, C : TabContent'):
        return {'SelectionValue': 'String or String?'}


def append_views(emitter, rows):
    for row in rows:
        if not (row['name'].startswith('TabView.init(') and row['kind'] == 'init'
                and row['status'] in ('available', 'introduced-later')):
            continue
        spec = view_plan(row['declaration'].strip())
        if not spec:
            continue
        bound = spec['SelectionValue'] != 'Never'
        symbol = 'vsbtabs' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
        method = 'CreateTabView'
        entry = dict(module='SwiftUI', id=row['id'], name=row['name'], contentBuilder=True,
                     builderSpecialization=spec, status='swift-wrapper',
                     managed='SwiftBindings.SwiftUI.ViewFactory.' + method,
                     imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')})
        emitter.report.append(entry)
        minimum = row['introduced'] if row['status'] == 'introduced-later' else None
        emitter.wrappers[len(emitter.swift)] = (symbol, entry, minimum)
        if bound:
            signature = '_ selection: UnsafeMutableRawPointer, _ optional: UInt8, '
            body = r'''
    @MainActor func make<V: Hashable>(_ type: V.Type) -> SwiftUI.AnyView {
        let state = vsbBorrow(selection, VSBObservedState<V>.self).value
        let tabs = vsbUnpackArray(raw, SwiftUI.AnyTabContent<V>.self)
        return AnyView(VSBBoundContent(state: state) { binding in
            AnyView(SwiftUI.TabView(selection: binding) {
                SwiftUI.ForEach(tabs.indices, id: \.self) { tabs[$0] }
            })
        })
    }
    return vsbRetain(optional == 0 ? make(String.self) : make(Optional<String>.self))'''
        else:
            signature = ''
            body = r'''
    let tabs = vsbUnpackArray(raw, SwiftUI.AnyTabContent<Never>.self)
    return vsbRetain(AnyView(SwiftUI.TabView {
        SwiftUI.ForEach(tabs.indices, id: \.self) { tabs[$0] }
    }))'''
        emitter.swift.append(f'@MainActor public func {symbol}({signature}_ raw: UnsafeMutableRawPointer) '
                             '-> UnsafeMutableRawPointer {' + body + '\n}')
        abi = 'SwiftHandle selection, byte optional, ' if bound else ''
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}({abi}SwiftHandle items);''')
        for value, handle in FAMILIES.items():
            if bound != (value != 'Never'):
                continue
            binding = 'OptionalStringBinding' if value == 'String?' else 'StringBinding'
            param = f'{binding} selection, ' if bound else ''
            guard = 'ArgumentNullException.ThrowIfNull(selection);' if bound else ''
            args = f'selection.Handle, {int(value == "String?")}, ' if bound else ''
            emitter.managed.append(f'''    /*available:{symbol}*/public static AnyView {method}({param}params {handle}[] tabs) {{
        /*guard:{symbol}*/global::UIKit.MainThread.VerifyAccess();
        {guard}
        ArgumentNullException.ThrowIfNull(tabs);
        using var items = SwiftHandle.Pack(tabs, static tab => tab.Handle);
        return new AnyView({symbol}({args}items));
    }}''')
