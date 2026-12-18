"""Specialize numeric TextField bindings and escaping editing callbacks."""
import hashlib
from table_builders import TITLE, heading_parts

TITLE_DECL = {'S': '_ title: S', 'LocalizedStringKey': '_ titleKey: LocalizedStringKey',
              'LocalizedStringResource': '_ titleResource: LocalizedStringResource'}
CALLBACKS = {'onEditingChanged': '@escaping (Bool) -> Void', 'onCommit': '@escaping () -> Void'}


def plan(name, text, params):
    if not name.startswith('TextField.init(') or not params:
        return
    title = params[0] if params[0] in TITLE_DECL else None
    prefix = ['_'] if title else []
    label = not title
    fields = [TITLE_DECL[title]] if title else []
    types = [title] if title else []
    generic = ['S'] if title == 'S' else []
    where = ['S : StringProtocol'] if title == 'S' else []
    spec = {'Label': 'AnyView' if label else 'Text'}
    if title == 'S':
        spec['S'] = 'String'
    arg = params[int(bool(title)):]
    if len(arg) < 2:
        return
    optional = arg[0] == 'Binding<F.FormatInput?>'
    if arg[1] == 'F' and arg[0] in ('Binding<F.FormatInput>', 'Binding<F.FormatInput?>'):
        generic.append('F')
        where.extend(['F : ParseableFormatStyle', 'F.FormatOutput == String'])
        fields.extend(['value: ' + arg[0], 'format: F'])
        prefix.extend(['value', 'format'])
        spec['F'] = 'FloatingPointFormatStyle<Double>'
        method = 'CreateOptionalNumber' if optional else 'CreateNumber'
    elif arg[:2] == ['Binding<V>', 'Formatter']:
        generic.append('V')
        fields.extend(['value: Binding<V>', 'formatter: Formatter'])
        prefix.extend(['value', 'formatter'])
        spec['V'] = 'Double'
        method = 'CreateFormattedNumber'
    else:
        return
    types.extend(arg[:2])
    if len(arg) > 2 and arg[2] == 'Text?':
        fields.append('prompt: Text?' + (' = nil' if label or 'F' in spec else ''))
        types.append('Text?')
        prefix.append('prompt')
    elif 'F' in spec or label:
        return
    if label:
        prefix.append('label')
        fields.append('@ContentBuilder label: () -> Label')
        types.append('() -> Label')
    for key, callback in CALLBACKS.items():
        if key + ':' in name:
            prefix.append(key)
            fields.append(key + ': ' + callback)
            types.append(callback.removeprefix('@escaping '))
    expected = 'nonisolated init<' + ', '.join(generic) + '>(' + ', '.join(fields) + ')'
    if where:
        expected += ' where ' + ', '.join(where)
    if (params == types and name == 'TextField.init(' + ':'.join(prefix) + ':)' and
            text.removeprefix('@export(implementation) ') == expected):
        return method, spec, title, optional, prefix


def state(emitter, optional):
    name = 'OptionalNumberBinding' if optional else 'NumberBinding'
    ty = 'Double?' if optional else 'Double'
    cs = 'double?' if optional else 'double'
    token = 'vsb' + name.lower()
    state_type = 'VSBObservedState<' + ty + '>'
    value = 'present == 0 ? nil : input' if optional else 'input'
    send = 'number.map { String($0.bitPattern) }' if optional else 'String(number.bitPattern)'
    read = 'number.map { vsbCopy(String($0.bitPattern)) }' if optional else 'vsbCopy(String(number.bitPattern))'
    values = 'value ?? 0, value.HasValue ? (byte)1 : (byte)0' if optional else 'value, 1'
    nil = 'null' if optional else 'throw new InvalidOperationException("Missing number.")'
    emitter.swift.append(f'''@MainActor public func {token}(_ input: Double, _ present: UInt8, _ callback: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {{
    let action = callback.map {{ vsbBorrow($0, VSBViewAction.self).value }}
    return vsbRetain({state_type}({value}) {{ number in action?.changed({send}) }})
}}
@MainActor public func {token}read(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {{
    let number = vsbBorrow(raw, {state_type}.self).value.value
    return {read}
}}
@MainActor public func {token}write(_ raw: UnsafeMutableRawPointer, _ input: Double, _ present: UInt8) {{
    let state = vsbBorrow(raw, {state_type}.self).value
    let next: {ty} = {value}
    if !state.equal(state.value, next) {{ state.value = next }}
}}''')
    def abi(suffix, result, arguments):
        return f'''    [DllImport("__Internal", EntryPoint = "@{token}{suffix}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {result} {token}{suffix}({arguments});'''
    emitter.managed.append(f'''public sealed class {name} : IDisposable {{
    internal SwiftHandle Handle {{ get; }}
{abi('', 'nint', 'double value, byte present, SwiftHandle callback')}
{abi('read', 'nint', 'SwiftHandle state')}
{abi('write', 'void', 'SwiftHandle state, double value, byte present')}
    static {cs} Read(string? bits) => bits == null ? {nil} :
        BitConverter.UInt64BitsToDouble(ulong.Parse(bits, global::System.Globalization.CultureInfo.InvariantCulture));
    public {name}({cs} value, Action<{cs}>? changed = null) {{
        global::UIKit.MainThread.VerifyAccess();
        Action<string?>? notify = changed == null ? null : bits => changed(Read(bits));
        using var callback = ViewAction.Retain(notify);
        Handle = new SwiftHandle({token}({values}, callback ?? SwiftHandle.Nil));
    }}
    public {cs} Value {{
        get {{
            global::UIKit.MainThread.VerifyAccess();
            var raw = {token}read(Handle);
            return Read(raw == 0 ? null : SwiftHandle.Read(raw));
        }}
        set {{
            global::UIKit.MainThread.VerifyAccess();
            {token}write(Handle, {values});
        }}
    }}
    public void Dispose() => Handle.Dispose();
}}''')


def append(emitter, rows):
    emitter.managed.append('namespace SwiftBindings.SwiftUI {')
    for optional in (False, True):
        state(emitter, optional)
    emitter.managed.append('public static partial class TextField {')
    seen = set()
    for row in rows:
        if row['status'] not in ('available', 'introduced-later') or not row['name'].startswith('TextField.init('):
            continue
        recipe = plan(row['name'], row['declaration'], row['parameters'])
        if not recipe:
            continue
        method, spec, title, optional, labels = recipe
        token = 'vsbnumeric' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
        formal, abi, args, pre, native, setup, inputs = [], [], [], [], [], [], []
        if title:
            cs, arg, raw, heading, prepare = heading_parts(title)
            formal.append(TITLE[title] + ' title')
            abi.append(cs)
            args.append(arg)
            native.append(raw)
            setup.append('let title = ' + heading)
            pre.append(prepare)
            inputs.append('title')
        formal.append(('Optional' if optional else '') + 'NumberBinding number')
        abi.append('SwiftHandle state')
        args.append('number.Handle')
        pre.append('ArgumentNullException.ThrowIfNull(number);')
        native.append('_ input: UnsafeMutableRawPointer')
        setup.append('let state = vsbBorrow(input, VSBObservedState<Double' + ('?' if optional else '') + '>.self).value')
        inputs.append('value: value')
        if 'F' in spec:
            inputs.append('format: Foundation.FloatingPointFormatStyle<Double>.number')
        else:
            formal.append('global::Foundation.NSNumberFormatter formatter')
            pre.append('ArgumentNullException.ThrowIfNull(formatter);')
            abi.append('global::Foundation.ObjCHandle formatter')
            args.append('global::Foundation.SwiftFoundation.Borrow(formatter)')
            native.append('_ format: UnsafeMutableRawPointer')
            setup.append('let formatter = Unmanaged<Foundation.NumberFormatter>.fromOpaque(format).takeUnretainedValue()')
            inputs.append('formatter: formatter')
        if 'prompt' in labels:
            formal.append('Text? prompt')
            abi.append('SwiftHandle prompt')
            args.append('prompt?.Handle ?? SwiftHandle.Nil')
            native.append('_ hint: UnsafeMutableRawPointer?')
            setup.append('let prompt = hint.map { vsbBorrow($0, SwiftUI.Text.self).value }')
            inputs.append('prompt: prompt')
        for key, delegate in [('label', 'Func<View>'), ('onEditingChanged', 'Action<bool>'), ('onCommit', 'Action')]:
            if key not in labels:
                continue
            factory = key == 'label'
            owner = 'PresentationFactory' if factory else 'ViewAction'
            formal.append(delegate + ' ' + key)
            abi.append('SwiftHandle ' + key)
            args.append('handle' + key + '!')
            pre.extend([f'ArgumentNullException.ThrowIfNull({key});', f'using var handle{key} = {owner}.Retain({key});'])
            native.append(f'_ raw{key}: UnsafeMutableRawPointer')
            setup.append(f'let {key} = vsbBorrow(raw{key}, VSB{owner}.self).value')
            action = 'build()' if factory else 'changed($0)' if key == 'onEditingChanged' else 'perform()'
            inputs.append(f'{key}: {{ {key}.{action} }}')
        signature = method, tuple(formal)
        if signature in seen:
            raise ValueError('Duplicate numeric TextField initializer')
        seen.add(signature)
        entry = dict(module='SwiftUI', id=row['id'], name=row['name'], status='swift-wrapper', contentBuilder=True,
                     managed='SwiftBindings.SwiftUI.TextField.' + method, builderSpecialization=spec,
                     imports={'call': dict(method=token, entryPoint='@' + token + '@')})
        emitter.report.append(entry)
        emitter.wrappers[len(emitter.swift)] = token, entry, row['introduced'] if row['status'] == 'introduced-later' else None
        setup.append('return vsbRetain(AnyView(VSBBoundContent(state: state) { value in AnyView(SwiftUI.TextField('
                     + ', '.join(inputs) + ')) }))')
        emitter.swift.append(f'@MainActor public func {token}({", ".join(native)}) -> UnsafeMutableRawPointer {{\n    '
                             + '\n    '.join(setup) + '\n}')
        body = '\n        '.join(pre)
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}({", ".join(abi)});
    /*available:{token}*/public static AnyView {method}({", ".join(formal)}) {{
        /*guard:{token}*/global::UIKit.MainThread.VerifyAccess();
        {body}
        return new AnyView({token}({", ".join(args)}));
    }}''')
    emitter.managed.append('} }')
