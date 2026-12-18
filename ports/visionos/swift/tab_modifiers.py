'''Generate typed AnyTabContent modifiers without exposing Swift's opaque return types.'''
import hashlib
import tab_builders

TITLES = {'S', 'LocalizedStringResource', 'LocalizedStringKey', 'Text'}
PLACEMENT = 'AdaptableTabBarPlacement...'
SPECIAL = {
    'accessibilityIdentifier(_:isEnabled:)': ('String', 'Bool'),
    'contextMenu(menuItems:)': ('() -> M',),
    'sectionActions(content:)': ('() -> Content',),
    'swipeActions(edge:allowsFullSwipe:content:)': ('HorizontalEdge', 'Bool', '() -> T'),
    'defaultVisibility(_:for:)': ('Visibility', PLACEMENT),
    'customizationBehavior(_:for:)': ('TabCustomizationBehavior', PLACEMENT),
    'tabPlacement(_:)': ('TabPlacement',),
    'springLoadingBehavior(_:)': ('SpringLoadingBehavior',),
    'defaultSectionExpansion(_:)': ('TabSectionExpansion',),
    'customizationID(_:)': ('String',),
    'disabled(_:)': ('Bool',),
    'hidden(_:)': ('Bool',),
}


def supported(row):
    name = row['name'].removeprefix('TabContent.')
    params = tuple(row['parameters'])
    if (row['kind'] != 'method' or not row['name'].startswith('TabContent.') or
            row['result'] != 'some TabContent<Self.TabValue>' or row['status'] not in ('available', 'introduced-later')):
        return False
    if name in SPECIAL:
        return params == SPECIAL[name]
    if name in ('accessibilityLabel(_:isEnabled:)', 'accessibilityHint(_:isEnabled:)', 'accessibilityValue(_:isEnabled:)'):
        return len(params) == 2 and params[0] in TITLES and params[1] == 'Bool'
    if name == 'accessibilityInputLabels(_:isEnabled:)':
        return len(params) == 2 and params[0] in ('[S]', '[LocalizedStringKey]', '[Text]') and params[1] == 'Bool'
    if name == 'help(_:)':
        return len(params) == 1 and params[0] in TITLES
    if name == 'badge(_:)':
        return len(params) == 1 and params[0] in (TITLES - {'Text'} | {'Text?', 'Int'})
    return False


def append(emitter, rows):
    emitter.managed.append('namespace SwiftBindings.SwiftUI {')
    for row in rows:
        if supported(row):
            emit(emitter, row)
    emitter.managed.append('}')


def emit(emitter, row):
    name, _, labels = row['name'].split('.')[1].partition('(')
    labels = labels.rstrip(')').split(':')[:-1]
    token = 'vsbtabmod' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
    method = name[0].upper() + name[1:]
    entry = dict(module='SwiftUI', id=row['id'], name=row['name'], status='swift-wrapper',
                 managed='SwiftBindings.SwiftUI.StringTab.' + method,
                 imports={'call': dict(method=token, entryPoint='@' + token + '@')})
    emitter.report.append(entry)
    floor = row['introduced'] if row['status'] == 'introduced-later' else None
    emitter.wrappers[len(emitter.swift)] = token, entry, floor
    swift = ['_ raw: UnsafeMutableRawPointer', '_ selection: UInt8']
    abi = ['SwiftHandle tab', 'byte selection']
    passed = []
    managed = []
    setup = []
    actual = []
    check = ''
    placements = None
    if len(labels) != len(row['parameters']):
        raise ValueError('Incorrect TabContent labels for ' + row['name'])
    for i, (label, typ) in enumerate(zip(labels, row['parameters'])):
        arg = 'arg' + str(i)
        raw = 'p' + str(i)
        pointer = f'_ {raw}: UnsafeMutableRawPointer'
        cs = f'SwiftHandle {raw}'
        if typ in ('S', 'String'):
            managed.append('string ' + arg)
            setup.append(f'var bytes = Encoding.UTF8.GetBytes({arg});')
            swift.extend([f'_ {raw}: UnsafeRawPointer?', '_ length: Int'])
            abi.extend(['byte[] text', 'nint length'])
            passed.extend(['bytes', 'bytes.Length'])
            value = f'vsbString({raw}, length)'
        elif typ in ('Int', 'Bool'):
            flag = typ == 'Bool'
            managed.append(('bool ' if flag else 'nint ') + arg + (' = true' if label == 'isEnabled' else ''))
            swift.append(f'_ {raw}: ' + ('UInt8' if flag else 'Int'))
            abi.append(('byte ' if flag else 'nint ') + raw)
            passed.append(f'(byte)({arg} ? 1 : 0)' if flag else arg)
            value = raw + (' != 0' if flag else '')
        elif typ.startswith('() -> '):
            managed.append('Func<View> content')
            swift.extend(['_ context: Int', '_ make: @convention(c) (Int) -> UnsafeMutableRawPointer?'])
            abi.extend(['nint context', 'delegate* unmanaged<nint, nint> make'])
            setup.append('using var factory = new ContentFactory(content);')
            passed.extend(['factory.Context', '&ContentFactory.Make'])
            check = 'factory.Check(result);'
            value = '{ vsbBuildView(context, make) }'
        elif typ.startswith('[') or typ == PLACEMENT:
            element = 'AdaptableTabBarPlacement' if typ == PLACEMENT else typ[1:-1]
            managed.append(('params ' if typ == PLACEMENT else '') +
                           ('string' if element == 'S' else element) + '[] ' + arg)
            swift.append(pointer)
            abi.append(cs)
            passed.append('list')
            if element == 'S':
                setup.append(f'using var list = StringLabels.Pack({arg});')
                value = f'vsbBorrow({raw}, [String].self).value'
            else:
                setup.append(f'using var list = SwiftHandle.Pack({arg}, static item => item.Handle);')
                value = f'vsbUnpackArray({raw}, SwiftUI.{element}.self)'
            if typ == PLACEMENT:
                entry['toolbarArity'] = 3
                setup.insert(0, f'ArgumentNullException.ThrowIfNull({arg});')
                setup.insert(1, f'if ({arg}.Length > 3) throw new ArgumentOutOfRangeException(nameof({arg}));')
                placements = value
                continue
        else:
            managed.append(typ + ' ' + arg)
            abi.append(cs)
            nullable = typ.endswith('?')
            swift.append(pointer + ('?' if nullable else ''))
            if not nullable:
                setup.append(f'ArgumentNullException.ThrowIfNull({arg});')
            passed.append(arg + ('?.Handle ?? SwiftHandle.Nil' if nullable else '.Handle'))
            namespace = 'Foundation' if typ == 'LocalizedStringResource' else 'SwiftUI'
            native = namespace + '.' + typ.removesuffix('?')
            value = (raw + '.map { vsbBorrow($0, ' + native + '.self).value }' if nullable
                     else f'vsbBorrow({raw}, {native}.self).value')
        actual.append(('' if label == '_' else label + ': ') + value)

    def invoke(suffix=''):
        return 'return vsbRetain(SwiftUI.AnyTabContent<V>(tab.' + name + '(' + ', '.join(actual) + suffix + ')))'

    body = invoke()
    if placements:
        body = 'let items = ' + placements + '\n        switch items.count {\n'
        for count in range(4):
            suffix = ', for: ' + ', '.join(f'items[{i}]' for i in range(count)) if count else ''
            body += f'        case {count}: ' + invoke(suffix) + '\n'
        body += '        default: preconditionFailure("Unsupported tab placement count")\n        }'
    emitter.swift.append(f'''@MainActor public func {token}({", ".join(swift)}) -> UnsafeMutableRawPointer {{
    @MainActor func apply<V: Hashable>(_ type: V.Type) -> UnsafeMutableRawPointer {{
        let tab = vsbBorrow(raw, SwiftUI.AnyTabContent<V>.self).value
        {body}
    }}
    switch selection {{
    case 0: return apply(Never.self)
    case 1: return apply(String.self)
    default: return apply(Optional<String>.self)
    }}
}}''')
    for index, alias in enumerate(tab_builders.FAMILIES.values()):
        prologue = '\n        '.join(setup)
        steps = '\n        '.join(x for x in (prologue, f'var result = {token}(Handle, {index}, {", ".join(passed)});',
                                               check, f'return new {alias}(result);') if x)
        emitter.managed.append(f'''public sealed partial class {alias} {{
    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern unsafe nint {token}({", ".join(abi)});
    /*available:{token}*/public unsafe {alias} {method}({", ".join(managed)}) {{
        /*guard:{token}*/global::UIKit.MainThread.VerifyAccess();
        {steps}
    }}
}}''')
