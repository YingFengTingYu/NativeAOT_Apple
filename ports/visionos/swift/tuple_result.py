"""Project fixed Swift tuples without depending on the Swift or CLR tuple layout."""
import re
from typing import NamedTuple
import numerics


class Field(NamedTuple):
    label: str
    typ: str
    kind: str
    cs: str


def element_alias(row, owner):
    # Only collapse the exact Element alias after checking the declaration,
    # never an associated type on a new or unconstrained collection.
    alias = owner + '.Element'

    def convert(typ):
        if typ.removesuffix('?') == alias:
            return owner + ('?' if typ.endswith('?') else '')
        pair = '(inserted: Bool, memberAfterInsert: ' + alias + ')'
        return typ.replace(alias, owner) if typ == pair else typ

    return dict(row, parameters=[convert(t) for t in row['parameters']], result=convert(row['result']))


def lower(row, types):
    # Reject nested tuple types, closures, actors and open generic types. The
    # getter is evaluated exactly once, even for consuming values like hand anchors.
    if row['kind'] not in ('func', 'property', 'method', 'type.property', 'type.method') or row['generic']:
        return row
    result = row['result']
    match = re.fullmatch(r'\(([^()]+)\)(\?)?', result)
    if not match or {'async', 'throws', 'rethrows'} & set(row['declaration'].split()):
        return row
    fields = []
    for component in match[1].split(', '):
        label, _, typ = component.rpartition(': ')
        if label and (not re.fullmatch('[a-z][a-zA-Z0-9]*', label) or
                      label in ('rest', 'toString', 'equals', 'getHashCode', 'deconstruct') or
                      re.fullmatch('item[0-9]+', label)):
            return row
        if typ in ('Float', 'Double', 'Bool'):
            kind, cs = 'scalar', typ.lower()
        elif typ in ('SIMD3<Float>', 'simd_quatf'):
            kind, cs = 'simd', numerics.managed(typ)
        elif typ.removesuffix('?') in types:
            kind, cs = 'handle', typ.replace('.', '')
        else:
            return row
        fields.append(Field(label, typ, kind, cs))
    if not 2 <= len(fields) <= 7:
        return row
    names = [f.label for f in fields if f.label]
    if len(names) != len(set(names)):
        return row
    # A missing tuple has a separate presence flag and no initialized handles.
    if match[2] and any(f.kind != 'scalar' for f in fields):
        return row
    return dict(row, tuple_fields=fields)


def signature(fields, optional):
    parts = [f.cs + (' ' + f.label[0].upper() + f.label[1:] if f.label else '') for f in fields]
    return '(' + ', '.join(parts) + ')' + ('?' if optional else '')


def getter(fields, optional, code, swift, managed, call):
    # Each element is an independent scalar, SIMD buffer or retained box.
    body = [f'guard let parts = {code} else {{ return 0 }}' if optional else f'let parts = {code}']
    values = []
    for i, f in enumerate(fields):
        target, local, src = f'field{i}', f'part{i}', f'parts.{i}'
        if f.kind == 'handle':
            st, ct = 'UnsafeMutableRawPointer?', 'nint'
            write = f'{src}.map {{ vsbRetain($0) }}' if f.typ.endswith('?') else f'vsbRetain({src})'
            read = f'new {f.cs.rstrip("?")}({local})'
            if f.typ.endswith('?'):
                read = f'{local} == 0 ? null : ' + read
        elif f.kind == 'simd':
            st, ct = numerics.scalar(f.typ), f.cs
            # Keep each helper's temporary value in a distinct scope.
            body.append('do { ' + numerics.write(f.typ, src, target) + ' }')
            write, read = None, local
        elif f.typ == 'Bool':
            st, ct, write, read = 'UInt8', 'byte', src + ' ? 1 : 0', local + ' != 0'
        else:
            st, ct, write, read = f.typ, f.cs, src, local
        swift.append(f'_ {target}: UnsafeMutablePointer<{st}>')
        managed.append(f'out {ct} {target}')
        call.append(f'out var {local}')
        if write:
            body.append(f'{target}.pointee = {write}')
        values.append(read)
    if optional:
        body.append('return 1')
    result = '(' + ', '.join(values) + ')'
    return '; '.join(body), ('data == 0 ? null : ' if optional else '') + result


FLOAT_PAIR = (Field('', 'Float', 'scalar', 'float'),) * 2


def setter(fields, optional, module, swift, managed, call, steps, variable='value'):
    if optional:
        swift.append('_ present: UInt8')
        managed.append('byte present')
        call.append(f'{variable}.HasValue ? (byte)1 : (byte)0')
        steps.append(f'var parts = {variable}.GetValueOrDefault();')
    values = []
    for i, f in enumerate(fields):
        name = f'field{i}'
        src = ('parts' if optional else variable) + f'.Item{i+1}'
        if f.kind == 'handle':
            st, ct = 'UnsafeMutableRawPointer', 'SwiftHandle'
            wrap = f'{module}.{f.typ.rstrip("?")}.self'
            if f.typ.endswith('?'):
                st += '?'
                arg, read = src + '?.Handle ?? SwiftHandle.Nil', f'{name}.map {{ vsbBorrow($0, {wrap}).value }}'
            else:
                steps.append(f'ArgumentNullException.ThrowIfNull({src});')
                arg, read = src + '.Handle', f'vsbBorrow({name}, {wrap}).value'
        elif f.kind == 'simd':
            st, ct = f'UnsafePointer<{numerics.scalar(f.typ)}>', 'in ' + f.cs
            arg, read = src, numerics.read(f.typ, name)
        elif f.typ == 'Bool':
            st, ct, arg, read = 'UInt8', 'byte', src + ' ? (byte)1 : (byte)0', name + ' != 0'
        else:
            st, ct, arg, read = f.typ, f.cs, src, name
        swift.append(f'_ {name}: {st}')
        managed.append(f'{ct} {name}')
        call.append(arg)
        values.append((f.label + ': ' if f.label else '') + read)
    return ('present == 0 ? nil : ' if optional else '') + '(' + ', '.join(values) + ')'
