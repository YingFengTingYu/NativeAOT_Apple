"""Typed SwiftUI TableColumn constructors with checked Foundation sort key paths."""
import hashlib
import re

TYPES = {'Bool': 'bool', 'Int': 'nint', 'UInt': 'nuint', 'Int8': 'sbyte', 'UInt8': 'byte',
         'Int16': 'short', 'UInt16': 'ushort', 'Int32': 'int', 'UInt32': 'uint',
         'Int64': 'long', 'UInt64': 'ulong', 'Float': 'float', 'Double': 'double',
         'Date': 'DateTimeOffset', 'UUID': 'Guid'}
TITLE = {'S': 'string', 'Text': 'Text', 'LocalizedStringKey': 'LocalizedStringKey',
         'LocalizedStringResource': 'LocalizedStringResource'}


def accessors():
    return '\n    '.join(f'@objc dynamic var cell{typ}: {typ} {{ cell as! {typ} }}' for typ in TYPES)


def plan(name, text, params):
    if (name != 'TableColumn.init(_:value:content:)' or len(params) != 3 or params[0] not in TITLE
            or params[2] != '(RowValue) -> Content' or '@ContentBuilder content: @escaping ' not in text):
        return
    match = re.fullmatch(r'KeyPath<RowValue, (\w+)(\??)>', params[1])
    if not match or match[1] not in TYPES or ('S : StringProtocol' in text) != (params[0] == 'S'):
        return
    typ, optional = match.groups()
    method = 'Create' + ('Nullable' if optional else '') + typ + 'Table'
    spec = dict(RowValue='VSBTableRow', Sort='SortDescriptor<VSBTableRow>', Label='Text', Content='AnyView')
    if params[0] == 'S':
        spec['S'] = 'String'
    return method, spec, params[0], typ, bool(optional)


def codecs(typ):
    culture = 'global::System.Globalization.CultureInfo.InvariantCulture'
    if typ == 'Bool':
        return 'value ? "true" : "false"', 'Bool($0)'
    if typ == 'UUID':
        return 'value.ToString("D")', 'UUID(uuidString: $0)'
    if typ == 'Date':
        return (f'(value - DateTimeOffset.UnixEpoch).TotalSeconds.ToString("R", {culture})',
                'Double($0).map { Date(timeIntervalSince1970: $0) }')
    if typ in ('Float', 'Double'):
        return (f'{TYPES[typ]}.IsFinite(value) ? value.ToString("R", {culture}) '
                ' : throw new ArgumentOutOfRangeException(nameof(rows))', f'{typ}($0)')
    return f'value.ToString({culture})', f'{typ}($0)'


def heading_parts(title):
    if title == 'S':
        abi, arg = '[In] byte[] title, nint size', 'label, label.Length'
        raw = '_ raw: UnsafeRawPointer, _ size: Int'
        heading = 'vsbString(raw, size)'
        prepare = 'var label = Encoding.UTF8.GetBytes(title);'
    else:
        abi, arg, raw = 'SwiftHandle title', 'title.Handle', '_ raw: UnsafeMutableRawPointer'
        module = 'Foundation' if title == 'LocalizedStringResource' else 'SwiftUI'
        heading = f'vsbBorrow(raw, {module}.{title}.self).value'
        prepare = 'ArgumentNullException.ThrowIfNull(title);'
    return abi, arg, raw, heading, prepare


def append(emitter, rows):
    append_extra(emitter, rows)
    seen = set()
    for row in rows:
        if row['status'] not in ('available', 'introduced-later') or row['kind'] != 'init':
            continue
        recipe = plan(row['name'], row['declaration'], row['parameters'])
        if not recipe:
            continue
        method, spec, title, typ, nullable = recipe
        if (method, title) in seen:
            raise ValueError('Ambiguous TableColumn overload: ' + row['id'])
        seen.add((method, title))
        sym = 'vsbcolumn' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
        cs = TYPES[typ] + ('?' if nullable else '')
        path = '\\VSBTableRow.' + ('present?.' if nullable else '') + 'cell' + typ
        encode, decode = codecs(typ)
        fmt = ('item => item is { } value ? (' + encode + ') : null' if nullable else 'value => ' + encode)
        abi, arg, raw, heading, prepare = heading_parts(title)
        floor = row['introduced'] if row['status'] == 'introduced-later' else None
        entry = dict(module='SwiftUI', id=row['id'], name=row['name'], contentBuilder=True,
                     builderSpecialization=spec, managed='SwiftBindings.SwiftUI.ViewFactory.' + method,
                     status='swift-wrapper', imports={'call': dict(method=sym, entryPoint='@' + sym + '@')})
        emitter.report.append(entry)
        emitter.wrappers[len(emitter.swift)] = (sym, entry, floor)
        emitter.swift.append(f'''@MainActor public func {sym}({raw}, _ bytes: UnsafeRawPointer, _ sizeRows: Int,
        _ context: UnsafeMutableRawPointer, _ descending: UInt8) -> UnsafeMutableRawPointer? {{
    guard let rows = vsbTableRows(bytes, sizeRows, nullable: {str(nullable).lower()}, decode: {{ {decode} }}) else {{ return nil }}
    let factory = vsbBorrow(context, VSBPresentationFactory.self).value
    let column = VSBColumn({heading}, value: {path}) {{ row in factory.build(String(row.id)) }}
    let order = VSBTableOrder({path}, order: descending == 0 ? .forward : .reverse)
    return vsbRetain(SwiftUI.AnyView(VSBTypedTable(rows, column, order)))
}}''')
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{sym}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {sym}({abi}, [In] byte[] bytes, nint length, SwiftHandle content, byte descending);
    /*available:{sym}*/public static AnyView {method}({TITLE[title]} title, TableRow<{cs}>[] rows,
        Func<TableRow<{cs}>, View> content, bool descending = false)
    {{
        /*guard:{sym}*/global::UIKit.MainThread.VerifyAccess();
        {prepare}
        var snapshot = new TableSnapshot<{cs}>(rows, static {fmt});
        using var builder = snapshot.Retain(content);
        var result = {sym}({arg}, snapshot.Bytes, snapshot.Bytes.Length, builder, descending ? (byte)1 : (byte)0);
        return result == 0 ? throw new ArgumentException("Invalid SwiftUI table data.", nameof(rows)) : new AnyView(result);
    }}''')


# Different Sort specializations have identical display signatures. Keep the
# constraint on Sort in the plan and check each compiled overload by its USR.
KEYS = 'KeyPathComparator<VSBTableRow>'
ORDER = 'SortDescriptor<VSBTableRow>'
CELL = '(RowValue) -> Content'
STRING = 'KeyPath<RowValue, String>'
MAYBE = 'KeyPath<RowValue, String?>'
STANDARD = 'String.StandardComparator'
GENERIC = 'KeyPath<RowValue, V>'


def sort_matches(row, spec):
    # Verify the associated Sort type independently of the USR used to
    # choose an overload, even when both declarations print identically.
    if row['name'] == 'TableColumn.init(_:sortUsing:content:)':
        return (row.get('tableSort') == [('conformance', 's:10Foundation14SortComparatorP')]
                and spec.get('Sort') == ORDER)
    precise = {'Never': 's:s5NeverO', KEYS: 's:10Foundation17KeyPathComparatorV',
               ORDER: 's:10Foundation14SortDescriptorV'}.get(spec.get('Sort'))
    return bool(precise and row.get('tableSort') == [('sameType', precise)])


def extra_plan(name, text, params, symbol):
    if (not name.startswith('TableColumn.init(') or not params or params[0] not in TITLE
            or ('S : StringProtocol' in text) != (params[0] == 'S')
            or not symbol.startswith('s:7SwiftUI11TableColumnV')):
        return
    args = tuple(params[1:])
    owner = symbol.removeprefix('s:7SwiftUI11TableColumnV').partition('rlE')[0]
    body = args[-1:] == (CELL,)
    if body and '@ContentBuilder content: @escaping ' not in text:
        return
    if not body and 'Content == Text' not in text:
        return
    if args == (CELL,) and name.endswith('(_:content:)'):
        label, sort = 'Row', 'Never'
    elif args == ('Sort', CELL) and name.endswith('(_:sortUsing:content:)'):
        label, sort = 'Ordered', ORDER
    elif args == (STRING,) and name.endswith('(_:value:)'):
        label, sort = 'UnsortedText', 'Never'
    elif args == (STRING, STANDARD) and name.endswith('(_:value:comparator:)'):
        if '17KeyPathComparator' in owner:
            label, sort = 'ComparedText', KEYS
        elif '14SortDescriptor' in owner:
            label, sort = 'SortedText', ORDER
        else:
            return
    elif args in ((MAYBE, STANDARD, CELL), (STRING, STANDARD, CELL)) and name.endswith('(_:value:comparator:content:)'):
        label, sort = ('NullableString' if args[0] == MAYBE else 'String'), ORDER
    elif args == (GENERIC, CELL) and name.endswith('(_:value:content:)') and 'V : Comparable' in text:
        label, sort = 'ComparableInt', KEYS
    elif (args == (GENERIC, 'C', CELL) and name.endswith('(_:value:comparator:content:)')
          and 'C : SortComparator' in text and 'V == C.Compared' in text):
        label, sort = 'ComparedInt', KEYS
    else:
        return
    row = 'Int' if GENERIC in args else ('String?' if MAYBE in args else 'String')
    spec = dict(RowValue='VSBTableRow', Sort=sort, Label='Text', Content='AnyView' if body else 'Text')
    if params[0] == 'S':
        spec['S'] = 'String'
    if GENERIC in args:
        spec['V'] = row
    if 'C' in args:
        spec['C'] = 'ComparableComparator<Int>'
    return 'Create' + label + 'Table', spec, params[0], row, body


def append_extra(emitter, rows):
    seen = set()
    for row in rows:
        if row['status'] not in ('available', 'introduced-later') or row['kind'] != 'init':
            continue
        recipe = extra_plan(row['name'], row['declaration'], row['parameters'], row['id'])
        if not recipe:
            continue
        method, spec, title, typ, body = recipe
        if (method, title) in seen:
            raise ValueError('Duplicate TableColumn overload: ' + row['id'])
        seen.add((method, title))
        sym = 'vsbcolumn' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
        order = spec['Sort']
        optional = typ == 'String?'
        if typ == 'Int':
            cs, (fmt, decode) = 'nint', codecs(typ)
        else:
            cs, decode = ('string?' if optional else 'string'), '$0'
            fmt = 'value' if optional else 'value ?? throw new ArgumentNullException(nameof(rows))'
        path = '\\VSBTableRow.' + ('present?.' if optional else '') + 'cell' + typ.rstrip('?')
        abi, arg, raw, heading, prepare = heading_parts(title)
        column = f"SwiftUI.TableColumn<VSBTableRow, {order}, SwiftUI.{spec['Content']}, SwiftUI.Text>"
        arguments = [heading]
        if STANDARD in row['parameters']:
            compare = ', comparator: String.StandardComparator.localizedStandard'
        elif 'C' in row['parameters']:
            compare = ', comparator: Foundation.ComparableComparator<Int>(order: .forward)'
        else:
            compare = ''
        ordered = order != 'Never'
        if ordered:
            initial = f'let initial = {order}({path}{compare}, order: descending == 0 ? .forward : .reverse)'
            view = 'VSBOrderedTable(rows: rows, column: column, order: [initial])'
        else:
            initial = ''
            view = 'SwiftUI.Table(rows) { column }'
        if 'Sort' in row['parameters']:
            arguments.append('sortUsing: initial')
        elif any(t.startswith('KeyPath<') for t in row['parameters']):
            arguments.append('value: ' + path + compare)
        make = column + '(' + ', '.join(arguments) + ')'
        factory = ''
        inputs, signature, formal, call, retain = '', '', '', '', ''
        if body:
            factory = 'let factory = vsbBorrow(context, VSBPresentationFactory.self).value'
            make += ' { row in factory.build(String(row.id)) }'
            inputs, signature = ', _ context: UnsafeMutableRawPointer', ', SwiftHandle content'
            formal, call = f', Func<TableRow<{cs}>, View> content', ', builder'
            retain = 'using var builder = snapshot.Retain(content);'
        if ordered:
            inputs += ', _ descending: UInt8'
            signature += ', byte descending'
            formal += ', bool descending = false'
            call += ', descending ? (byte)1 : (byte)0'
        floor = row['introduced'] if row['status'] == 'introduced-later' else None
        entry = dict(module='SwiftUI', id=row['id'], name=row['name'], contentBuilder=True,
                     builderSpecialization=spec, managed='SwiftBindings.SwiftUI.ViewFactory.' + method,
                     status='swift-wrapper', imports={'call': dict(method=sym, entryPoint='@' + sym + '@')})
        emitter.report.append(entry)
        emitter.wrappers[len(emitter.swift)] = (sym, entry, floor)
        emitter.swift.append(f'''@MainActor public func {sym}({raw}, _ bytes: UnsafeRawPointer, _ sizeRows: Int{inputs}) -> UnsafeMutableRawPointer? {{
    guard let rows = vsbTableRows(bytes, sizeRows, nullable: {str(optional).lower()}, decode: {{ {decode} }}) else {{ return nil }}
    {factory}
    {initial}
    let column = {make}
    return vsbRetain(SwiftUI.AnyView({view}))
}}''')
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{sym}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {sym}({abi}, [In] byte[] bytes, nint length{signature});
    /*available:{sym}*/public static AnyView {method}({TITLE[title]} title, TableRow<{cs}>[] rows{formal})
    {{
        /*guard:{sym}*/global::UIKit.MainThread.VerifyAccess();
        {prepare}
        var snapshot = new TableSnapshot<{cs}>(rows, static value => {fmt});
        {retain}
        var result = {sym}({arg}, snapshot.Bytes, snapshot.Bytes.Length{call});
        return result == 0 ? throw new ArgumentException("Invalid SwiftUI table data.", nameof(rows)) : new AnyView(result);
    }}''')
