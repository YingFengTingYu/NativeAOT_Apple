"""Project the three independent environment subscripts and Core Data context."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = 'global::System.Collections.Generic.IReadOnlyDictionary<string, string>'
CONTEXT = 'global::SwiftBindings.CoreData.ManagedObjectContext'
KEYS = {
    'subscript<K>(key: K.Type) -> K.Value where K : EnvironmentKey { get set }':
        ('CustomValues', 'VSBDataKey', '[String: String]', DATA),
    'subscript<K>(key: K.Type) -> K.Value where K : UITraitBridgedEnvironmentKey { get set }':
        ('TraitValues', 'VSBDataTraitKey', '[String: String]', DATA),
    'subscript<T>(objectType: T.Type) -> T? where T : AnyObject, T : Observable { get set }':
        ('TextModel', 'VSBFocusedTextModel', 'VSBFocusedTextModel?', 'FocusedTextModel?'),
    'var managedObjectContext: NSManagedObjectContext { get set }':
        ('ManagedObjectContext', None, 'NSManagedObjectContext', CONTEXT),
}
SUBSCRIPT = 'EnvironmentValues.subscript(_:)'
PROPERTY = 'EnvironmentValues.managedObjectContext'


def append(emitter, rows):
    for suffix, target in (('swift', emitter.swift), ('cs.in', emitter.managed)):
        target.append((HERE / 'adapters' / ('EnvironmentKeys.' + suffix)).read_text())
    for declaration, (name, key, swift_type, managed_type) in KEYS.items():
        selector = SUBSCRIPT if key else PROPERTY
        kind = 'subscript' if key else 'property'
        matches = [r for r in rows if r['name'] == selector and r['kind'] == kind
                   and r['declaration'].strip() == declaration and r['status'] == 'available']
        if len(matches) != 1:
            raise ValueError('Expected one available SwiftUI environment declaration: ' + declaration)
        row, = matches
        path = 'vsb' + name if key else 'managedObjectContext'
        base = 'vsbenv' + name.lower()
        get, put = base + 'get', base + 'set'
        suffix = '[' + key + '.self]' if key else '.' + path
        if key:
            emitter.swift.append(f'''private extension SwiftUI.EnvironmentValues {{
    var {path}: {swift_type} {{
        get {{ self{suffix} }}
        set {{ self{suffix} = newValue }}
    }}
}}''')
        # Call the concrete overload directly in each export. The companion
        # property above supplies a writable key path for environment(_:_:).
        item = 'vsbBorrow(me, SwiftUI.EnvironmentValues.self).value' + suffix
        if managed_type == DATA:
            read, write = f'vsbPackMap({item})', 'vsbUnpackMap(raw, String.self)'
            unpack = 'return SwiftHandle.UnpackMap<string>(raw);'
            pack = f'using var map = SwiftHandle.PackMap(value); {put}(Handle, map);'
        elif managed_type == CONTEXT:
            read, write = f'vsbRetain({item})', 'vsbBorrow(raw, NSManagedObjectContext.self).value'
            unpack = f'return new {CONTEXT}(raw);'
            pack = f'ArgumentNullException.ThrowIfNull(value); {put}(Handle, value.Handle);'
        else:
            read = f'{item}.map(vsbRetain)'
            write = 'raw.map { vsbBorrow($0, VSBFocusedTextModel.self).value }'
            unpack = 'return raw == 0 ? null : new FocusedTextModel(raw);'
            pack = f'{put}(Handle, value?.Handle ?? SwiftHandle.Nil);'
        optional = '?' if managed_type.endswith('?') else ''
        emitter.swift.append(f'''@MainActor public func {get}(_ me: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer{optional} {{
    {read}
}}
@MainActor public func {put}(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer{optional}) {{
    {item} = {write}
}}''')
        emitter.managed.append(f'''namespace SwiftBindings.SwiftUI {{
public sealed partial class EnvironmentValues {{
    [DllImport("__Internal", EntryPoint = "@{get}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {get}(SwiftHandle me);
    [DllImport("__Internal", EntryPoint = "@{put}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern void {put}(SwiftHandle me, SwiftHandle value);
    public {managed_type} {name} {{
        get {{ global::UIKit.MainThread.VerifyAccess(); var raw = {get}(Handle); {unpack} }}
        set {{ global::UIKit.MainThread.VerifyAccess(); {pack} }}
    }}
}}
}}''')
        links = {role: dict(method=token, entryPoint='@' + token + '@') for role, token in (('get', get), ('set', put))}
        emitter.report.append(dict(module='SwiftUI', name=selector, id=row['id'], status='swift-wrapper',
                                   managed='SwiftBindings.SwiftUI.EnvironmentValues.' + name, imports=links,
                                   environmentKeyPath=path, environmentType=managed_type,
                                   environmentReference=managed_type != DATA))


def normalize(signature):
    # The released Swift ABI still qualifies the UIKit trait bridge in SwiftUI.
    return signature.removeprefix('(extension in SwiftUI):').replace(
        'SwiftUI.UITraitBridgedEnvironmentKey', 'UIKit.UITraitBridgedEnvironmentKey')


def audit(functions, linked, rows):
    """Require the property or constrained subscript accessor in each wrapper's unoptimized SIL."""
    import re
    from event_audit import demangle

    refs = {}
    for row in rows:
        if row['module'] != 'SwiftUI' or row['name'] not in (PROPERTY, SUBSCRIPT) or row['status'] != 'swift-wrapper':
            continue
        key = 'SwiftUI:' + row['id']
        if not row['id'].startswith('s:') or not row['id'].endswith('p') or set(row['imports']) != {'get', 'set'}:
            raise ValueError('Incomplete environment accessors for ' + key)
        for role, link in row['imports'].items():
            entry = link['entryPoint']
            if entry not in linked or entry not in functions:
                raise ValueError('Missing compiled environment accessor ' + entry)
            calls = re.findall(r' = function_ref @(\$s\S+) : ', functions[entry])
            calls = [name for name in calls if '17EnvironmentValuesV' in name and name.endswith(('ig', 'is', 'vg', 'vs'))]
            if len(calls) != 1:
                raise ValueError(f'Expected a single environment accessor in {entry}, got {calls}')
            refs[key, role] = entry, '$s' + row['id'][2:-1] + role[0], calls[0]
    if not refs:
        return {}
    names = demangle(sorted({value for _, target, call in refs.values() for value in (target, call)}))
    result = {}
    for (key, role), (entry, target, call) in refs.items():
        signature = normalize(names[target])
        if signature != normalize(names[call]) or '.' + role + 'ter :' not in signature:
            raise ValueError('Incorrect environment overload for ' + key + '.' + role)
        proof = dict(entryPoint=entry, target=target, callee=call, signature=signature)
        result.setdefault(key, {'environmentCalls': {}})['environmentCalls'][role] = proof
    return result


def verify(records, declarations):
    """Reconcile SDK declarations, P/Invokes and the compiler's dispatch evidence."""
    from event_audit import demangle
    checks = []
    for key, row in records.items():
        if not key.startswith('SwiftUI:') or row['name'] not in (PROPERTY, SUBSCRIPT):
            continue
        declaration = declarations.get(key, {})
        shape = KEYS.get(declaration.get('declaration', '').strip())
        calls = declaration.get('environmentCalls', {})
        if (not shape or row['managed'] != 'SwiftBindings.SwiftUI.EnvironmentValues.' + shape[0]
                or set(calls) != {'get', 'set'} or set(row.get('imports', {})) != set(calls)):
            raise ValueError('Incomplete environment evidence for ' + key)
        for role, proof in calls.items():
            target = '$s' + key.removeprefix('SwiftUI:s:')[:-1] + role[0]
            if (proof.get('target') != target or not proof.get('callee')
                    or proof.get('entryPoint') != row['imports'][role]['entryPoint']):
                raise ValueError('Wrong environment accessor for ' + key)
            checks.append((key, proof))
    if checks:
        names = demangle(sorted({p[f] for _, p in checks for f in ('target', 'callee')}))
        for key, proof in checks:
            if any(normalize(names[proof[field]]) != proof.get('signature') for field in ('target', 'callee')):
                raise ValueError('Wrong environment overload for ' + key)
