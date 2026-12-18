"""Project the data-driven SwiftUI List and ForEach view-builder families."""
import hashlib


def plan(name, text, params):
    owner, _, rest = name.partition('.')
    if owner not in ('List', 'ForEach') or not rest.startswith('init(') or '@ContentBuilder ' not in text:
        return
    labels = rest[5:-1].split(':')[:-1]
    if len(labels) != len(params) or not params:
        return
    if labels == ['selection', 'content'] and owner == 'List':
        if params[-1] != '() -> Content':
            return
        kind = 'content'
    elif labels[0] == '_' and labels[-1] == ('content' if owner == 'ForEach' else 'rowContent'):
        kind = {'Range<Int>': 'range', 'Data': 'rows',
                ('Binding<Data>' if owner == 'List' else 'Binding<C>'): 'binding'}.get(params[0])
        if not kind:
            return
    else:
        return
    selection = None
    args = dict(zip(labels, params))
    if 'selection' in labels:
        selection = {'Binding<SelectionValue?>?': 'Single',
                     'Binding<Set<SelectionValue>>?': 'Multiple'}.get(args['selection'])
        if not selection or owner != 'List':
            return
    editable = 'editActions' in labels
    tree = 'children' in labels
    keyed = 'id' in labels
    data = 'C' if owner == 'ForEach' and kind == 'binding' else 'Data'
    if editable and (tree or kind != 'binding' or args['editActions'] != f'EditActions<{data}>'):
        return
    if keyed and (kind not in ('rows', 'binding') or args['id'] != f'KeyPath<{data}.Element, ID>'):
        return
    if tree and (owner != 'List' or kind not in ('rows', 'binding') or
                 args['children'] != ('Writable' if kind == 'binding' else '') + 'KeyPath<Data.Element, Data?>'):
        return
    spec = {}
    if kind != 'content':
        expected = ['_'] + (['id'] if keyed else []) + (['children'] if tree else [])
        expected += (['editActions'] if editable else []) + (['selection'] if selection else []) + [labels[-1]]
        value = {'range': 'Int', 'rows': 'Data.Element', 'binding': f'Binding<{data}.Element>'}[kind]
        result = 'RowContent' if owner == 'List' else ('R' if editable else 'Content')
        if labels != expected or params[-1] != f'({value}) -> {result}' or '@escaping' not in text:
            return
        spec[data] = 'Range<Int>' if kind == 'range' else '[VSBListRow]'
        spec[result] = 'AnyView'
        if keyed:
            spec['ID'] = 'Int'
    else:
        spec['Content'] = 'AnyView'
    if selection:
        spec['SelectionValue'] = 'Int'
    method = 'Create' + owner + ('Tree' if tree else '') + ('ById' if keyed else '')
    return method, spec, kind, selection, tree, keyed, editable


def append(emitter, rows):
    names = set()
    known = {r['id'] for r in emitter.report if r['module'] == 'SwiftUI' and
             r['status'] in ('adapter', 'swift-wrapper', 'swift-async')}
    for row in rows:
        if row['kind'] != 'init' or row['status'] not in ('available', 'introduced-later') or row['id'] in known:
            continue
        recipe = plan(row['name'], row['declaration'], row['parameters'])
        if not recipe:
            continue
        method, spec, kind, selection, tree, keyed, editable = recipe
        owner = row['name'].partition('.')[0]
        symbol = 'vsblist' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
        formals, args, abi, native, setup, inputs, wrap = [], [], [], [], [], [], []
        steps = ['global::UIKit.MainThread.VerifyAccess();', 'ArgumentNullException.ThrowIfNull(content);']

        def handle(local, expr, typ):
            abi.append('SwiftHandle ' + local)
            native.append('_ raw' + local + ': UnsafeMutableRawPointer')
            args.append(expr)
            setup.append(f'let {local} = vsbBorrow(raw{local}, {typ}.self).value')

        if kind == 'range':
            formals.extend(['int start', 'int endExclusive'])
            steps.append('if (start > endExclusive) throw new ArgumentOutOfRangeException(nameof(endExclusive));')
            native.extend(['_ lower: Int32', '_ upper: Int32'])
            abi.extend(['int start', 'int endExclusive'])
            args.extend(['start', 'endExclusive'])
            inputs.append('Int(lower)..<Int(upper)')
        elif kind == 'rows':
            formals.append('ListRow[] rows')
            steps.append('using var snapshot = new ListRowsBinding(rows);')
            handle('source', 'snapshot.Handle', 'VSBListRows')
            setup.append('let rows = source.value')
            inputs.append('rows')
        elif kind == 'binding':
            formals.append('ListRowsBinding rows')
            steps.append('ArgumentNullException.ThrowIfNull(rows);')
            handle('source', 'rows.Handle', 'VSBListRows')
            inputs.append('rows')
            wrap.append(('source', 'rows'))
        if keyed:
            inputs.append(r'id: \VSBListRow.id')
        if tree:
            inputs.append(r'children: \VSBListRow.children')
        if editable:
            formals.append('ListEdits edits')
            steps.append('if ((edits & ~ListEdits.All) != 0) throw new ArgumentOutOfRangeException(nameof(edits));')
            args.append('(byte)edits')
            abi.append('byte edits')
            native.append('_ edits: UInt8')
            inputs.append('editActions: vsbEdits(edits)')
        if selection:
            formals.append(('ListSelectionBinding' if selection == 'Single' else 'ListSelectionsBinding') + ' selection')
            steps.append('ArgumentNullException.ThrowIfNull(selection);')
            handle('state', 'selection.Handle', 'VSBList' + selection)
            inputs.append('selection: selection')
            wrap.append(('state', 'selection'))
        param, retain, callback = {
            'content': ('', 'Retain(content)', 'factory.build()'),
            'rows': ('ListRow, ', 'RetainFactory(content, data => content(ListState.Row(SwiftHandle.Read(data))))',
                     'item in factory.build(vsbListEncode(item))'),
            'binding': ('ListRowBinding, ', 'RetainFactory(content, data => content(new ListRowBinding(data)))',
                        'item in factory.listEditor(source, item)'),
            'range': ('int, ', 'RetainFactory(content, data => content(int.Parse(SwiftHandle.Read(data), global::System.Globalization.CultureInfo.InvariantCulture)))',
                      'item in factory.build(String(item))'),
        }[kind]
        formals.append('Func<' + param + 'View> content')
        steps.append(f'using var builder = PresentationFactory.{retain};')
        handle('factory', 'builder', 'VSBPresentationFactory')
        label = 'rowContent' if owner == 'List' and kind != 'content' else 'content'
        inputs.append(label + ': { ' + callback + ' }')
        target = 'SwiftUI.' + owner
        if kind == 'binding' and not (editable or keyed or tree):
            # Binding<Array<Row>> is itself a collection of identifiable bindings.
            # Force the disfavored editable initializer, not the snapshot overload.
            each = 'SwiftUI.ForEach<LazyMapSequence<[VSBListRow].Indices, (Int, Int)>, Int, SwiftUI.AnyView>'
            target = each if owner == 'ForEach' else f'SwiftUI.List<{"Int" if selection else "Never"}, {each}>'
        call = f'SwiftUI.AnyView({target}({", ".join(inputs)}))'
        for state, value in reversed(wrap):
            call = f'SwiftUI.AnyView(VSBBoundContent(state: {state}) {{ {value} in {call} }})'
        setup.append('return vsbRetain(' + call + ')')
        if (method, tuple(formals)) in names:
            raise ValueError('Ambiguous list overload: ' + row['name'])
        names.add((method, tuple(formals)))
        known.add(row['id'])
        entry = dict(module='SwiftUI', id=row['id'], name=row['name'], contentBuilder=True,
                     builderSpecialization=spec, managed='SwiftBindings.SwiftUI.ViewFactory.' + method,
                     status='swift-wrapper', imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')})
        emitter.report.append(entry)
        floor = row['introduced'] if row['status'] == 'introduced-later' else None
        emitter.wrappers[len(emitter.swift)] = (symbol, entry, floor)
        emitter.swift.append(f'@MainActor public func {symbol}({", ".join(native)}) -> UnsafeMutableRawPointer {{ '
                             + '; '.join(setup) + ' }')
        steps.append(f'return new AnyView({symbol}({", ".join(args)}));')
        body = '\n        '.join(steps)
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}({", ".join(abi)});
    /*available:{symbol}*/public static AnyView {method}({", ".join(formals)})
    {{
        /*guard:{symbol}*/{body}
    }}''')
