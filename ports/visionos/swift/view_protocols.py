"""Project SwiftUI protocol arguments without erasing native overload constraints."""
import re

from symbols import identifier


def factory_call(protocol, name, symbol, imports):
    # Only accept Swift static getters and exact static method overloads.
    if not symbol.startswith('s:') or not name.startswith(protocol + '.'):
        raise ValueError('Mismatched SwiftUI factory ' + name)
    if symbol.endswith('vpZ') and set(imports) == {'get'}:
        target = '$s' + symbol[2:-2] + 'gZ'
        entry = imports['get']['entryPoint']
    elif symbol.endswith('FZ') and set(imports) == {'call'}:
        # The symbol graph names CoreFoundation.CGFloat. The compiled
        # visionOS overload uses CoreGraphics.CGFloat in the Swift ABI.
        target = '$s' + symbol[2:].replace('14CoreFoundation7CGFloatV', '12CoreGraphics7CGFloatV')
        entry = imports['call']['entryPoint']
    else:
        raise ValueError('Unsupported SwiftUI factory signature ' + symbol)
    return dict(entryPoint=entry, factory=target)


def conformers(rows, protocols):
    for row in rows:
        if (row['kind'] not in ('struct', 'class', 'enum') or len(row['path']) != 1
                or row['generic'] or row['status'] not in ('available', 'introduced-later')):
            continue
        for protocol in sorted(set(row.get('ui_protocols', ())).intersection(protocols)):
            yield protocol, row['name']


def append(emitter, rows, types, protocols):
    """Expose only native, unconditional conformances through a closed handle contract."""
    declared = {r['name']: r for r in rows if r['kind'] == 'protocol'
                and r['status'] in ('available', 'introduced-later')}
    by_protocol = {identifier(p): set() for p in protocols}
    for protocol, name in conformers(rows, protocols):
        if name in types:
            by_protocol[protocol].add(identifier(name))
    for p, implementations in by_protocol.items():
        if not implementations or p not in declared:
            raise ValueError(f'SwiftUI.{p}: missing public protocol or concrete implementations')
        info = declared[p]
        prefix = f"@available(visionOS {info['introduced']}, *) " if info['status'] == 'introduced-later' else ''
        append_box(emitter, 'SwiftUI', p, implementations, prefix)


def append_box(emitter, module, p, implementations, prefix=''):
    # The managed interface's internal handle excludes arbitrary user boxes.
    # Swift recovers the original concrete type, including Entity subclasses.
    emitter.swift.append(f'''{prefix}private protocol VSB{p}Box {{
    var vsb{p}Value: any {module}.{p} {{ get }}
}}
{prefix}extension VSBStorage: VSB{p}Box where Element: {module}.{p} {{
    fileprivate var vsb{p}Value: any {module}.{p} {{ value }}
}}
{prefix}private func vsb{p}(_ raw: UnsafeMutableRawPointer) -> any {module}.{p} {{
    (Unmanaged<AnyObject>.fromOpaque(raw).takeUnretainedValue() as! any VSB{p}Box).vsb{p}Value
}}''')
    emitter.managed.append(f'''public interface I{p} : IDisposable {{
    internal SwiftHandle {p}Handle {{ get; }}
}}''')
    for name in sorted(implementations):
        emitter.managed.append(f'''public sealed partial class {name} : I{p} {{
    SwiftHandle I{p}.{p}Handle => Handle;
}}''')


def lower(row, protocols):
    """Recognize independent single-use parameters, never associated-type constraints."""
    if (not protocols or not row['generic'] or row['kind'] != 'method'
            or row['path'][0] != 'View' or row['result'] != 'some View'):
        return row
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    match = re.fullmatch(r'nonisolated func \w+<(\w+(?:, \w+)*)>\(.*\) -> some View where (.*)', decl)
    params = list(row['parameters'])
    if match:
        variables = match[1].split(', ')
        constraints = match[2].split(', ')
        if len(variables) != len(constraints):
            return row
        pairs = []
        for name, clause in zip(variables, constraints):
            bound = re.fullmatch(name + r' : (\w+)', clause)
            if not bound or params.count(name) != 1 or any(
                    t != name and re.search(r'\b' + name + r'\b', t) for t in params):
                return row
            pairs.append((params.index(name), bound[1]))
    elif re.fullmatch(r'nonisolated func \w+\(.*\) -> some View', decl):
        pairs = [(i, t[5:]) for i, t in enumerate(params) if t.startswith('some ')]
    else:
        return row
    arguments = {}
    for i, protocol in pairs:
        if protocol in protocols:
            params[i] = 'I' + protocol
            arguments[i] = protocol
        elif protocol == 'ShapeStyle':
            params[i] = 'AnyShapeStyle'
        else:
            return row
    if not arguments:
        return row
    return dict(row, generic=False, parameters=params, ui_args=arguments,
                ui_params=tuple(params[i] for i in arguments))


def lower_initializer(row, protocols):
    decl = row['declaration'].strip()
    explicit = re.fullmatch(r'init<(\w+)>\(_ \w+: \1\) where \1 : (\w+)', decl)
    if explicit and row['parameters'] == [explicit[1]] and explicit[2] in protocols:
        protocol = explicit[2]
        return dict(row, generic=False, parameters=['I' + protocol], ui_args={0: protocol},
                    ui_params=('I' + protocol,))
    if not re.fullmatch(r'(?:@MainActor @preconcurrency |nonisolated )?init\(.*\)', decl):
        return row
    params = list(row['parameters'])
    arguments = {}
    for i, t in enumerate(params):
        if t.startswith(('some ', 'any ')):
            protocol = t.split(' ', 1)[1]
            if protocol not in protocols:
                return row
            arguments[i] = protocol
            params[i] = 'I' + protocol
    if not arguments:
        return row
    return dict(row, generic=False, parameters=params, ui_args=arguments,
                ui_params=tuple(params[i] for i in arguments))


def apply(code, arguments, initializer=None):
    # Open each existential in its own generic parameter. An erased AnyView
    # result may escape but no concrete generic argument crosses the ABI.
    constraints = ', '.join(f'P{i}: SwiftUI.{p}' for i, p in arguments.items())
    formals = ', '.join(f'_ p{i}: P{i}' for i in arguments)
    values = ', '.join(f'vsb{p}(a{i})' for i, p in arguments.items())
    result = initializer or 'SwiftUI.AnyView'
    body = code if initializer else f'SwiftUI.AnyView({code})'
    return (f'func apply<{constraints}>({formals}) -> {result} {{ {body} }}; '
            f'return vsbRetain(apply({values}))')
