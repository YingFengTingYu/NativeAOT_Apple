"""Bind UIKit's nested extensions without duplicating their Foundation owners."""

from emit import hash_method


def collect(primary, expanded, foundation, parents):
    additions = []
    known = {r['id'] for r in primary}
    for name in parents:
        root, = [r for r in foundation if r['name'] == name and r['kind'] in ('class', 'struct', 'enum')
                 and r['status'] == 'available' and not r['generic']]
        if root['id'] in known:
            raise ValueError('Review UIKit reexport of ' + name)
        additions.append(root)
    # Only bring in value types declared by this overlay. Leave methods
    # extending the parent itself to its existing macios or Swift projection.
    children = {tuple(r['path']) for r in expanded if len(r['path']) == 2 and r['path'][0] in parents
                and r['kind'] in ('struct', 'enum') and r['status'] == 'available' and not r['generic']}
    if {p[0] for p in children} != set(parents):
        raise ValueError('Review missing nested UIKit values')
    for row in expanded:
        if tuple(row['path'][:2]) in children and row['id'] not in known:
            additions.append(row)
            known.add(row['id'])
    return [*primary, *additions]


def raw_values(emitter, rows, parents):
    from foundation_keys import append
    keys = [r['name'].removesuffix('.init(rawValue:)') for r in rows if r['path'][0] in parents
            and r['kind'] == 'init' and r['name'].endswith('.init(rawValue:)')
            and r['status'] in ('available', 'introduced-later') and r['parameters'] == ['String']]
    if not keys:
        raise ValueError('Review missing UIKit RawRepresentable keys')
    append(emitter, rows, module='UIKit', keys=keys)


KEY = 'UIApplication.OpenURLOptionsKey'
LEGACY = {KEY + '.hashValue', KEY + '.hash(into:)'}


def legacy_hashes(emitter, rows):
    # The SDK deprecated the owner and its memberwise initializers. Only
    # the two separately indexed Swift Hashable requirements are eligible.
    owner, = [r for r in rows if r['name'] == KEY and r['kind'] == 'struct']
    if owner['status'] != 'deprecated' or not emitter.hasher_emitted:
        raise ValueError('Review UIKit open URL key availability and SwiftHasher')
    methods = []
    for name in sorted(LEGACY):
        row, = [r for r in rows if r['name'] == name and r['status'] == 'available']
        if (not row['id'].endswith('::SYNTHESIZED::' + owner['id']) or
                not row['id'].startswith('s:s20_SwiftNewtypeWrapperPsSHRzSH8RawValueSYRpzrlE')):
            raise ValueError('Review inherited UIKit key signature: ' + name)
        if hash_method(row):
            member, result, native, managed = 'HashInto', 'Void', 'void', 'void'
            extra = ', _ hasher: UnsafeMutableRawPointer'
            action = 'hash(into: &vsbBorrow(hasher, Swift.Hasher.self).value)'
            handle, formal = ', SwiftHandle hasher', ', global::SwiftBindings.SwiftHasher hasher'
            invoke = ('ArgumentNullException.ThrowIfNull(hasher); lock (hasher.Handle) '
                      'vsburlkeyhashinto(bytes, bytes.Length, hasher.Handle);')
        elif row['kind'] == 'property' and row['declaration'] == 'var hashValue: Int { get }':
            member, result, native, managed = 'GetSwiftHashValue', 'Int', 'nint', 'nint'
            extra, action, handle, formal = '', 'hashValue', '', ''
            invoke = 'return vsburlkeygetswifthashvalue(bytes, bytes.Length);'
        else:
            raise ValueError('Review UIKit key member ' + name)
        token = 'vsburlkey' + member.lower()
        entry = dict(module='UIKit', id=row['id'], name=name, status='swift-wrapper',
                     managed='SwiftBindings.UIKit.UIApplicationOpenURLOptionsKey.' + member,
                     imports={'call': dict(method=token, entryPoint='@' + token + '@')})
        emitter.report.append(entry)
        emitter.wrappers[len(emitter.swift)] = token, entry, None
        emitter.swift.append(f'''public func {token}(_ bytes: UnsafeRawPointer?, _ count: Int{extra}) -> {result} {{
    UIKit.UIApplication.OpenURLOptionsKey(rawValue: vsbString(bytes, count)).{action}
}}''')
        methods.append(f'''    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {native} {token}([In] byte[] bytes, nint count{handle});
    /*available:{token}*/public static {managed} {member}(string rawValue{formal}) {{
        /*guard:{token}*/ var bytes = Encoding.UTF8.GetBytes(rawValue);
        {invoke}
    }}''')
    emitter.managed.append('''namespace SwiftBindings.UIKit {
[Obsolete("UIApplication.OpenURLOptionsKey is deprecated. Use scene URL contexts for new code.")]
public static class UIApplicationOpenURLOptionsKey {
''' + '\n'.join(methods) + '\n} }')
