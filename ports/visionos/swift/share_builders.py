"""Concrete Transferable previews and ShareLink collection initializers."""
import hashlib
from table_builders import TITLE, heading_parts

SHAPES = ((), ('image',), ('icon',), ('image', 'icon'))
SUFFIX = {'S': '', 'Text': '', 'LocalizedStringKey': 'Localized', 'LocalizedStringResource': 'Resource'}


def plan(name, text, params, symbol):
    if not name.startswith(('SharePreview.init(', 'ShareLink.init(')) or not params:
        return
    title = params[0] if params[0] in TITLE else None
    if title == 'S' and 'S : StringProtocol' not in text:
        return
    rest = params[int(bool(title)):]
    suffix = SUFFIX.get(title, '')
    if name.startswith('SharePreview.'):
        labels = tuple(p.lower() for p in rest)
        if (not title or labels not in SHAPES or rest != [p.title() for p in labels] or
                name != 'SharePreview.init(_:' + ''.join(p + ':' for p in labels) + ')'):
            return
        spec = {k.title(): 'SwiftUI.Image' if k in labels else 'Never' for k in ('image', 'icon')}
        method = 'CreateSharePreview' + suffix + ('WithIcon' if labels == ('icon',) else '')
        return method, spec, title, labels
    if not rest or rest[0] not in ('I', 'Data') or rest[1:3] != ['Text?', 'Text?']:
        return
    many = rest[0] == 'Data'
    label = name.endswith(':label:)')
    preview = 'preview:' in name
    expected = 'ShareLink.init(' + ('_:' if title else '') + ('items:' if many else 'item:') + 'subject:message:'
    expected += ('preview:' if preview else '') + ('label:' if label else '') + ')'
    if (expected != name or (label and (title or '@ContentBuilder label: () -> Label' not in text)) or
            not many and (not preview or 'Data == CollectionOfOne<I>' not in text or 'I : Transferable' not in text)):
        return
    tail = []
    if preview:
        tail.append(('(Data.Element) -> ' if many else '') + 'SharePreview<PreviewImage, PreviewIcon>')
        if many and 'preview: @escaping ' + tail[0] not in text:
            return
    if label:
        tail.append('() -> Label')
    if rest[3:] != tail:
        return
    if preview:
        element = 'String'
    else:
        # The graph elides the extension constraint from the declaration.
        types = [t for t, marker in [('URL', '10Foundation3URLV7ElementRtz'), ('String', 'SS7ElementRtz')]
                 if marker in symbol]
        if len(types) != 1:
            return
        element = types[0]
    spec = {'Data': '[' + element + ']' if many else 'CollectionOfOne<String>'}
    if preview:
        spec.update(PreviewImage='SwiftUI.Image or Never', PreviewIcon='SwiftUI.Image or Never')
    if label:
        spec.update(Label='AnyView')
    return 'CreateShareLink' + suffix, spec, title, (many, label, preview, element)


HANDLE = """namespace SwiftBindings.SwiftUI {
public sealed class SharePreview : IDisposable {
    internal SwiftHandle Handle { get; }
    internal byte Shape { get; }
    internal SharePreview(nint retained, byte shape) {
        Handle = new SwiftHandle(retained);
        Shape = shape;
    }
    public void Dispose() => Handle.Dispose();

    internal static SwiftHandle Pack(SharePreview[] previews, int count, out byte shape) {
        ArgumentNullException.ThrowIfNull(previews);
        if (previews.Length != count || count == 0)
            throw new ArgumentException("Supply one preview for each item.", nameof(previews));
        var copy = (SharePreview[])previews.Clone();
        ArgumentNullException.ThrowIfNull(copy[0]);
        shape = copy[0].Shape;
        foreach (var value in copy)
            if (value is null || value.Shape != shape)
                throw new ArgumentException("All previews must use the same image and icon types.", nameof(previews));
        return SwiftHandle.Pack(copy, static value => value.Handle);
    }
}
}"""


def append(emitter, rows):
    seen = set()
    for row in rows:
        if row['kind'] != 'init' or row['status'] not in ('available', 'introduced-later'):
            continue
        recipe = plan(row['name'], row['declaration'], row['parameters'], row['id'])
        if not recipe:
            continue
        method, spec, title, options = recipe
        token = 'vsbshare' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
        formal, abi, arg, native, inputs = [], [], [], [], []
        pre = ['global::UIKit.MainThread.VerifyAccess();']
        setup = []
        if title:
            cs, pass_arg, raw, heading, check = heading_parts(title)
            formal.append(TITLE[title] + ' title')
            abi.append(cs)
            arg.append(pass_arg)
            native.append(raw)
            pre.append(check)
            setup.append('let title = ' + heading)
            inputs.append('title')

        def handle(name, managed, value, swift, optional=False):
            formal.append(managed + ' ' + name)
            abi.append('SwiftHandle ' + name)
            arg.append(value)
            native.append('_ raw' + name + ': UnsafeMutableRawPointer' + ('?' if optional else ''))
            setup.append('let ' + name + ' = ' + swift)
            inputs.append(name + ': ' + name)

        if row['name'].startswith('SharePreview.'):
            result = 'SharePreview'
            for part in options:
                pre.append(f'ArgumentNullException.ThrowIfNull({part});')
                handle(part, 'Image', part + '.Handle', f'vsbBorrow(raw{part}, SwiftUI.Image.self).value')
            setup.append('return vsbRetain(SwiftUI.SharePreview(' + ', '.join(inputs) + '))')
            finish = 'return new SharePreview(value, ' + str(SHAPES.index(options)) + ');'
        else:
            result = 'AnyView'
            many, label, preview, element = options
            if many:
                urls = element == 'URL'
                pack = ('SwiftHandle.Pack(items, static item => global::Foundation.SwiftFoundation.Borrow(item))'
                        if urls else 'StringLabels.Pack(items)')
                unpack = ('vsbBorrow(rawitems, [AnyObject].self).value.map { ($0 as! Foundation.NSURL) as Foundation.URL }'
                          if urls else 'vsbBorrow(rawitems, [String].self).value')
                pre.extend(['ArgumentNullException.ThrowIfNull(items);',
                            'if (items.Length == 0) throw new ArgumentException("No items to share.", nameof(items));',
                            'using var packed = ' + pack + ';'])
                handle('items', 'SwiftFoundationUrl[]' if urls else 'string[]', 'packed', unpack)
            else:
                formal.append('string item')
                pre.append('var bytes = Encoding.UTF8.GetBytes(item);')
                abi.append('[In] byte[] bytes, nint length')
                arg.append('bytes, bytes.Length')
                native.append('_ bytes: UnsafeRawPointer, _ length: Int')
                inputs.append('item: vsbString(bytes, length)')
            for part in ('subject', 'message'):
                handle(part, 'Text?', part + '?.Handle ?? SwiftHandle.Nil',
                       'raw' + part + '.map { vsbBorrow($0, SwiftUI.Text.self).value }', True)
            if preview:
                if many:
                    formal.append('SharePreview[] previews')
                    pre.append('using var pictures = SharePreview.Pack(previews, items.Length, out byte shape);')
                    arg.append('pictures, shape')
                    inputs.append('preview: { index[$0] ?? previews[0] }')
                else:
                    formal.append('SharePreview preview')
                    pre.append('ArgumentNullException.ThrowIfNull(preview);')
                    arg.append('preview.Handle, preview.Shape')
                    inputs.append('preview: preview')
                abi.append('SwiftHandle pictures, byte shape')
                native.append('_ pictures: UnsafeMutableRawPointer, _ shape: UInt8')
            if label:
                pre.append('using var builder = PresentationFactory.Retain(label);')
                handle('label', 'Func<View>', 'builder!', 'vsbBorrow(rawlabel, VSBPresentationFactory.self).value')
                inputs[-1] = 'label: { label.build() }'
            invoke = 'return vsbRetain(SwiftUI.AnyView(SwiftUI.ShareLink(' + ', '.join(inputs) + ')))'
            finish = 'return new AnyView(value);'
            if preview:
                # One generic call site. Its constructor reference must match the SDK USR in SIL.
                setup.append('func make<P: Transferable, Q: Transferable>(_ p: P.Type, _ q: Q.Type) -> UnsafeMutableRawPointer? {')
                if many:
                    setup.extend(['    let previews = vsbUnpackArray(pictures, SwiftUI.SharePreview<P, Q>.self)',
                                  '    var lookup: [String: SwiftUI.SharePreview<P, Q>] = [:]',
                                  '    for (key, value) in zip(items, previews) {',
                                  '        guard lookup.updateValue(value, forKey: key) == nil else { return nil }',
                                  '    }', '    let index = lookup'])
                    finish = ('if (value == 0) throw new ArgumentException("Preview keys must be unique in Swift.", nameof(items));\n'
                              '        ' + finish)
                else:
                    setup.append('    let preview = vsbBorrow(pictures, SwiftUI.SharePreview<P, Q>.self).value')
                setup.extend(['    ' + invoke, '}', 'switch shape {'])
                for i, shape in enumerate(SHAPES):
                    types = ['SwiftUI.Image.self' if key in shape else 'Never.self' for key in ('image', 'icon')]
                    setup.append(f'case {i}: return make({", ".join(types)})')
                setup.extend(['default: return nil', '}'])
            else:
                setup.append(invoke)
        signature = method, tuple(formal)
        if signature in seen:
            raise ValueError('Ambiguous ShareLink constructor ' + row['id'])
        seen.add(signature)
        entry = dict(module='SwiftUI', id=row['id'], name=row['name'], contentBuilder=True,
                     builderSpecialization=spec, managed='SwiftBindings.SwiftUI.ViewFactory.' + method,
                     status='swift-wrapper', imports={'call': dict(method=token, entryPoint='@' + token + '@')})
        emitter.report.append(entry)
        floor = row['introduced'] if row['status'] == 'introduced-later' else None
        emitter.wrappers[len(emitter.swift)] = token, entry, floor
        emitter.swift.append(f'@MainActor public func {token}({", ".join(native)}) -> UnsafeMutableRawPointer? {{\n    '
                             + '\n    '.join(setup) + '\n}')
        body = '\n        '.join(pre)
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}({", ".join(abi)});
    /*available:{token}*/public static {result} {method}({", ".join(formal)}) {{
        /*guard:{token}*/{body}
        var value = {token}({", ".join(arg)});
        {finish}
    }}''')
