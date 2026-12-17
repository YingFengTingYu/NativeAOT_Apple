"""Bind item provider callbacks without confusing them with Transferable payloads."""

PROVIDER = 'global::Foundation.NSItemProvider'
TYPES = 'global::SwiftBindings.UniformTypeIdentifiers.UTType[]'
DECLARATIONS = {
    'nonisolated func itemProvider(_ action: Optional<() -> NSItemProvider?>) -> some View':
        ('View.itemProvider(_:)', 'ItemProvider', 'provider'),
    'nonisolated func onDrag(_ data: @escaping () -> NSItemProvider) -> some View':
        ('View.onDrag(_:)', 'OnDrag', 'drag'),
    'nonisolated func onDrag<V>(_ data: @escaping () -> NSItemProvider, @ContentBuilder preview: () -> V) -> some View where V : View':
        ('View.onDrag(_:preview:)', 'OnDrag', 'preview'),
    'nonisolated func onDrop(of supportedContentTypes: [UTType], delegate: any DropDelegate) -> some View':
        ('View.onDrop(of:delegate:)', 'OnDrop', 'delegate'),
    'func hasItemsConforming(to contentTypes: [UTType]) -> Bool':
        ('DropInfo.hasItemsConforming(to:)', 'HasItemsConforming', 'has'),
    'func itemProviders(for contentTypes: [UTType]) -> [NSItemProvider]':
        ('DropInfo.itemProviders(for:)', 'ItemProviders', 'items'),
}
for point in (False, True):
    argument = ', CGPoint' if point else ''
    signature = ('nonisolated func onDrop(of supportedContentTypes: [UTType], isTargeted: Binding<Bool>?, '
                 f'perform action: @escaping ([NSItemProvider]{argument}) -> Bool) -> some View')
    DECLARATIONS[signature] = ('View.onDrop(of:isTargeted:perform:)', 'OnDrop', 'point' if point else 'drop')


def wrapper(role, method):
    symbol = 'vsbitems' + role
    info = role in ('has', 'items')
    owner = 'DropInfo' if info else 'AnyView'
    native = ['_ me: UnsafeMutableRawPointer']
    pinvoke, args, public = ['SwiftHandle me'], ['Handle'], []
    cs, swift = [], [f'let value = vsbBorrow(me, SwiftUI.{owner}.self).value']

    def handle(name, formal, prepare, optional=False):
        public.append(formal)
        cs.append('using var ' + name + ' = ' + prepare + ';')
        pinvoke.append('SwiftHandle ' + name)
        native.append(f'_ {name}: UnsafeMutableRawPointer' + ('?' if optional else ''))
        args.append(name + (' ?? SwiftHandle.Nil' if optional else ''))

    if not info:
        cs.append('global::UIKit.MainThread.VerifyAccess();')
    if role not in ('provider', 'drag', 'preview'):
        handle('types', TYPES + ' contentTypes', 'SwiftHandle.Pack(contentTypes, static type => type.Handle)')
        swift.append('let accepted = vsbUnpackArray(types, UniformTypeIdentifiers.UTType.self)')

    result, ctype, swift_type = 'AnyView', 'nint', 'UnsafeMutableRawPointer'
    if role == 'has':
        result, ctype, swift_type = 'bool', 'byte', 'UInt8'
        swift.append('return value.hasItemsConforming(to: accepted) ? 1 : 0')
    elif role == 'items':
        result = PROVIDER + '[]'
        swift.append('return vsbRetain(value.itemProviders(for: accepted) as [AnyObject])')
    elif role == 'provider':
        handle('factory', f'Func<{PROVIDER}?>? action', 'action == null ? null : ViewTrigger.Retain(action)', True)
        swift.append('let owner = factory.map { vsbBorrow($0, VSBTrigger.self).value }')
        swift.append('let action: (() -> NSItemProvider?)? = owner.map { trigger in { [weak trigger] in trigger?.provideItem() } }')
        content = 'value.itemProvider(action)'
    else:
        if role in ('drag', 'preview'):
            handle('callback', f'Func<{PROVIDER}> data', 'ViewTrigger.Retain(data)')
        elif role == 'delegate':
            handle('callback', 'DropDelegate receiver', 'ViewTrigger.Retain(receiver)')
        else:
            point = ', global::CoreGraphics.CGPoint' if role == 'point' else ''
            public.append('BoolBinding? isTargeted')
            args.append('isTargeted?.Handle ?? SwiftHandle.Nil')
            pinvoke.append('SwiftHandle state')
            native.append('_ state: UnsafeMutableRawPointer?')
            handle('callback', f'Func<{PROVIDER}[]{point}, bool> perform', 'ViewTrigger.Retain(perform)')
        swift.append('let owner = vsbBorrow(callback, VSBTrigger.self).value')
        if role in ('drag', 'preview'):
            payload = '{ [weak owner] in owner?.provideItem() ?? NSItemProvider() }'
            if role == 'preview':
                handle('builder', 'Func<View> preview', 'PresentationFactory.Retain(preview)')
                swift.append('let factory = vsbBorrow(builder, VSBPresentationFactory.self).value')
                content = f'value.onDrag({payload}, preview: {{ factory.build() }})'
            else:
                content = f'value.onDrag({payload})'
        elif role == 'delegate':
            content = 'value.onDrop(of: accepted, delegate: VSBItemDrops(owner: owner))'
        else:
            call = '$0, at: $1' if role == 'point' else '$0'
            swift.append('let observed = state.map { vsbBorrow($0, VSBBoolState.self).value }')
            swift.append('let target = observed.map(vsbDropTarget)')
            content = ('value.onDrop(of: accepted, isTargeted: target, perform: '
                       f'{{ [weak owner] in owner?.receiveItems({call}) ?? false }})')
    if not info:
        holder = '(owner, observed)' if role in ('point', 'drop') else 'owner'
        swift.append(f'return vsbRetain(SwiftUI.AnyView(VSBActionLifetime(handler: {holder}, content: {content})))')
    invoked = f'{symbol}({", ".join(args)})'
    if role == 'has':
        cs.append(f'return {invoked} != 0;')
    elif role == 'items':
        cs.append(f'return global::SwiftBindings.SwiftUI.ItemProviders.Read({invoked});')
    else:
        cs.append(f'return new AnyView({invoked});')
    actor = '' if info else '@MainActor '
    source = f'{actor}public func {symbol}({", ".join(native)}) -> {swift_type} {{ ' + '; '.join(swift) + ' }'
    managed = f"""namespace SwiftBindings.SwiftUI {{
public sealed partial class {owner} {{
    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {ctype} {symbol}({', '.join(pinvoke)});
    /*available:{symbol}*/public {result} {method}({', '.join(public)}) {{
        /*guard:{symbol}*/{' '.join(cs)}
    }}
}}
}}"""
    return symbol, owner + '.' + method, source, managed


def append(emitter, rows):
    emitted = set()
    for row in rows:
        if row['kind'] != 'method' or row['status'] not in ('available', 'introduced-later'):
            continue
        spec = DECLARATIONS.get(row['declaration'].strip())
        if not spec or row['name'] != spec[0]:
            continue
        name, method, role = spec
        if role in emitted:
            raise ValueError('Ambiguous provider overload ' + name)
        emitted.add(role)
        symbol, projection, swift, managed = wrapper(role, method)
        info = dict(module='SwiftUI', id=row['id'], name=name, status='swift-wrapper',
                    managed='SwiftBindings.SwiftUI.' + projection,
                    imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')})
        emitter.report.append(info)
        minimum = row['introduced'] if row['status'] == 'introduced-later' else None
        emitter.wrappers[len(emitter.swift)] = (symbol, info, minimum)
        emitter.swift.append(swift)
        emitter.managed.append(managed)
