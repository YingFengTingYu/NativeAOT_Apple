"""Specialize SwiftUI's generic @ContentBuilder view constructors using AnyView."""
import hashlib
import re


def shape(row, owners):
    owner, _, member = row['name'].partition('.')
    if (owner not in owners or row['kind'] != 'init' or not member.startswith('init(')
            or row['status'] not in ('available', 'introduced-later')):
        return None
    text = row['declaration']
    if '@ContentBuilder ' not in text or re.search(r'\b(?:throws|async|rethrows|inout)\b', text):
        return None
    labels = member[5:-1].split(':')[:-1]
    if len(labels) != len(row['parameters']):
        return None
    kinds = []
    for label, typ in zip(labels, row['parameters']):
        if typ in ('() -> Void', '@MainActor () -> Void') and label in ('action', 'primaryAction'):
            kinds.append('action')
        elif re.fullmatch(r'\(\) -> \w+', typ) and re.search(
                r'@ContentBuilder\s+' + re.escape(label) + r':\s*(?:@escaping\s+)?' + re.escape(typ) + r'\b', text):
            kinds.append('view')
        elif typ == 'S' and re.search(r'\bS : StringProtocol\b', text):
            kinds.append('String')
        elif typ in ('String', 'LocalizedStringKey', 'LocalizedStringResource', 'URL'):
            kinds.append(typ)
        else:
            return None
    return (owner, list(zip(labels, kinds))) if 'view' in kinds else None


def append(emitter, rows, owners):
    existing = {r['id'] for r in emitter.report if r['module'] == 'SwiftUI' and
                r['status'] in ('swift-wrapper', 'swift-async', 'adapter', 'direct')}
    names = set()
    emitter.managed.append('namespace SwiftBindings.SwiftUI { public static class ViewFactory {')
    for row in rows:
        plan = shape(row, owners)
        if plan is None or row['id'] in existing:
            continue
        owner, parameters = plan
        existing.add(row['id'])
        symbol = 'vsbbuilder' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
        method = 'Create' + owner
        formals, abi, native, steps, args, setup, inputs = [], [], [], [], [], [], []
        for index, (label, kind) in enumerate(parameters):
            var = 'title' if label == '_' else label
            raw, local = f'raw{index}', f'item{index}'
            prefix = '' if label == '_' else label + ': '
            steps.append(f'ArgumentNullException.ThrowIfNull({var});')
            if kind == 'String':
                formals.append(f'string {var}')
                native.extend([f'_ {raw}: UnsafeRawPointer?', f'_ n{index}: Int'])
                abi.extend([f'[In] byte[] {raw}', f'nint n{index}'])
                steps.append(f'var {local} = Encoding.UTF8.GetBytes({var});')
                args.extend([local, local + '.Length'])
                inputs.append(prefix + f'vsbString({raw}, n{index})')
                if label != '_':
                    method += 'With' + var[0].upper() + var[1:]
                continue
            native.append(f'_ {raw}: UnsafeMutableRawPointer')
            if kind == 'URL':
                formals.append(f'SwiftFoundationUrl {var}')
                abi.append(f'global::Foundation.ObjCHandle {raw}')
                args.append(f'global::Foundation.SwiftFoundation.Borrow({var})')
                inputs.append(prefix + f'Unmanaged<Foundation.NSURL>.fromOpaque({raw}).takeUnretainedValue() as Foundation.URL')
                continue
            abi.append(f'SwiftHandle {raw}')
            if kind in ('LocalizedStringKey', 'LocalizedStringResource'):
                method += 'Localized' if kind == 'LocalizedStringKey' else 'Resource'
                formals.append(f'{kind} {var}')
                args.append(f'{var}.Handle')
                module = 'SwiftUI' if kind == 'LocalizedStringKey' else 'Foundation'
                inputs.append(prefix + f'vsbBorrow({raw}, {module}.{kind}.self).value')
                continue
            callback, bridge, call = (('Func<View>', 'PresentationFactory', 'build') if kind == 'view'
                                      else ('Action', 'ViewAction', 'perform'))
            formals.append(f'{callback} {var}')
            steps.append(f'using var {local} = {bridge}.Retain({var});')
            args.append(local + '!')
            setup.append(f'let {local} = vsbBorrow({raw}, VSB{bridge}.self).value')
            inputs.append(prefix + '{ ' + local + '.' + call + '() }')
            if label in ('header', 'footer', 'primaryAction'):
                method += 'With' + label[0].upper() + label[1:]
        signature = (method, tuple(t.split()[0] for t in formals))
        if signature in names:
            raise ValueError('Ambiguous view factory signature: ' + str(signature))
        names.add(signature)
        entry = dict(module='SwiftUI', id=row['id'], name=row['name'], contentBuilder=True,
                     managed='SwiftBindings.SwiftUI.ViewFactory.' + method, status='swift-wrapper',
                     imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')})
        emitter.report.append(entry)
        minimum = row['introduced'] if row['status'] == 'introduced-later' else None
        emitter.wrappers[len(emitter.swift)] = (symbol, entry, minimum)
        invoke = f'SwiftUI.{owner}({", ".join(inputs)})'
        emitter.swift.append(f'@MainActor public func {symbol}({", ".join(native)}) -> UnsafeMutableRawPointer {{ '
                             + '; '.join(setup) + f'; return vsbRetain(SwiftUI.AnyView({invoke})) }}')
        steps.insert(0, 'global::UIKit.MainThread.VerifyAccess();')
        steps.append(f'return new AnyView({symbol}({", ".join(args)}));')
        body = '\n        '.join(steps)
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}({", ".join(abi)});
    /*available:{symbol}*/public static AnyView {method}({", ".join(formals)}) {{
        /*guard:{symbol}*/{body}
    }}''')
    emitter.managed.append('} }')
