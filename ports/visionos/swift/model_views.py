"""Close the Model3D generic view builders over AnyView and real native model values."""
import hashlib


SOURCES = {
    'url:': ('FromUrl', ['URL'], 'url: URL'),
    'named:bundle:': ('FromName', ['String', 'Bundle?'], 'named name: String, bundle: Bundle? = nil'),
    'from:configurations:': ('FromCatalog', ['Entity.ConfigurationCatalog', '[String : String]?'],
                             'from catalog: Entity.ConfigurationCatalog, configurations: [String : String]? = nil'),
    'asset:': ('FromAsset', ['Model3DAsset'], 'asset: Model3DAsset'),
}


def constructor_targets(name, symbol):
    if not symbol.startswith('s:') or not symbol.endswith('fc'):
        raise ValueError('Expected an initializer USR')
    target = '$s' + symbol[2:-1] + 'C'
    result = {target}
    # The public graph puts Entity in RealityFoundation. The binary retains
    # RealityKit.Entity plus its RealityFoundation.ConfigurationCatalog extension.
    # This inserts one substitution before the placeholder's second View constraint.
    if (name.startswith('Model3D.init(from:configurations:') and
            '0A10Foundation6EntityC20ConfigurationCatalogV' in target):
        actual = target.replace('0A10Foundation6EntityC20ConfigurationCatalogV',
                                '0aB06EntityC0A10FoundationE20ConfigurationCatalogV', 1)
        if name.endswith('content:placeholder:)'):
            actual = actual.replace('4ViewRd__AuVRd_0_r0_lufC', '4ViewRd__AvWRd_0_r0_lufC')
        result.add(actual)
    return result


def plan(name, text, parameters):
    for labels, (method, args, signature) in SOURCES.items():
        if not name.startswith('Model3D.init(' + labels):
            continue
        variants = [('', '', '', '', ' where Content == ResolvedModel3D', [], {'Content': 'ResolvedModel3D'})]
        model = '@ViewBuilder content: @escaping (ResolvedModel3D) -> Model'
        if labels == 'asset:':
            variants.append(('content:', 'Content', '<Model>', ', ' + model,
                             ' where Content == Model3DPlaceholderContent<Model, EmptyView>, Model : View',
                             ['(ResolvedModel3D) -> Model'], {'Model': 'AnyView'}))
        else:
            variants.append(('content:placeholder:', 'Content', '<Model, Placeholder>',
                             ', ' + model + ', @ViewBuilder placeholder: @escaping () -> Placeholder',
                             ' where Content == Model3DPlaceholderContent<Model, Placeholder>, Model : View, Placeholder : View',
                             ['(ResolvedModel3D) -> Model', '() -> Placeholder'],
                             {'Model': 'AnyView', 'Placeholder': 'AnyView'}))
            variants.append(('transaction:content:', 'Phase', '',
                             ', transaction: Transaction = Transaction(), @ViewBuilder content: @escaping (Model3DPhase) -> Content',
                             '', ['Transaction', '(Model3DPhase) -> Content'], {'Content': 'AnyView'}))
        for end, suffix, generics, tail, where, extra, spec in variants:
            if (name == 'Model3D.init(' + labels + end + ')' and parameters == args + extra and
                    text == 'nonisolated init' + generics + '(' + signature + tail + ')' + where):
                return method + suffix, spec, labels, suffix


def append(emitter, rows):
    append_errors(emitter, rows)
    emitter.managed.append('''namespace SwiftBindings.RealityKit {
using SwiftBindings.SwiftUI;
public static class Model3D {''')
    seen = set()
    for row in rows:
        if row['status'] not in ('available', 'introduced-later') or not row['name'].startswith('Model3D.init('):
            continue
        recipe = plan(row['name'], row['declaration'], row['parameters'])
        if recipe is None:
            continue
        method, spec, labels, kind = recipe
        if method in seen:
            raise ValueError('Ambiguous Model3D factory ' + method)
        seen.add(method)
        token = 'vsbmodel' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
        formal, abi, values, before, native, setup, args = [], [], [], [], [], [], []

        def handle(param, cs, value, swift, *, objc=False, optional=False):
            formal.append(cs)
            abi.append(('global::Foundation.ObjCHandle ' if objc else 'SwiftHandle ') + param)
            values.append(value)
            native.append('_ raw' + param + ': UnsafeMutableRawPointer' + ('?' if optional else ''))
            setup.append('let ' + param + ' = ' + swift)

        if labels == 'named:bundle:':
            formal.append('string name')
            before.extend(['ArgumentException.ThrowIfNullOrEmpty(name);', 'var utf8 = Encoding.UTF8.GetBytes(name);'])
            abi.extend(['[In] byte[] name', 'nint count'])
            values.extend(['utf8', 'utf8.Length'])
            native.extend(['_ name: UnsafeRawPointer?', '_ count: Int'])
            handle('bundle', 'global::Foundation.NSBundle? bundle', 'global::Foundation.SwiftFoundation.Borrow(bundle)',
                   'rawbundle.map { Unmanaged<Foundation.Bundle>.fromOpaque($0).takeUnretainedValue() }', objc=True, optional=True)
            args.extend(['named: vsbString(name, count)', 'bundle: bundle'])
        elif labels == 'url:':
            before.append('ArgumentNullException.ThrowIfNull(url);')
            handle('url', 'global::Foundation.NSUrl url', 'global::Foundation.SwiftFoundation.Borrow(url)',
                   'Unmanaged<Foundation.NSURL>.fromOpaque(rawurl).takeUnretainedValue() as Foundation.URL', objc=True)
            args.append('url: url')
        elif labels == 'from:configurations:':
            before.extend(['ArgumentNullException.ThrowIfNull(catalog);',
                           'using var map = configurations == null ? null : SwiftHandle.PackMap(configurations);'])
            handle('catalog', 'EntityConfigurationCatalog catalog', 'catalog.Handle',
                   'vsbBorrow(rawcatalog, RealityKit.Entity.ConfigurationCatalog.self).value')
            handle('configurations', 'global::System.Collections.Generic.IReadOnlyDictionary<string, string>? configurations',
                   'map ?? SwiftHandle.Nil', 'rawconfigurations.map { vsbUnpackMap($0, String.self) }', optional=True)
            args.extend(['from: catalog', 'configurations: configurations'])
        else:
            before.append('ArgumentNullException.ThrowIfNull(asset);')
            handle('asset', 'Model3DAsset asset', 'asset.Handle', 'vsbBorrow(rawasset, RealityKit.Model3DAsset.self).value')
            args.append('asset: asset')
        if kind == 'Phase':
            before.append('ArgumentNullException.ThrowIfNull(transaction);')
            handle('transaction', 'Transaction transaction', 'transaction.Handle',
                   'vsbBorrow(rawtransaction, SwiftUI.Transaction.self).value')
            args.append('transaction: transaction')
        if kind:
            payload = 'Model3DPhase' if kind == 'Phase' else 'ResolvedModel3D'
            before.extend(['ArgumentNullException.ThrowIfNull(content);',
                           'using var callback = PresentationFactory.RetainFactory(content, data => {',
                           '    using var borrowed = new ' + payload + '(data);',
                           '    var result = content(borrowed);',
                           ('    return ReferenceEquals(result, borrowed) ? borrowed.AsAnyView() : result;'
                            if kind == 'Content' else '    return result;'), '});'])
            handle('content', f'Func<{payload}, View> content', 'callback',
                   'vsbBorrow(rawcontent, VSBPresentationFactory.self).value')
            args.append('content: { content.buildDynamicValue($0) }')
        if 'Placeholder' in spec:
            before.extend(['ArgumentNullException.ThrowIfNull(placeholder);',
                           'using var fallback = PresentationFactory.Retain(placeholder);'])
            handle('placeholder', 'Func<View> placeholder', 'fallback',
                   'vsbBorrow(rawplaceholder, VSBPresentationFactory.self).value')
            args.append('placeholder: { placeholder.build() }')
        entry = dict(module='RealityKit', id=row['id'], name=row['name'], managed='SwiftBindings.RealityKit.Model3D.' + method,
                     status='swift-wrapper', contentBuilder=True, builderSpecialization=spec,
                     imports={'call': dict(method=token, entryPoint='@' + token + '@')})
        emitter.report.append(entry)
        emitter.wrappers[len(emitter.swift)] = token, entry, row['introduced'] if row['status'] == 'introduced-later' else None
        setup.append('return vsbRetain(SwiftUI.AnyView(RealityKit.Model3D(' + ', '.join(args) + ')))')
        emitter.swift.append(f'@MainActor public func {token}({", ".join(native)}) -> UnsafeMutableRawPointer {{\n    '
                             + '\n    '.join(setup) + '\n}')
        body = '\n        '.join(before)
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}({", ".join(abi)});
    /*available:{token}*/public static AnyView {method}({", ".join(formal)}) {{
        /*guard:{token}*/global::UIKit.MainThread.VerifyAccess();
        {body}
        return new AnyView({token}({", ".join(values)}));
    }}''')
    emitter.managed.append('} }')


def append_errors(emitter, rows):
    declarations = {
        'Model3DPhase.error': ('var error: (any Error)? { get }', 'Error', 'get'),
        'Model3DPhase.failure(_:)': ('case failure(any Error)', 'Failure', 'call'),
    }
    for row in rows:
        if row['name'] not in declarations or row['status'] != 'available':
            continue
        expected, name, role = declarations[row['name']]
        if row['declaration'] != expected:
            raise ValueError('Model3DPhase signature has changed')
        token = 'vsbmodelphase' + name.lower()
        member = 'SwiftBindings.RealityKit.Model3DPhase.' + name
        entry = dict(module='RealityKit', id=row['id'], name=row['name'], managed=member,
                     status='swift-wrapper', imports={role: dict(method=token, entryPoint='@' + token + '@')})
        emitter.report.append(entry)
        emitter.wrappers[len(emitter.swift)] = token, entry, row['introduced'] if row['status'] == 'introduced-later' else None
        if role == 'get':
            body = '''let phase = vsbBorrow(raw, RealityKit.Model3DPhase.self).value
    return phase.error.map { Unmanaged.passRetained($0 as Foundation.NSError).toOpaque() }'''
            abi = 'SwiftHandle phase'
            method = f'''public global::Foundation.NSError? Error {{
        get {{
            var result = {token}(Handle);
            return result == 0 ? null : global::Foundation.SwiftFoundation.AdoptError(result);
        }}
    }}'''
        else:
            body = '''let error = Unmanaged<Foundation.NSError>.fromOpaque(raw).takeUnretainedValue()
    return vsbRetain(RealityKit.Model3DPhase.failure(error))'''
            abi = 'global::Foundation.ObjCHandle error'
            method = f'''public static Model3DPhase Failure(global::Foundation.NSError error) {{
        ArgumentNullException.ThrowIfNull(error);
        return new Model3DPhase({token}(global::Foundation.SwiftFoundation.Borrow(error)));
    }}'''
        emitter.swift.append(f'public func {token}(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {{\n    '
                             + body + '\n}')
        emitter.managed.append(f'''namespace SwiftBindings.RealityKit {{
public sealed partial class Model3DPhase {{
    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}({abi});
    {method}
}} }}''')
