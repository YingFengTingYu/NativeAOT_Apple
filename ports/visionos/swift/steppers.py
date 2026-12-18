'''Specialize SwiftUI Stepper label, format and callback shapes using observed numeric state.'''
import hashlib
from numeric_fields import TITLE_DECL
from table_builders import TITLE, heading_parts


def plan(name, text, params):
    if not name.startswith('Stepper.init(') or not params:
        return
    title = params[0] if params[0] in TITLE_DECL else None
    generic, where, labels, fields, types = [], [], [], [], []
    spec = {'Label': 'Text' if title else 'AnyView'}

    def arg(label, field, typ):
        labels.append(label)
        fields.append(field)
        types.append(typ)

    if title:
        arg('_', TITLE_DECL[title], title)
    if title == 'S':
        generic.append('S')
        where.append('S : StringProtocol')
        spec['S'] = 'String'
    if 'value:' in name:
        formatted = 'format:' in name
        key = 'F.FormatInput' if formatted else 'V'
        if formatted:
            method = 'CreateFormattedNumber'
            generic.append('F')
            where.extend(['F : ParseableFormatStyle', 'F.FormatInput : BinaryFloatingPoint', 'F.FormatOutput == String'])
            spec['F'] = 'FloatingPointFormatStyle<Double>'
        else:
            method = 'CreateNumber'
            generic.append('V')
            where.append('V : Strideable')
            spec['V'] = 'Double'
        arg('value', f'value: Binding<{key}>', f'Binding<{key}>')
        if ':in:' in name:
            arg('in', f'in bounds: ClosedRange<{key}>', f'ClosedRange<{key}>')
        arg('step', f'step: {key}.Stride = 1', key + '.Stride')
        if formatted:
            arg('format', 'format: F', 'F')
    else:
        method = 'Create'
    if not title:
        arg('label', '@ContentBuilder label: () -> Label', '() -> Label')
    if method == 'Create':
        for action in ('onIncrement', 'onDecrement'):
            arg(action, action + ': (() -> Void)?', '(() -> Void)?')
    arg('onEditingChanged', 'onEditingChanged: @escaping (Bool) -> Void = { _ in }', '(Bool) -> Void')
    expected = 'nonisolated init' + ('<' + ', '.join(generic) + '>' if generic else '')
    expected += '(' + ', '.join(fields) + ')' + (' where ' + ', '.join(where) if where else '')
    if (types == params and name == 'Stepper.init(' + ':'.join(labels) + ':)'
            and text.removeprefix('@export(implementation) ') == expected):
        return method, spec, title, labels


def append(emitter, rows):
    emitter.managed.append('namespace SwiftBindings.SwiftUI { public static class Stepper {')
    seen = set()
    for row in rows:
        if not row['name'].startswith('Stepper.init(') or row['status'] not in ('available', 'introduced-later'):
            continue
        recipe = plan(row['name'], row['declaration'], row['parameters'])
        if not recipe:
            continue
        method, spec, title, labels = recipe
        token = 'vsbstep' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
        formal, abi, args, pre, native, setup, inputs = [], [], [], [], [], [], []

        def parameter(decl, cs, value, raw):
            formal.append(decl)
            abi.append(cs)
            args.append(value)
            native.append(raw)

        if title:
            cs, arg, raw, heading, prepare = heading_parts(title)
            parameter(TITLE[title] + ' title', cs, arg, raw)
            setup.append('let title = ' + heading)
            pre.append(prepare)
            inputs.append('title')
        if 'value' in labels:
            parameter('NumberBinding number', 'SwiftHandle state', 'number.Handle', '_ input: UnsafeMutableRawPointer')
            pre.append('ArgumentNullException.ThrowIfNull(number);')
            setup.append('let state = vsbBorrow(input, VSBObservedState<Double>.self).value')
            inputs.append('value: value')
            for key in (['minimum', 'maximum'] if 'in' in labels else []) + ['step']:
                parameter('double ' + key, 'double ' + key, key, '_ ' + key + ': Double')
                pre.append(f'if (!double.IsFinite({key})) throw new ArgumentOutOfRangeException(nameof({key}));')
            if 'in' in labels:
                pre.append('if (minimum > maximum) throw new ArgumentOutOfRangeException(nameof(maximum));')
                inputs.append('in: minimum...maximum')
            inputs.append('step: step')
            if 'format' in labels:
                inputs.append('format: Foundation.FloatingPointFormatStyle<Double>.number')
        for key in ('label', 'onIncrement', 'onDecrement', 'onEditingChanged'):
            if key not in labels:
                continue
            optional = key in ('onIncrement', 'onDecrement')
            owner = 'PresentationFactory' if key == 'label' else 'ViewAction'
            callback = 'Action?' if optional else 'Func<View>' if key == 'label' else 'Action<bool>'
            parameter(callback + ' ' + key, 'SwiftHandle ' + key,
                      'handle' + key + (' ?? SwiftHandle.Nil' if optional else '!'),
                      '_ raw' + key + ': UnsafeMutableRawPointer' + ('?' if optional else ''))
            if not optional:
                pre.append(f'ArgumentNullException.ThrowIfNull({key});')
            pre.append(f'using var handle{key} = {owner}.Retain({key});')
            if optional:
                inputs.append(f'{key}: raw{key}.map {{ vsbBorrow($0, VSBViewAction.self).value.perform }}')
            else:
                setup.append(f'let {key} = vsbBorrow(raw{key}, VSB{owner}.self).value')
                action = 'build()' if key == 'label' else 'changed($0)'
                inputs.append(f'{key}: {{ {key}.{action} }}')
        signature = method, tuple(formal)
        if signature in seen:
            raise ValueError('Duplicate Stepper signature')
        seen.add(signature)
        entry = dict(module='SwiftUI', id=row['id'], name=row['name'], status='swift-wrapper', contentBuilder=True,
                     managed='SwiftBindings.SwiftUI.Stepper.' + method, builderSpecialization=spec,
                     imports={'call': dict(method=token, entryPoint='@' + token + '@')})
        emitter.report.append(entry)
        emitter.wrappers[len(emitter.swift)] = token, entry, row['introduced'] if row['status'] == 'introduced-later' else None
        content = 'AnyView(SwiftUI.Stepper(' + ', '.join(inputs) + '))'
        if 'value' in labels:
            content = 'AnyView(VSBBoundContent(state: state) { value in ' + content + ' })'
        setup.append('return vsbRetain(' + content + ')')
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
