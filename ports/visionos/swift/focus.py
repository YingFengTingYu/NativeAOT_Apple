"""Project installed SwiftUI focus bindings. A plain Binding cannot act as a FocusState.Binding."""
from pathlib import Path

HERE = Path(__file__).resolve().parent / 'adapters'
BINDINGS = {f'{prefix}FocusState<{value}>.Binding': f'{prefix}{kind}FocusBinding'
            for prefix in ('', 'Accessibility') for kind, value in (('Bool', 'Bool'), ('String', 'String?'))}


def lower(row):
    """Use Bool for conditional focus and optional String IDs for Hashable selections."""
    name = row['name']
    if not row['parameters'] or row['kind'] != 'method' or row['result'] != 'some View':
        return row
    state = 'AccessibilityFocusState' if name.startswith('View.accessibility') else 'FocusState'
    method = name.partition('.')[2].partition('(')[0]
    generic = 'V' if method in ('searchFocused', 'defaultFocus') else 'Value'
    condition = f'{state}<Bool>.Binding'
    selection = f'{state}<{generic}>.Binding'
    priority = 'DefaultFocusEvaluationPriority'
    if name in ('View.focused(_:)', 'View.accessibilityFocused(_:)', 'View.searchFocused(_:)', 'View.renameAction(_:)'):
        label = 'isFocused' if method == 'renameAction' else 'binding' if method == 'searchFocused' else 'condition'
        declaration = f'{method}(_ {label}: {condition}) -> some View'
        params = [condition]
        binding = condition
    elif name in ('View.focused(_:equals:)', 'View.searchFocused(_:equals:)', 'View.accessibilityFocused(_:equals:)',
                  'View.defaultFocus(_:_:priority:)', 'View.accessibilityDefaultFocus(_:_:)'):
        label = 'equals' if 'equals:' in name else '_'
        extra = f', priority: {priority} = .automatic' if method == 'defaultFocus' else ''
        declaration = (f'{method}<{generic}>(_ binding: {selection}, {label} value: {generic}{extra}) '
                       f'-> some View where {generic} : Hashable')
        params = [selection, generic] + ([priority] if extra else [])
        binding = f'{state}<String?>.Binding'
    else:
        return row
    if row['parameters'] != params or row['declaration'].strip() != 'nonisolated func ' + declaration:
        return row
    args = [binding] if binding == condition else [binding, 'String?', *params[2:]]
    return dict(row, focus_binding=binding, generic=False, parameters=args)


def append(emitter):
    # Each reader owns a real dynamic property. C# receives a borrowed proxy
    # and can explicitly copy its projected value before leaving the builder.
    swift = (HERE / 'Focus.swift').read_text()
    managed = (HERE / 'Focus.cs.in').read_text()
    for native, name in BINDINGS.items():
        text = 'String?' in native
        data = dict(key='vsb' + name.lower(), binding=native, name=name, state=native.partition('<')[0],
                    reader=('Accessibility' if native.startswith('Accessibility') else '') + 'FocusReader',
                    create='CreateSelection' if text else 'Create',
                    native='String?' if text else 'Bool', managed='string?' if text else 'bool')
        if text:
            data.update(result='UnsafeMutableRawPointer?', read='value.map(vsbCopy)',
                        input='_ data: UnsafeRawPointer?, _ count: Int',
                        write='count < 0 ? nil : vsbString(data, count)',
                        parameter='[In] byte[] data, nint count',
                        getter='var data = Read(Handle);\n                return data == 0 ? null : SwiftHandle.Read(data);',
                        setter='var data = Encoding.UTF8.GetBytes(value ?? "");\n                Write(Handle, data, value == null ? -1 : data.Length);')
        else:
            data.update(result='UInt8', read='value ? 1 : 0', input='_ value: UInt8', write='value != 0',
                        parameter='byte value', getter='return Read(Handle) != 0;',
                        setter='Write(Handle, value ? (byte)1 : (byte)0);')
        data['return'] = 'nint' if text else 'byte'
        for source, output in ((swift, emitter.swift), (managed, emitter.managed)):
            for key, value in data.items():
                source = source.replace('@' + key + '@', value)
            output.append(source)


# Pseudo-types must not collide with ordinary Swift type names in app modules.
OBJECTS = {
    '@FocusObject': ('StringBinding', 'VSBStringState'),
    '@FocusObject?': ('StringBinding?', 'VSBStringState'),
    '@FocusModel?': ('FocusedTextModel?', 'VSBFocusedTextModel'),
}
VALUE_METHODS = ('focusedObject', 'focusedSceneObject', 'focusedValue', 'focusedSceneValue')


def lower_value(row):
    """Keep keyed values, ObservableObject and Observation overloads distinct."""
    method = row['path'][-1].partition('(')[0]
    if (method not in VALUE_METHODS or row['kind'] != 'method' or row['result'] != 'some View'
            or not row['generic'] or not row['parameters']):
        return row
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    args = row['parameters']
    scope = 'FocusedScene' if 'Scene' in method else 'Focused'
    if method.endswith('Object'):
        if args not in (['T'], ['T?']):
            return row
        signature = f'{method}<T>(_ object: {args[0]}) -> some View where T : ObservableObject'
        optional = '?' if args == ['T?'] else ''
        parameter = '@FocusObject' + optional
        member = scope + ('OptionalObject' if optional else 'Object')
    elif args == ['T?']:
        signature = f'{method}<T>(_ object: T?) -> some View where T : AnyObject, T : Observable'
        parameter = '@FocusModel?'
        member = scope + 'Value'
    else:
        t = 'T' if method == 'focusedSceneValue' else 'Value'
        key = f'WritableKeyPath<FocusedValues, {t}?>'
        if args not in ([key, t], [key, t + '?']):
            return row
        signature = f'{method}<{t}>(_ keyPath: {key}, _ value: {args[1]}) -> some View'
        parameter = 'String?' if args[1].endswith('?') else 'String'
        member = scope + ('OptionalText' if parameter.endswith('?') else 'Text')
    if decl != 'nonisolated func ' + signature:
        return row
    return dict(row, generic=False, parameters=[parameter], focus_value=member, focus_key=len(args) == 2)
