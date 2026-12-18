"""Bind editors to a single text/selection owner and validate UTF-16 boundaries in Swift."""
import hashlib
from table_builders import TITLE, heading_parts
from numeric_fields import TITLE_DECL


def plan(name, text, params):
    pair = ['Binding<String>', 'Binding<TextSelection?>']
    inputs = 'text: Binding<String>, selection: Binding<TextSelection?>'
    if name == 'TextEditor.init(text:selection:)':
        if params == pair and text == f'nonisolated init({inputs})':
            return 'CreateTextEditor', {}, None
        return
    inputs += ', prompt: Text? = nil, axis: Axis? = nil'
    pair.extend(['Text?', 'Axis?'])
    if name == 'TextField.init(text:selection:prompt:axis:label:)':
        if (params == pair + ['() -> Label'] and
                text == f'nonisolated init({inputs}, @ContentBuilder label: () -> Label)'):
            return 'CreateTextField', {'Label': 'AnyView'}, None
    if name == 'TextField.init(_:text:selection:prompt:axis:)' and params and params[0] in TITLE_DECL:
        title = params[0]
        generic = '<S>' if title == 'S' else ''
        where = ' where S : StringProtocol' if generic else ''
        expected = f'nonisolated init{generic}({TITLE_DECL[title]}, {inputs})' + where
        if params[1:] == pair and text.removeprefix('@export(implementation) ') == expected:
            spec = {'Label': 'Text'}
            if generic:
                spec['S'] = 'String'
            return 'CreateTextField', spec, title


def emit(emitter, row, owner, method, spec, native, setup, result, formal, abi, args, pre, finish):
    token = 'vsbselect' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
    entry = dict(module='SwiftUI', id=row['id'], name=row['name'], status='swift-wrapper',
                 managed='SwiftBindings.SwiftUI.' + owner + '.' + method,
                 imports={'call': dict(method=token, entryPoint='@' + token + '@')})
    if row['kind'] == 'init':
        entry['contentBuilder'] = True
    if spec:
        entry['builderSpecialization'] = spec
    emitter.report.append(entry)
    emitter.wrappers[len(emitter.swift)] = token, entry, row['introduced'] if row['status'] == 'introduced-later' else None
    emitter.swift.append(f'@MainActor public func {token}({", ".join(native)}) -> UnsafeMutableRawPointer? {{\n    '
                         + '\n    '.join(setup) + '\n}')
    body = '\n        '.join(pre)
    emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}({", ".join(abi)});
    /*available:{token}*/public static {result} {method}({", ".join(formal)}) {{
        /*guard:{token}*/global::UIKit.MainThread.VerifyAccess();
        {body}
        var pointer = {token}({", ".join(args)});
        {finish}
    }}''')


def views(emitter, rows):
    for row in rows:
        if row['kind'] != 'init' or row['status'] not in ('available', 'introduced-later'):
            continue
        recipe = plan(row['name'], row['declaration'], row['parameters'])
        if not recipe:
            continue
        method, spec, title = recipe
        editor = method == 'CreateTextEditor'
        formal, abi, args, pre, native, setup, inputs = [], [], [], [], [], [], []
        if title:
            cs, arg, raw, heading, prepare = heading_parts(title)
            formal.append(TITLE[title] + ' title')
            abi.append(cs)
            args.append(arg)
            native.append(raw)
            setup.append('let title = ' + heading)
            pre.append(prepare)
            inputs.append('title')
        formal.append('SearchSelectionBinding selection')
        abi.append('SwiftHandle state')
        args.append('selection.Handle')
        pre.append('ArgumentNullException.ThrowIfNull(selection);')
        native.append('_ input: UnsafeMutableRawPointer')
        setup.append('let owner = vsbBorrow(input, VSBSearchSelection.self).value')
        inputs.extend(['text: text', 'selection: selection'])
        if not editor:
            for name, kind in [('prompt', 'Text'), ('axis', 'Axis')]:
                formal.append(f'{kind}? {name}')
                abi.append(f'SwiftHandle {name}')
                args.append(f'{name}?.Handle ?? SwiftHandle.Nil')
                native.append(f'_ raw{name}: UnsafeMutableRawPointer?')
                setup.append(f'let {name} = raw{name}.map {{ vsbBorrow($0, SwiftUI.{kind}.self).value }}')
                inputs.append(f'{name}: {name}')
            if title is None:
                formal.append('Func<View> label')
                abi.append('SwiftHandle label')
                args.append('builder')
                pre.extend(['ArgumentNullException.ThrowIfNull(label);', 'using var builder = PresentationFactory.Retain(label);'])
                native.append('_ factory: UnsafeMutableRawPointer')
                setup.append('let builder = vsbBorrow(factory, VSBPresentationFactory.self).value')
                inputs.append('label: { builder.build() }')
        setup.extend(['let content = VSBBoundContent(state: owner.input) { text in',
                      '    AnyView(VSBBoundContent(state: owner.state) { selection in',
                      '        AnyView(SwiftUI.' + method[6:] + '(' + ', '.join(inputs) + '))',
                      '    })', '}',
                      'return vsbRetain(AnyView(VSBActionLifetime(handler: owner, content: content)))'])
        emit(emitter, row, 'ViewFactory', method, spec, native, setup, 'AnyView', formal, abi, args, pre,
             'return new AnyView(pointer);')


RANGES = {
    'init(insertionPoint: String.Index)': ('TextSelection', 'CreateInsertionPoint', 'insertionPoint: ranges[0].lowerBound', 'index'),
    'init(range: Range<String.Index>)': ('TextSelection', 'CreateRange', 'range: ranges[0]', 'single'),
    'init(ranges: RangeSet<String.Index>)': ('TextSelection', 'CreateRanges', 'ranges: RangeSet(ranges)', 'multiple'),
    'case selection(Range<String.Index>)': ('TextSelectionIndices', 'Selection', 'ranges[0]', 'single'),
    'case multiSelection(RangeSet<String.Index>)': ('TextSelectionIndices', 'MultiSelection', 'RangeSet(ranges)', 'multiple'),
}


def selections(emitter, rows):
    for row in rows:
        if (not row['name'].startswith('TextSelection.') or row['declaration'] not in RANGES or
                row['status'] not in ('available', 'introduced-later')):
            continue
        owner, method, expr, shape = RANGES[row['declaration']]
        factory = 'SwiftUI.TextSelection'
        if owner == 'TextSelectionIndices':
            factory += '.Indices.' + method[:1].lower() + method[1:]
        if not row['name'].startswith(('TextSelection.Indices.' if owner == 'TextSelectionIndices' else 'TextSelection.init(')):
            raise ValueError('Unexpected text selection owner')
        setup = ['guard let ranges = vsbSelectionRanges(vsbString(raw, size), pairs, count) else { return nil }',
                 f'return vsbRetain({factory}({expr}))']
        pre = ['ArgumentNullException.ThrowIfNull(text);']
        if shape == 'index':
            arg = 'System.Index index'
            pre.append('System.Range[] ranges = [index..index];')
        elif shape == 'single':
            arg = 'System.Range range'
            pre.append('System.Range[] ranges = [range];')
        else:
            arg = 'params System.Range[] ranges'
            pre.extend(['ArgumentNullException.ThrowIfNull(ranges);',
                        'if (ranges.Length == 0) throw new ArgumentException("Expected a range.", nameof(ranges));'])
        pre.extend(['var bytes = new UTF8Encoding(false, true).GetBytes(text);',
                    'var pairs = new int[checked(2 * ranges.Length)];',
                    'for (int i = 0; i < ranges.Length; ++i) {',
                    '    var (start, length) = ranges[i].GetOffsetAndLength(text.Length);'])
        if shape == 'multiple':
            pre.append('    if (length == 0) throw new ArgumentException("Empty range.", nameof(ranges));')
        pre.extend(['    pairs[2 * i] = start;', '    pairs[2 * i + 1] = length;', '}'])
        emitter.managed.append(f'namespace SwiftBindings.SwiftUI {{ public sealed partial class {owner} {{')
        emit(emitter, row, owner, method, {},
             ['_ raw: UnsafeRawPointer?', '_ size: Int', '_ pairs: UnsafePointer<Int32>?', '_ count: Int'], setup,
             owner, ['string text', arg], ['[In] byte[] text', 'nint length', '[In] int[] pairs', 'nint count'],
             ['bytes', 'bytes.Length', 'pairs', 'ranges.Length'], pre,
             f'return pointer != 0 ? new {owner}(pointer) : throw new ArgumentException("Select whole characters.");')
        emitter.managed.append('} }')
