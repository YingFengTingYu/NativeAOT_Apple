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


def append(emitter, rows):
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
