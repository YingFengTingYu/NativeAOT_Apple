"""Lower supported Swift declarations to typed C# imports and Swift-ABI entry points."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re

from symbols import identifier

HERE = Path(__file__).resolve().parent
SCALARS = {'Int': 'nint', 'UInt': 'nuint', 'Double': 'double', 'Float': 'float',
           'Int8': 'sbyte', 'UInt8': 'byte', 'Int16': 'short', 'UInt16': 'ushort',
           'Int32': 'int', 'UInt32': 'uint', 'Int64': 'long', 'UInt64': 'ulong'}
SPECIAL = {'Bool': 'bool', 'String': 'string', 'Void': 'void', '()': 'void'}
KINDS = {'func', 'init', 'property', 'type.property', 'method', 'type.method'}


def pascal(value):
    return value[:1].upper() + value[1:]


def labels(row):
    text = row['path'][-1].partition('(')[2].rstrip(')')
    return text.rstrip(':').split(':') if text else []


def reason(row, owner, types):
    if row['status'] != 'available':
        return row['status']
    if row['kind'] not in KINDS or len(row['path']) != (1 if row['kind'] == 'func' else 2):
        return 'unsupported-declaration'
    if row['kind'] != 'func' and not owner:
        return 'unsupported-owner'
    if row['generic'] or (owner and owner['generic']):
        return 'generic'
    if not re.fullmatch(r'[A-Za-z]\w*', row['path'][-1].split('(')[0], re.ASCII):
        return 'operator'
    if re.search(r'\b(async|rethrows|consuming|borrowing|isolated|inout)\b|init[?!]|@\w+Actor\b(?<!@MainActor)', row['declaration']):
        return 'unsupported-effects'
    if len(labels(row)) != len(row['parameters']):
        return 'parameter-labels'
    if any(p not in SCALARS and p not in ('Bool', 'String') and p not in types for p in row['parameters']):
        return 'unsupported-parameter'
    result = row['result']
    if result not in SCALARS and result not in SPECIAL and result.removesuffix('?') not in types:
        return 'unsupported-result'
    return None


def cs_type(typ):
    return SCALARS.get(typ, SPECIAL.get(typ, typ))


def abi_type(typ):
    if typ == 'Bool':
        return 'UInt8', 'byte'
    if typ in ('Void', '()'):
        return 'Void', 'void'
    if typ in SCALARS:
        return typ, SCALARS[typ]
    return 'UnsafeMutableRawPointer' + ('?' if typ.endswith('?') else ''), 'nint'


class Emitter:
    def __init__(self, bridge, exports):
        self.exports = exports
        self.swift = [(HERE / 'runtime.swift').read_text()]
        self.managed = [(HERE / 'runtime.cs.in').read_text().replace('@BRIDGE@', bridge)]
        self.report = []

    def module(self, name, rows, selection=None):
        identifier(name)
        self.swift.append('import ' + name)
        self.managed.append('namespace SwiftBindings.' + name + ' {')
        owners = {r['name']: r for r in rows if r['kind'] in ('class', 'struct', 'enum') and len(r['path']) == 1
                  and not r['generic'] and r['status'] == 'available'}
        types = set(owners) if selection is None else set(selection) & set(owners)
        required = {f'{k}.{member}' for k, members in (selection or {}).items() for member in members}
        by_owner = defaultdict(list)
        seen = set()
        for row in rows:
            if selection is not None and row['name'] not in required:
                continue
            owner = row['path'][0] if len(row['path']) == 2 else 'Functions'
            skip = reason(row, owners.get(owner), types)
            entry = dict(module=name, name=row['name'], id=row['id'], status=skip)
            self.report.append(entry)
            if skip:
                continue
            api = row['path'][-1].split('(')[0]
            if row['kind'] == 'init':
                api = 'Create' + ''.join(pascal(k) for k in labels(row) if k != '_')
            member = pascal(api)
            key = (owner, member, tuple(map(cs_type, row['parameters'])))
            if key in seen:
                member += ''.join(pascal(k) for k in labels(row) if k != '_')
                key = (owner, member, key[-1])
            if key in seen or member in ('Dispose', 'Handle', owner):
                entry['status'] = 'name-collision'
                continue
            seen.add(key)
            by_owner[owner].append((row, member, entry))
        if required:
            missing = required - {row['name'] for group in by_owner.values() for row, _, _ in group}
            if missing:
                raise ValueError(f'{name}: missing or unsupported selectors {sorted(missing)}')
        for owner in sorted(types | set(by_owner)):
            if owner == 'Functions':
                self.managed.append('public static class Functions {')
            else:
                identifier(owner)
                self.managed.append(f'''public sealed class {owner} : IDisposable {{
    internal SwiftHandle Handle {{ get; }}
    internal {owner}(nint retained) => Handle = new SwiftHandle(retained);
    public void Dispose() => Handle.Dispose();''')
            for row, member, entry in by_owner[owner]:
                self.member(name, owner, owners.get(owner, {}), row, member, entry)
            self.managed.append('}')
        self.managed.append('}')

    def member(self, module, owner, info, row, member, entry):
        kind, args = row['kind'], row['parameters']
        prop = kind.endswith('property')
        instance = kind in ('property', 'method')
        context = row['declaration'] + ' ' + info.get('declaration', '')
        main = '@MainActor' in context
        throws = 'throws' in row['declaration'].split()
        result = owner if kind == 'init' else row['result']
        prefix = 'public ' + ('' if instance else 'static ') + cs_type(result) + ' ' + member
        swift_name = row['path'][-1].split('(')[0]
        direct = '$s' + row['id'][2:]
        can_import = (kind == 'func' and not main and row['id'].startswith('s:') and direct in self.exports
                      and all(p in SCALARS for p in args) and result in (*SCALARS, '()', 'Void'))
        entry.update(status='direct' if can_import else 'swift-wrapper',
                     managed=f'SwiftBindings.{module}.{owner}.{member}')
        base = f'{module}.{owner}'
        prefix_swift = module if kind == 'func' else base
        if instance:
            prefix_swift = f'vsbBorrow(me, {base}.self).value'
        callee = base if kind == 'init' else prefix_swift + '.`' + swift_name + '`'
        formals = ', '.join(f'{cs_type(p)} arg{i}' for i, p in enumerate(args))
        write = prop and ('get set' in row['declaration'] or
                          ('{' not in row['declaration'] and 'var ' in row['declaration'] and 'private(set)' not in context))
        bodies = []
        for setter in ([False, True] if write else [False]):
            key = module + ':' + row['id'] + ('-set' if setter else '')
            symbol = 'vsb' + sha256(key.encode()).hexdigest()[:16]
            imp = direct if can_import else '@' + symbol + '@'
            ret = 'Void' if setter else result
            native_ret, pinvoke_ret = abi_type(ret)
            swift_params, pinvoke_params, call, expr, steps = [], [], [], [], []
            if main:
                steps.append('if (!global::UIKit.MainThread.IsMainThread) throw new InvalidOperationException("Swift @MainActor requires the main thread.");')
            if instance:
                swift_params.append('_ me: UnsafeMutableRawPointer')
                pinvoke_params.append('SwiftHandle me')
                call.append('Handle')
            for i, typ in enumerate([result] if setter else args):
                variable = 'value' if setter else f'arg{i}'
                sw = f'a{i}'
                if typ == 'String':
                    steps.append(f'var utf{i} = Encoding.UTF8.GetBytes({variable});')
                    swift_params.extend([f'_ {sw}: UnsafeRawPointer?', f'_ n{i}: Int'])
                    pinvoke_params.extend([f'[In] byte[] {sw}', f'nint n{i}'])
                    call.extend([f'utf{i}', f'utf{i}.Length'])
                    sw = f'vsbString({sw}, n{i})'
                elif typ in SCALARS or typ == 'Bool':
                    st, ct = abi_type(typ)
                    swift_params.append(f'_ {sw}: {st}')
                    pinvoke_params.append(f'{ct} {sw}')
                    call.append(f'{variable} ? (byte)1 : (byte)0' if typ == 'Bool' else variable)
                    if typ == 'Bool':
                        sw += ' != 0'
                else:
                    swift_params.append(f'_ {sw}: UnsafeMutableRawPointer')
                    pinvoke_params.append(f'SwiftHandle {sw}')
                    call.append(variable + '.Handle')
                    sw = f'vsbBorrow({sw}, {module}.{typ}.self).value'
                label = '_' if setter else labels(row)[i]
                expr.append(sw if label == '_' else identifier(label) + ': ' + sw)
            if not can_import:
                code = callee
                if setter:
                    code += ' = ' + expr[0]
                elif not prop:
                    code += '(' + ', '.join(expr) + ')'
                if throws:
                    code = 'try ' + code
                if ret == 'String':
                    code = f'vsbCopy({code})'
                elif ret == 'Bool':
                    code = f'({code}) ? 1 : 0'
                elif ret.endswith('?'):
                    code = f'({code}).map {{ vsbRetain($0) }}'
                elif ret not in SCALARS and ret not in SPECIAL:
                    code = f'vsbRetain({code})'
                self.swift.append(('@MainActor ' if main else '') + f'public func {symbol}({", ".join(swift_params)})'
                                  + (' throws' if throws else '') + f' -> {native_ret} {{ {code} }}')
            if throws:
                steps.append('SwiftError error = default;')
                pinvoke_params.append('ref SwiftError error')
                call.append('ref error')
            self.managed.append(f'''    [DllImport("__Internal", EntryPoint = "{imp}")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {pinvoke_ret} {symbol}({", ".join(pinvoke_params)});''')
            steps.append(('var data = ' if pinvoke_ret != 'void' else '') + f'{symbol}({", ".join(call)});')
            if throws:
                steps.append(f'SwiftHandle.Check(error, "{member}");')
            if pinvoke_ret != 'void':
                value = 'data'
                if ret == 'String':
                    value = 'SwiftHandle.Read(data)'
                elif ret == 'Bool':
                    value = 'data != 0'
                elif ret not in SCALARS:
                    value = f'new {ret.rstrip("?")}(data)'
                    if ret.endswith('?'):
                        value = 'data == 0 ? null : ' + value
                steps.append('return ' + value + ';')
            bodies.append('{ ' + ' '.join(steps) + ' }')
        if prop:
            body = '{ get ' + bodies[0] + (' set ' + bodies[1] if write else '') + ' }'
        else:
            body = '(' + formals + ') ' + bodies[0]
        self.managed.append('    ' + prefix + body)
