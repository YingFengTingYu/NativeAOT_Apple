"""Specialize SwiftUI environment modifiers from the SDK's writable properties."""
import re


def lower(row):
    if row['kind'] != 'method' or len(row['path']) != 2:
        return row
    parent, selector = row['path']
    decl = row['declaration'].strip().removeprefix('@export(implementation) ')
    args = row['parameters']
    if (parent in ('View', 'Scene') and row['result'] == 'some ' + parent and row.get('generic')
            and selector in ('environment(_:)', 'environmentObject(_:)')):
        # Reuse the same native object identities for focus and environment.
        # EnvironmentModel has a distinct name to keep Environment(null)
        # unambiguous for existing callers of the key-path overload.
        observable = selector == 'environment(_:)'
        method = 'environment' if observable else 'environmentObject'
        parameter = 'T?' if observable else 'T'
        constraint = 'AnyObject, T : Observable' if observable else 'ObservableObject'
        signature = f'nonisolated func {method}<T>(_ object: {parameter}) -> some {parent} where T : {constraint}'
        if decl == signature and args == [parameter]:
            return dict(row, generic=False, parameters=['@FocusModel?' if observable else '@FocusObject'],
                        environment_object='EnvironmentModel' if observable else 'EnvironmentObject')
    if (parent in ('View', 'Scene') and selector == 'environment(_:_:)' and
            row['result'] == 'some ' + parent and args == ['WritableKeyPath<EnvironmentValues, V>', 'V'] and
            decl == ('nonisolated func environment<V>(_ keyPath: WritableKeyPath<EnvironmentValues, V>, '
                     '_ value: V) -> some ' + parent)):
        return dict(row, generic=False, parameters=['EnvironmentSetting'], environment_setting=True)
    if (parent in ('Scene', 'View') and selector == 'transformEnvironment(_:transform:)' and
            args == ['WritableKeyPath<EnvironmentValues, V>', '(inout V) -> Void'] and
            row['result'] == 'some ' + parent and decl == (
                'nonisolated func transformEnvironment<V>(_ keyPath: WritableKeyPath<EnvironmentValues, V>, '
                'transform: @escaping (inout V) -> Void) -> some ' + parent)):
        return dict(row, generic=False, parameters=['EnvironmentTransform'], environment_setting=True,
                    transform_environment=True)
    if (parent in ('Text', 'View') and selector == 'typesettingLanguage(_:isEnabled:)' and
            args == ['Locale.Language', 'Bool'] and row['result'] == ('Text' if parent == 'Text' else 'some View') and
            decl == (('' if parent == 'Text' else 'nonisolated ') +
                     'func typesettingLanguage(_ language: Locale.Language, isEnabled: Bool = true) -> ' + row['result'])):
        return dict(row, parameters=['String', 'Bool'], locale_language=True)
    return row


def apply(callee, scene, transform=False):
    # Open the existential once. The value and key path always have the
    # same associated type, even for optional Swift values.
    call = callee + '(item.key, item.value)'
    if transform:
        call = callee + '(item.key, transform: { value in callback.changeEnvironment(item.key, &value) })'
    result = 'any SwiftUI.Scene' if scene else 'SwiftUI.AnyView'
    body = call if scene else f'SwiftUI.AnyView({call})'
    helper = f'@MainActor func applying<Entry: VSBEnvironmentEntry>(_ item: Entry) -> {result} {{ {body} }}; '
    load = 'let setting = vsbBorrow(a0, VSBEnvironmentSetting.self).value; '
    if transform:
        load += 'let callback = vsbBorrow(handler, VSBTrigger.self).value; '
    if scene:
        return (load + 'return vsbRetain(vsbBorrow(me, VSBSceneConfiguration.self).value.appending { scene in '
                + helper + 'return applying(setting.entry) })')
    return load + helper + 'return vsbRetain(applying(setting.entry))'


SUPPORT = r'''private protocol VSBEnvironmentEntry {
    associatedtype Value
    var key: WritableKeyPath<SwiftUI.EnvironmentValues, Value> { get }
    var value: Value { get }
}
private struct VSBEnvironmentPair<Value>: VSBEnvironmentEntry {
    let key: WritableKeyPath<SwiftUI.EnvironmentValues, Value>
    let value: Value
}
private struct VSBEnvironmentSetting {
    let entry: any VSBEnvironmentEntry
    @MainActor init<Value>(_ key: WritableKeyPath<SwiftUI.EnvironmentValues, Value>, _ raw: UnsafeMutableRawPointer) {
        let values = vsbBorrow(raw, SwiftUI.EnvironmentValues.self).value
        entry = VSBEnvironmentPair(key: key, value: values[keyPath: key])
    }
}'''


def captures(emitter):
    """Expose properties which still have both accessors after availability filtering."""
    swift = []
    transforms = ['''public sealed class EnvironmentTransform {
    internal Func<EnvironmentValues, EnvironmentSetting> Key { get; }
    internal Action<EnvironmentValues> Apply { get; }
    private EnvironmentTransform(Func<EnvironmentValues, EnvironmentSetting> key, Action<EnvironmentValues> apply) {
        Key = key;
        Apply = apply;
    }''']
    managed = ['''namespace SwiftBindings.SwiftUI {
public sealed class EnvironmentSetting : IDisposable {
    internal SwiftHandle Handle { get; }
    internal EnvironmentSetting(nint raw) => Handle = new SwiftHandle(raw);
    public void Dispose() => Handle.Dispose();
}
public sealed partial class EnvironmentValues {''']
    for row in emitter.report:
        if row['module'] != 'SwiftUI' or not row['name'].startswith('EnvironmentValues.'):
            continue
        links = row.get('imports', {})
        if not {'get', 'set'} <= links.keys() or row['status'] != 'swift-wrapper':
            continue
        key = row.get('environmentKeyPath', row['name'].partition('.')[2])
        if not re.fullmatch(r'[a-zA-Z]\w*', key):
            raise ValueError('Invalid environment property ' + key)
        name = row['managed'].split('.')[-1]
        symbol = links['set']['method'] + 'capture'
        minimum = row.get('requires')
        annotation = f'@available(visionOS {minimum}, *) ' if minimum else ''
        attribute = (f'[global::System.Runtime.Versioning.SupportedOSPlatform("visionos{minimum.removesuffix(".0")}")]\n    '
                     if minimum else '')
        guard = ('global::VisionOS.Platform.Require(' + minimum.replace('.', ', ') + '); ' if minimum else '')
        value = row['environmentType']
        # A model or context getter returns an owned wrapper. Do not hide that
        # ownership inside the value-only transform delegate.
        if not row.get('environmentReference'):
            transforms.append(f'''    {attribute}public static EnvironmentTransform For{name}(Func<{value}, {value}> transform) {{
        {guard}ArgumentNullException.ThrowIfNull(transform);
        return new EnvironmentTransform(static values => values.Capture{name}(), values => values.{name} = transform(values.{name}));
    }}''')
        swift.append(annotation + '@MainActor public func ' + symbol +
                     '(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer { '
                     + 'return vsbRetain(VSBEnvironmentSetting(\\.' + key + ', raw)) }')
        managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}(SwiftHandle values);
    {attribute}public EnvironmentSetting Capture{name}() {{
        {guard}global::UIKit.MainThread.VerifyAccess();
        return new EnvironmentSetting({symbol}(Handle));
    }}''')
    managed.append('}')
    managed.extend(transforms)
    managed.append('}\n}')
    emitter.managed.append('\n'.join(managed))
    return '\n'.join(swift) + '\n'
