"""Project fixed-arity SwiftUI result builders and verify each direct call in SIL."""
import hashlib
import re

BUILDERS = ('ToolbarContentBuilder', 'TabContentBuilder', 'TableRowBuilder', 'TableColumnBuilder', 'SliderTickBuilder')


COMMANDS = {
    'WithCommandExpression': ('buildExpression(_:)', ['Content'],
        'buildExpression<Content>(_ content: Content) -> Content where Content : Commands', 'items[0]'),
    'WithOptionalCommand': ('buildIf(_:)', ['C?'],
        'buildIf<C>(_ content: C?) -> C? where C : Commands', 'enabled == 0 ? nil : items[0]'),
    **{'With' + label.title() + 'Command': (
        'buildEither(' + label + ':)', [value],
        'buildEither<T, F>(' + label + ': ' + value + ') -> _ConditionalContent<T, F> where T : Commands, F : Commands',
        label + ': items[0]') for label, value in [('first', 'T'), ('second', 'F')]},
}


def command_plan(name, text, parameters):
    text = text.strip().removeprefix('@export(implementation) ')
    for method, (suffix, types, signature, _) in COMMANDS.items():
        if name == 'CommandsBuilder.' + suffix and parameters == types and text == 'static func ' + signature:
            return method, 1
    n = len(parameters)
    if n not in range(1, 11) or name != 'CommandsBuilder.buildBlock(' + '_:' * n + ')':
        return
    if n == 1:
        if parameters == ['C'] and text == 'static func buildBlock<C>(_ content: C) -> C where C : Commands':
            return 'WithCommands', n
        return
    args = ['C' + str(i) for i in range(n)]
    params = ', '.join('_ ' + t.lower() + ': ' + t for t in args)
    bounds = ', '.join(t + ' : Commands' for t in args)
    signature = f'static func buildBlock<{", ".join(args)}>({params}) -> some Commands where {bounds}'
    if parameters == args and text == signature:
        return 'WithCommands', n


def plan(name, text, parameters):
    if name.startswith('CommandsBuilder.'):
        return command_plan(name, text, parameters)
    owner = name.partition('.')[0]
    n = len(parameters)
    if (owner not in BUILDERS or n > 10 or name != owner + '.buildBlock(' + '_:' * n + ')' or
            not text.removeprefix('@export(implementation) ').startswith('static func buildBlock')):
        return
    if n > 1 and parameters != ['C' + str(i) for i in range(n)]:
        return
    if owner == 'SliderTickBuilder' and '-> some SliderTickContent<V>' in text:
        if n > 1 and not all(f'C{i} : SliderTickContent' in text for i in range(n)):
            return
        return 'CreateSlider', n
    if n == 0:
        return
    if owner == 'ToolbarContentBuilder':
        for constraint, method in [('ToolbarContent', 'WithToolbar'),
                                   ('CustomizableToolbarContent', 'WithCustomizableToolbar')]:
            if (f'-> some {constraint} where' in text and
                    all(p + ' : ' + constraint in text for p in parameters)):
                return method, n
    if owner == 'TabContentBuilder' and '-> some TabContent<TabValue>' in text:
        return 'GroupTabs', n
    if owner == 'TableRowBuilder' and 'Value == ' + parameters[0] + '.TableRowValue' in text:
        return 'CreateTableRows', n
    if owner == 'TableColumnBuilder' and 'RowValue == ' + parameters[0] + '.TableRowValue' in text:
        if all(p + '.TableColumnSortComparator == Never' in text for p in parameters):
            return 'CreateColumns', n
        if 'Sort == Column.TableColumnSortComparator' in text or '-> TupleTableColumnContent<RowValue, Sort,' in text:
            return 'CreateSortableColumns', n


SUPPORT = r'''private struct VSBBlockRow: Identifiable {
    let id: Int
    let cells: [String]
}

private typealias VSBBlockOrder = Foundation.KeyPathComparator<VSBBlockRow>
private struct VSBSortedColumns<Columns: TableColumnContent>: View
    where Columns.TableRowValue == VSBBlockRow, Columns.TableColumnSortComparator == VSBBlockOrder {
    let rows: [VSBBlockRow]
    let columns: Columns
    @State private var order: [VSBBlockOrder] = []
    init(_ rows: [VSBBlockRow], _ columns: Columns) {
        self.rows = rows
        self.columns = columns
    }
    var body: some View {
        Table(order.isEmpty ? rows : rows.sorted(using: order), sortOrder: $order) { return columns }
    }
}

@available(visionOS @tick@, *)
private struct VSBBlockSlider<Ticks: SliderTickContent>: View where Ticks.Value == Double {
    let label: String
    let ticks: Ticks
    @State var value: Double
    var body: some View {
        Slider(value: $value, label: { Text(label) }, ticks: { return ticks })
    }
}'''

MANAGED = '''namespace SwiftBindings.SwiftUI {
public sealed record CommandMenuSlot(string Title, AnyView Content);
public sealed record ToolbarSlot(ToolbarItemPlacement Placement, AnyView Content, string? Id = null);
public static class ResultBuilders {
    static SwiftHandle Rows(string[][] rows, int count) {
        ArgumentNullException.ThrowIfNull(rows);
        var flat = new string[checked(count * rows.Length)];
        for (int i = 0; i < rows.Length; i++) {
            var row = rows[i];
            if (row == null || row.Length != count)
                throw new ArgumentException("Expected one cell per column.", nameof(rows));
            Array.Copy(row, 0, flat, i * count, count);
        }
        return StringLabels.Pack(flat);
    }
'''


def emit(emitter, row, method, n):
    owner = row['name'].partition('.')[0]
    token = 'vsbblock' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
    formal, abi, args, native = [], [], [], []
    setup = []
    before = ['global::UIKit.MainThread.VerifyAccess();']
    result = 'AnyView'
    data = 'items'
    prefix, suffix = 'let block = ', ''

    def pointer(name, value):
        abi.append('SwiftHandle ' + name)
        args.append(value)
        native.append('_ ' + name + ': UnsafeMutableRawPointer')

    def fields(kind, name):
        names = [name + str(i) for i in range(n)]
        formal.extend(kind + ' ' + field for field in names)
        return '[' + ', '.join(names) + ']'

    if owner == 'CommandsBuilder':
        builder = owner
        result = 'SceneConfiguration'
        formal.append('SceneConfiguration scene')
        pointer('raw', 'scene.Handle')
        slots = fields('CommandMenuSlot', 'menu')
        before += ['ArgumentNullException.ThrowIfNull(scene);',
                   'CommandMenuSlot[] slots = ' + slots + ';',
                   'foreach (var slot in slots) { ArgumentNullException.ThrowIfNull(slot); '
                   'ArgumentNullException.ThrowIfNull(slot.Title); ArgumentNullException.ThrowIfNull(slot.Content); }',
                   'using var titles = StringLabels.Pack(Array.ConvertAll(slots, static item => item.Title));',
                   'using var views = SwiftHandle.Pack(slots, static item => item.Content.Handle);']
        pointer('rawTitles', 'titles')
        pointer('rawViews', 'views')
        if method == 'WithOptionalCommand':
            formal.append('bool enabled')
            native.append('_ enabled: UInt8')
            abi.append('byte enabled')
            args.append('enabled ? (byte)1 : (byte)0')
        if method in ('WithFirstCommand', 'WithSecondCommand'):
            menu = 'SwiftUI.CommandMenu<SwiftUI.AnyView>'
            prefix = f'let block: SwiftUI._ConditionalContent<{menu}, {menu}> = '
        setup += ['let names = vsbBorrow(rawTitles, [String].self).value',
                  'let views = vsbUnpackArray(rawViews, SwiftUI.AnyView.self)',
                  'let items = views.indices.map { i in SwiftUI.CommandMenu(names[i]) { views[i] } }']
        finish = 'vsbBorrow(raw, VSBSceneConfiguration.self).value.appending { scene in scene.commands { return block } }'
    elif owner == 'TabContentBuilder':
        result = 'Tab'
        builder = owner + '<Never>'
        entries = fields('Tab', 'tab')
        before.append('using var packed = SwiftHandle.Pack<Tab>(' + entries + ', static tab => tab.Handle);')
        pointer('raw', 'packed')
        setup.append('let items = vsbUnpackArray(raw, SwiftUI.AnyTabContent<Never>.self)')
        finish = 'SwiftUI.AnyTabContent<Never>(block)'
    elif owner == 'ToolbarContentBuilder':
        builder = owner
        custom = method == 'WithCustomizableToolbar'
        formal.append('AnyView source')
        pointer('raw', 'source.Handle')
        setup.append('let source = vsbBorrow(raw, SwiftUI.AnyView.self).value')
        if custom:
            formal.append('string id')
        slots = fields('ToolbarSlot', 'item')
        before += ['ToolbarSlot[] slots = ' + slots + ';',
                   'using var places = SwiftHandle.Pack(slots, static s => s.Placement.Handle);',
                   'using var views = SwiftHandle.Pack(slots, static s => s.Content.Handle);']
        pointer('rawPlaces', 'places')
        pointer('rawViews', 'views')
        setup += ['let places = vsbUnpackArray(rawPlaces, SwiftUI.ToolbarItemPlacement.self)',
                  'let views = vsbUnpackArray(rawViews, SwiftUI.AnyView.self)']
        if custom:
            before += ['string[] ids = new string[slots.Length + 1];', 'ids[0] = id;',
                       'for (int i = 0; i < slots.Length; ++i) ids[i + 1] = slots[i].Id ?? throw new ArgumentException("Missing toolbar item id.");',
                       'using var keys = StringLabels.Pack(ids);']
            pointer('rawIDs', 'keys')
            setup += ['let ids = vsbBorrow(rawIDs, [String].self).value',
                      'guard Set(ids.dropFirst()).count == views.count, !ids.contains("") else { return nil }']
        identifier = 'id: ids[i + 1], ' if custom else ''
        setup.append('let items = views.indices.map { i in SwiftUI.ToolbarItem(' + identifier +
                     'placement: places[i]) { views[i] } }')
        finish = 'SwiftUI.AnyView(source.toolbar' + ('(id: ids[0])' if custom else '') + ' { block })'
    elif owner == 'SliderTickBuilder':
        builder = owner + '<Double>'
        formal += ['string label', 'double initialValue']
        before += ['if (!(initialValue >= 0 && initialValue <= 1)) throw new ArgumentOutOfRangeException(nameof(initialValue));',
                   'var bytes = Encoding.UTF8.GetBytes(label);']
        abi += ['[In] byte[] label, nint size, double initialValue']
        native += ['_ label: UnsafeRawPointer, _ size: Int, _ value: Double']
        args += ['bytes, bytes.Length, initialValue']
        if n:
            values = fields('double', 'tick')
            before += ['double[] ticks = ' + values + ';',
                       'foreach (double t in ticks) if (!(t >= 0 && t <= 1)) throw new ArgumentOutOfRangeException(nameof(ticks));']
            abi.append('[In] double[] ticks')
            args.append('ticks')
            native.append('_ raw: UnsafePointer<Double>')
            setup.append('let items = (0..<' + str(n) + ').map { SwiftUI.SliderTick<Double>(raw[$0]) }')
        finish = 'SwiftUI.AnyView(VSBBlockSlider(label: vsbString(label, size), ticks: block, value: value))'
    elif owner == 'TableRowBuilder':
        builder = owner + '<VSBBlockRow>'
        formal.append('string title')
        values = fields('string', 'value')
        before += ['var bytes = Encoding.UTF8.GetBytes(title);', 'using var rows = StringLabels.Pack(' + values + ');']
        pointer('raw', 'rows')
        abi.append('[In] byte[] title, nint size')
        native.append('_ title: UnsafeRawPointer, _ size: Int')
        args.append('bytes, bytes.Length')
        setup += ['let heading = vsbString(title, size)', 'let rows = vsbBorrow(raw, [String].self).value',
                  'let items = rows.indices.map { SwiftUI.TableRow(VSBBlockRow(id: $0, cells: [rows[$0]])) }']
        finish = ('SwiftUI.AnyView(SwiftUI.Table(of: VSBBlockRow.self) { '
                  'SwiftUI.TableColumn(heading) { Text($0.cells[0]) } } rows: { return block })')
    else:
        builder = owner + '<VSBBlockRow, VSBBlockOrder>'
        ordered = method == 'CreateSortableColumns'
        formal.append('string[][] rows')
        titles = fields('string', 'title')
        before += ['using var values = Rows(rows, ' + str(n) + ');', 'using var names = StringLabels.Pack(' + titles + ');']
        pointer('raw', 'values')
        pointer('titles', 'names')
        order = 'VSBBlockOrder' if ordered else 'Never'
        setup += ['let flat = vsbBorrow(raw, [String].self).value',
                  'let labels = vsbBorrow(titles, [String].self).value',
                  'let rows = stride(from: 0, to: flat.count, by: labels.count).map { offset in',
                  '    VSBBlockRow(id: offset, cells: Array(flat[offset..<(offset + labels.count)]))', '}',
                  f'typealias Col = SwiftUI.TableColumn<VSBBlockRow, {order}, SwiftUI.Text, SwiftUI.Text>']
        if ordered:
            setup.append(r'let items = labels.indices.map { i in Col(labels[i], value: \VSBBlockRow.cells[i]) }')
            finish = 'SwiftUI.AnyView(VSBSortedColumns(rows, block))'
        else:
            # Force the @_disfavoredOverload with a Never comparator by its
            # output type. Keep Sort distinct on the builder itself.
            output = 'Col' if n == 1 else 'SwiftUI.TupleTableColumnContent<VSBBlockRow, Never, (' + ', '.join(['Col'] * n) + ')>'
            prefix = 'let block: ' + output + ' = '
            setup.append('let items = labels.indices.map { i in Col(labels[i]) { Text($0.cells[i]) } }')
            finish = 'SwiftUI.AnyView(SwiftUI.Table(rows) { return block })'
    inputs = ', '.join(f'{data}[{i}]' for i in range(n))
    function = 'buildBlock'
    if method in COMMANDS:
        signature, _, _, inputs = COMMANDS[method]
        function = signature.partition('(')[0]
    setup += [prefix + 'SwiftUI.' + builder + '.' + function + '(' + inputs + ')' + suffix,
              'return vsbRetain(' + finish + ')']
    entry = dict(module='SwiftUI', id=row['id'], name=row['name'], resultBuilder=method,
                 managed='SwiftBindings.SwiftUI.ResultBuilders.' + method, status='swift-wrapper',
                 imports={'call': dict(method=token, entryPoint='@' + token + '@')})
    emitter.report.append(entry)
    floor = row['introduced'] if row['status'] == 'introduced-later' else None
    emitter.wrappers[len(emitter.swift)] = token, entry, floor
    emitter.swift.append(f'@MainActor public func {token}({", ".join(native)}) -> UnsafeMutableRawPointer? {{\n    '
                         + '\n    '.join(setup) + '\n}')
    before.append(f'var retained = {token}({", ".join(args)});')
    if method == 'WithCustomizableToolbar':
        before.append('if (retained == 0) throw new ArgumentException("Use nonempty toolbar IDs and unique item IDs.");')
    code = '\n        '.join(before)
    emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{token}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {token}({", ".join(abi)});
    /*available:{token}*/public static {result} {method}({", ".join(formal)}) {{
        /*guard:{token}*/{code}
        return new {result}(retained);
    }}''')


def append(emitter, rows):
    selected = {}
    for row in rows:
        if row['status'] not in ('available', 'introduced-later') or row['kind'] != 'type.method':
            continue
        recipe = plan(row['name'], row['declaration'], row['parameters'])
        if recipe:
            if recipe in selected:
                raise ValueError('Ambiguous SwiftUI result builder ' + row['id'])
            selected[recipe] = row
    since = selected['CreateSlider', 0]['introduced']
    emitter.swift.append(SUPPORT.replace('@tick@', since))
    emitter.managed.append(MANAGED)
    for (method, arity), row in sorted(selected.items()):
        emit(emitter, row, method, arity)
    emitter.managed.append('} }')


def audit(functions, linked, rows):
    found = {}
    for row in rows:
        if 'resultBuilder' not in row:
            continue
        entry = row['imports']['call']['entryPoint']
        target = '$s' + row['id'].removeprefix('s:')
        calls = re.findall(r' = function_ref @(\$s7SwiftUI\d+\w*BuilderV\d+build(?:Block|Expression|Either|If)\S*) : ', functions.get(entry, ''))
        if entry not in linked or calls != [target]:
            raise ValueError(f'Incorrect {row["name"]} dispatch {entry}: {calls} instead of {target}')
        found['SwiftUI:' + row['id']] = dict(resultBuilderCall=dict(entryPoint=entry, method=target))
    return found


def verify(records, declarations):
    for key, row in records.items():
        if 'resultBuilder' not in row and not row['managed'].startswith('SwiftBindings.SwiftUI.ResultBuilders.'):
            continue
        source = declarations[key]
        recipe = plan(row['name'], source['declaration'], source['parameters'])
        if (not recipe or recipe[0] != row.get('resultBuilder') or
                row['managed'] != 'SwiftBindings.SwiftUI.ResultBuilders.' + recipe[0] or
                source.get('resultBuilderCall') != dict(entryPoint=row['imports']['call']['entryPoint'],
                                                       method='$s' + key.removeprefix('SwiftUI:s:'))):
            raise ValueError('Incorrect SwiftUI result builder specialization ' + key)
