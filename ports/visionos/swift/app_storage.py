"""Specialize SwiftUI.AppStorage and SceneStorage while preserving native Binding ownership and optional removal."""
import re

# Swift value, C# value, input and output conversions on either side of the ABI.
# Strings are length-delimited UTF-8. Negative lengths mean nil. Preserve Double
# bits, including -0, without relying on the process locale.
TYPES = {
    'Bool': ('Bool', 'bool', 'Bool(text)', 'String(value)', 'input ? "true" : "false"', 'bool.Parse(text)'),
    'Int': ('Int', 'long', 'Int(text)', 'String(value)', 'input.ToString(Culture)', 'long.Parse(text, Culture)'),
    'Double': ('Double', 'double', 'UInt64(text).map(Double.init(bitPattern:))', 'String(value.bitPattern)',
               'BitConverter.DoubleToUInt64Bits(input).ToString(Culture)',
               'BitConverter.UInt64BitsToDouble(ulong.Parse(text, Culture))'),
    'String': ('String', 'string', 'Optional(text)', 'value', 'input', 'text'),
    'Data': ('Foundation.Data', 'byte[]', 'Data(base64Encoded: text)', 'value.base64EncodedString()',
             'Convert.ToBase64String(input)', 'Convert.FromBase64String(text)'),
    'URL': ('Foundation.URL', 'Uri', 'URL(string: text)', 'value.absoluteString',
            'input.AbsoluteUri', 'new Uri(text, UriKind.Absolute)'),
    'Date': ('Foundation.Date', 'DateTimeOffset', 'Double(text).map { Date(timeIntervalSince1970: $0 / 1000) }',
             'String(Int64((value.timeIntervalSince1970 * 1000).rounded()))',
             'input.ToUnixTimeMilliseconds().ToString(Culture)', 'DateTimeOffset.FromUnixTimeMilliseconds(long.Parse(text, Culture))'),
    'RawInt': ('VSBStoredRaw<Int>', 'long', 'Int(text).map(VSBStoredRaw.init(rawValue:))',
               'String(value.rawValue)', 'input.ToString(Culture)', 'long.Parse(text, Culture)'),
    'RawString': ('VSBStoredRaw<String>', 'string', 'Optional(VSBStoredRaw(rawValue: text))',
                  'value.rawValue', 'input', 'text'),
}

HEAD = '''namespace SwiftBindings.SwiftUI {
public sealed class PreferenceBinding<T> : IDisposable {
    readonly SwiftHandle handle;
    readonly Func<SwiftHandle, T> read;
    readonly Action<SwiftHandle, T> write;
    internal PreferenceBinding(nint pointer, Func<SwiftHandle, T> read, Action<SwiftHandle, T> write) {
        handle = new SwiftHandle(pointer);
        this.read = read;
        this.write = write;
    }

    public T Value {
        get { global::UIKit.MainThread.VerifyAccess(); return read(handle); }
        set { global::UIKit.MainThread.VerifyAccess(); write(handle, value); }
    }
    public void Dispose() => handle.Dispose();
}
'''


def plan(declaration, scene=False):
    if scene:
        if '_ key: String)' not in declaration:
            return None
        declaration = declaration.replace('_ key: String)', '_ key: String, store: UserDefaults? = nil)')
    for name in TYPES:
        raw = name.startswith('Raw')
        value = name[3:] if raw else name
        required = 'Value : RawRepresentable, Value.RawValue == ' + value if raw else 'Value == ' + value
        optional = 'Value == R?, R : RawRepresentable, R.RawValue == ' + value if raw else 'Value == ' + value + '?'
        if declaration == 'init(wrappedValue: Value, _ key: String, store: UserDefaults? = nil) where ' + required:
            return name, False
        if declaration == ('init<R>' if raw else 'init') + '(_ key: String, store: UserDefaults? = nil) where ' + optional:
            return name, True


def imports(token, args, result='nint'):
    return f'''    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern {result} {token}({args});'''


def report(emitter, row, member, methods):
    entry = dict(module='SwiftUI', id=row['id'], name=row['name'], status='swift-wrapper',
                 managed='SwiftBindings.SwiftUI.' + member, preference=member,
                 imports={role: dict(method=token, entryPoint='@' + token + '@') for role, token in methods.items()})
    emitter.report.append(entry)
    return entry


def append(emitter, rows):
    emitter.swift.append('''private struct VSBStoredRaw<Value>: RawRepresentable { let rawValue: Value }
@MainActor private struct VSBScenePreference<Value>: SwiftUI.View {
    @SceneStorage private var current: Value
    let factory: VSBPresentationFactory

    init(_ storage: SwiftUI.SceneStorage<Value>, _ factory: VSBPresentationFactory) {
        _current = storage
        self.factory = factory
    }

    var body: some SwiftUI.View {
        // Register the dependency while SwiftUI evaluates this live scene.
        let _ = current
        return factory.buildDynamicValue(_current)
    }
}''')
    emitter.swift.append('''@MainActor public func vsbcopylocation(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    Unmanaged<AnyObject>.fromOpaque(raw).retain().toOpaque()
}''')
    emitter.managed.append(HEAD)
    for kind in ('AppStorage', 'SceneStorage'):
        append_kind(emitter, rows, kind)
    emitter.managed.append('}')


def append_kind(emitter, rows, kind):
    selected, properties = {}, {}
    for row in rows:
        if not row['name'].startswith(kind + '.') or row['status'] not in ('available', 'introduced-later'):
            continue
        if row['kind'] == 'property':
            properties[row['name'].split('.')[1]] = row
        elif recipe := plan(row['declaration'], kind == 'SceneStorage'):
            if recipe in selected:
                raise ValueError('Ambiguous AppStorage initializer ' + row['id'])
            selected[recipe] = row
    for (name, optional), row in sorted(selected.items()):
        emit(emitter, row, properties, name, optional, kind)


def emit(emitter, row, properties, name, optional, kind):
    scene = kind == 'SceneStorage'
    swift, cs, parse, encode, pack, unpack = TYPES[name]
    label = ('Optional' if optional else '') + name
    owner = ('SceneStored' if scene else 'Stored') + label
    value_type = cs + ('?' if optional else '')
    native = swift + ('?' if optional else '')
    token = ('vsbscenepreference' if scene else 'vsbpreference') + label.lower()
    create, read, write, project = [token + s for s in ('make', 'read', 'write', 'project')]
    entry = report(emitter, row, owner + ('.Create' if scene else '.Open'), {'call': create})
    floor = row['introduced'] if row['status'] == 'introduced-later' else None
    emitter.wrappers[len(emitter.swift)] = create, entry, floor
    args = '_ bytes: UnsafeRawPointer?, _ size: Int'
    decode = f'guard let value = ({parse}) else {{ return nil }}'
    start = '' if optional else f'let text = vsbString(bytes, size)\n    {decode}'
    initial = '' if optional else 'wrappedValue: value, '
    if scene:
        setup = 'guard let raw else { return nil }; let factory = vsbBorrow(raw, VSBPresentationFactory.self).value'
        construct = f'SwiftUI.SceneStorage<{native}>({initial}vsbString(key, length))'
        result = f'SwiftUI.AnyView(VSBScenePreference({construct}, factory))'
    else:
        setup = 'let store = raw.map { Unmanaged<Foundation.UserDefaults>.fromOpaque($0).takeUnretainedValue() }'
        result = f'SwiftUI.AppStorage<{native}>({initial}vsbString(key, length), store: store)'
    emitter.swift.append(f'''@MainActor public func {create}(_ key: UnsafeRawPointer?, _ length: Int, {args},
    _ raw: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer? {{
    {setup}
    {start}
    return vsbRetain({result})
}}''')
    # Each Swift property has one USR, regardless of the specialization count.
    # Audit its direct getter/setter on StoredBool and test all closed variants.
    witness = label == 'Bool'
    if witness:
        value = report(emitter, properties['wrappedValue'], owner + '.Value', {'get': read, 'set': write})
        binding = report(emitter, properties['projectedValue'], owner + '.ProjectedValue', {'get': project})
        emitter.wrappers[len(emitter.swift)] = project, binding, None
    storage = f'vsbBorrow(raw, SwiftUI.{kind}<{native}>.self).value'
    bound = f'vsbBorrow(raw, SwiftUI.Binding<{native}>.self).value'
    emitter.swift.append(f'''@MainActor public func {project}(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {{
    vsbRetain({storage}.projectedValue)
}}''')
    if witness:
        emitter.wrappers[len(emitter.swift)] = read, value, None
    unwrap = 'guard let value = result else { return nil }' if optional else 'let value = result'
    emitter.swift.append(f'''@MainActor public func {read}(_ raw: UnsafeMutableRawPointer, _ binding: UInt8) -> UnsafeMutableRawPointer? {{
    let result = binding == 0 ? {storage}.wrappedValue : {bound}.wrappedValue
    {unwrap}
    return vsbCopy({encode})
}}''')
    if witness:
        emitter.wrappers[len(emitter.swift)] = write, value, None
    if optional:
        decode = f'''let value: {native}
    if size < 0 {{ value = nil }} else {{
        let text = vsbString(bytes, size)
        guard let decoded = ({parse}) else {{ return 0 }}
        value = decoded
    }}'''
    else:
        decode = start.replace('return nil', 'return 0')
    emitter.swift.append(f'''@MainActor public func {write}(_ raw: UnsafeMutableRawPointer, _ binding: UInt8, {args}) -> UInt8 {{
    {decode}
    if binding == 0 {{ {storage}.wrappedValue = value }}
    else {{ {bound}.wrappedValue = value }}
    return 1
}}''')
    abi = '[In] byte[] bytes, nint size'
    param = '' if optional else cs + ' initial, '
    default = 'null' if optional else 'Pack(initial)'
    missing = 'return null;' if optional else 'throw new InvalidOperationException("Missing Swift preference value.");'
    check = '' if cs in ('long', 'bool', 'double', 'DateTimeOffset') else 'ArgumentNullException.ThrowIfNull(input);'
    pack_arg = 'input.Value' if optional and not check else 'input'
    pack_code = f'input == null ? null : Pack({pack_arg})' if optional else 'Pack(input)'
    if scene:
        last_arg = ', SwiftHandle factory'
        signature = f'AnyView Create(string key, {param}Func<{owner}, View> content)'
        borrow = f'''ArgumentNullException.ThrowIfNull(content);
        using var factory = PresentationFactory.RetainFactory(content, data => {{
            using var borrowed = new {owner}(data);
            return content(borrowed);
        }});'''
        last_value, output = 'factory', 'AnyView'
    else:
        last_arg = ', global::Foundation.ObjCHandle store'
        signature = f'{owner} Open(string key, {param}global::Foundation.NSUserDefaults? store = null)'
        borrow = ''
        last_value, output = 'store?.NativeHandle ?? global::Foundation.ObjCHandle.Nil', owner
    copy = ''
    if scene:
        copy = imports('vsbcopylocation', 'SwiftHandle pointer') + f'''
    /// <summary>Retain this location for later actions while the SwiftUI view is mounted.</summary>
    public {owner} Copy() {{
        global::UIKit.MainThread.VerifyAccess();
        return new {owner}(vsbcopylocation(handle));
    }}'''
    emitter.managed.append(f'''public sealed class {owner} : IDisposable {{
    readonly SwiftHandle handle;
    {owner}(nint pointer) => handle = new SwiftHandle(pointer);
{copy}
    static global::System.Globalization.CultureInfo Culture => global::System.Globalization.CultureInfo.InvariantCulture;
    static byte[] Pack({cs} input) {{
        {check}
        return Encoding.UTF8.GetBytes({pack});
    }}
    static {value_type} Unpack(nint data) {{
        if (data == 0) {{ {missing} }}
        string text = SwiftHandle.Read(data);
        return {unpack};
    }}
{imports(create, '[In] byte[] key, nint length, ' + abi + last_arg)}
{imports(read, 'SwiftHandle pointer, byte binding')}
{imports(write, 'SwiftHandle pointer, byte binding, ' + abi, 'byte')}
{imports(project, 'SwiftHandle pointer')}
    /*available:{create}*/public static {signature} {{
        /*guard:{create}*/global::UIKit.MainThread.VerifyAccess();
        ArgumentException.ThrowIfNullOrEmpty(key);
        var name = Encoding.UTF8.GetBytes(key);
        byte[]? data = {default};
        {borrow}
        var pointer = {create}(name, name.Length, data ?? Array.Empty<byte>(), data?.Length ?? -1, {last_value});
        if (pointer == 0) throw new ArgumentException("Invalid initial preference value.");
        return new {output}(pointer);
    }}
    public {value_type} Value {{
        get {{ global::UIKit.MainThread.VerifyAccess(); return Unpack({read}(handle, 0)); }}
        set {{
            global::UIKit.MainThread.VerifyAccess();
            var input = value;
            byte[]? data = {pack_code};
            if ({write}(handle, 0, data ?? Array.Empty<byte>(), data?.Length ?? -1) == 0)
                throw new ArgumentException("Invalid preference value.");
        }}
    }}
    public PreferenceBinding<{value_type}> ProjectedValue {{
        get {{
            global::UIKit.MainThread.VerifyAccess();
            return new({project}(handle), static h => Unpack({read}(h, 1)), static (h, input) => {{
                byte[]? data = {pack_code};
                if ({write}(h, 1, data ?? Array.Empty<byte>(), data?.Length ?? -1) == 0)
                    throw new ArgumentException("Invalid projected preference value.");
            }});
        }}
    }}
    public void Dispose() => handle.Dispose();
}}''')


def target(usr, role):
    ending = 'fc' if role == 'call' else 'vp'
    if not usr.startswith(('s:7SwiftUI10AppStorageV', 's:7SwiftUI12SceneStorageV')) or not usr.endswith(ending):
        raise ValueError('Unexpected AppStorage accessor ' + usr)
    return '$s' + usr[2:-1] + ('C' if role == 'call' else role[0])


def audit(functions, linked, rows):
    result = {}
    for row in rows:
        if 'preference' not in row:
            continue
        calls = {}
        for role, link in row['imports'].items():
            entry = link['entryPoint']
            expected = target(row['id'], role)
            matches = re.findall(r' = function_ref @(\$s7SwiftUI(?:10App|12Scene)StorageV[^ ]+) : ', functions.get(entry, ''))
            if entry not in linked or matches != [expected]:
                raise ValueError(f'AppStorage dispatch mismatch: {entry} -> {matches}, expected {expected}')
            calls[role] = dict(entryPoint=entry, target=expected)
        result['SwiftUI:' + row['id']] = dict(preferenceCalls=calls)
    return result


def verify(records, declarations):
    for key, row in records.items():
        if not key.startswith('SwiftUI:') or not row['name'].startswith(('AppStorage.', 'SceneStorage.')):
            continue
        source = declarations[key]
        kind = row['name'].partition('.')[0]
        scene = kind == 'SceneStorage'
        prefix = 'SceneStored' if scene else 'Stored'
        recipe = plan(source['declaration'], scene)
        if recipe:
            name, optional = recipe
            member = prefix + ('Optional' if optional else '') + name + ('.Create' if scene else '.Open')
            roles = {'call'}
        elif row['name'] == kind + '.wrappedValue':
            member, roles = prefix + 'Bool.Value', {'get', 'set'}
        elif row['name'] == kind + '.projectedValue':
            member, roles = prefix + 'Bool.ProjectedValue', {'get'}
        else:
            raise ValueError('Unknown preference specialization ' + key)
        expected = {role: dict(entryPoint=link['entryPoint'], target=target(key.split(':', 1)[1], role))
                    for role, link in row['imports'].items()}
        if (set(expected) != roles or source.get('preferenceCalls') != expected or
                row['managed'] != 'SwiftBindings.SwiftUI.' + member):
            raise ValueError('Incorrect SwiftUI storage projection ' + key)
