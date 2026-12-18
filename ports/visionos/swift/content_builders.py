"""Specialize SwiftUI's generic @ContentBuilder view constructors using AnyView."""
import hashlib
import re

import tab_builders


VALUE_VIEWS = {'Button', 'Label', 'ProgressView', 'ContentUnavailableView', 'ShareLink', 'Link', 'LabeledContent'}


# Match the labels as well as their types. Swift has overloads where the
# same owner constructs content with a different result builder.
LAYOUT_ARGUMENTS = {
    'HStack': {'alignment': 'VerticalAlignment', 'spacing': 'CGFloat?'},
    'LazyHStack': {'alignment': 'VerticalAlignment', 'spacing': 'CGFloat?', 'pinnedViews': 'PinnedScrollableViews'},
    'LazyVStack': {'alignment': 'HorizontalAlignment', 'spacing': 'CGFloat?', 'pinnedViews': 'PinnedScrollableViews'},
    'Grid': {'alignment': 'Alignment', 'horizontalSpacing': 'CGFloat?', 'verticalSpacing': 'CGFloat?'},
    'GridRow': {'alignment': 'VerticalAlignment?'},
    'LazyHGrid': {'rows': '[GridItem]', 'alignment': 'VerticalAlignment', 'spacing': 'CGFloat?',
                  'pinnedViews': 'PinnedScrollableViews'},
    'LazyVGrid': {'columns': '[GridItem]', 'alignment': 'HorizontalAlignment', 'spacing': 'CGFloat?',
                  'pinnedViews': 'PinnedScrollableViews'},
    'ZStack': {'alignment': 'Alignment', 'spacing': 'CGFloat?'},
    'ViewThatFits': {'in': 'Axis.Set'},
}


def document_button(labels, parameters, text):
    if labels == ['_', 'for', 'contentType', 'prepareDocument']:
        if len(parameters) != 4 or parameters[1:] != ['D.Type', 'UTType?', '() async throws -> D?']:
            return None
        title = parameters[0]
        titles = {'LocalizedStringResource': '_ title: LocalizedStringResource',
                  'LocalizedStringKey': '_ title: LocalizedStringKey',
                  'some StringProtocol': '_ title: some StringProtocol', 'Text?': '_ label: Text? = nil'}
        tail = (', for documentType: D.Type = D.self, contentType: UTType? = nil, '
                'prepareDocument: @escaping () async throws -> D? = { nil }) where D : ReferenceFileDocument')
        if (title not in titles or text.strip().removeprefix('@export(implementation) ') !=
                'nonisolated init<D>(' + titles[title] + tail):
            return None
        return 'NewDocumentButton', list(zip(labels, ['String' if title == 'some StringProtocol' else title,
                                                      'ReferenceDataDocument', 'UTType?', 'DocumentDataProvider']))
    if len(parameters) < 2 or labels[:2] != ['_', 'contentType']:
        return None
    title, content, *rest = parameters
    if title not in ('LocalizedStringResource', 'LocalizedStringKey', 'Text?', 'some StringProtocol'):
        return None
    types = ['String' if title == 'some StringProtocol' else title, content]
    if rest and rest[0] == 'DocumentCreationSource' and labels[2] == 'source':
        types.append(rest.pop(0))
    if rest:
        if (rest != ['() async throws -> URL?'] or content != 'UTType' or
                labels[-1] not in ('prepareDocumentURL', '_') or '@escaping () async throws -> URL?' not in text):
            return None
        types.append('DocumentUrlProvider')
    elif content != 'UTType?' or 'async' in text:
        return None
    return 'NewDocumentButton', list(zip(labels, types))


def shape(row, owners):
    owner, _, member = row['name'].partition('.')
    if (owner not in owners or row['kind'] != 'init' or not member.startswith('init(')
            or row['status'] not in ('available', 'introduced-later')):
        return None
    text = row['declaration']
    if owner == 'NewDocumentButton':
        labels = member[5:-1].split(':')[:-1]
        if len(labels) != len(row['parameters']):
            return None
        return document_button(labels, row['parameters'], text)
    binding = any(p in ('Binding<Bool>', 'Binding<Date>', 'Binding<String>', 'Binding<SelectionValue>') for p in row['parameters'])
    if ('@ContentBuilder ' not in text and not binding and owner not in VALUE_VIEWS and owner != 'Toggle') or re.search(r'\b(?:throws|async|rethrows|inout)\b', text):
        return None
    labels = member[5:-1].split(':')[:-1]
    if len(labels) != len(row['parameters']):
        return None
    layout = LAYOUT_ARGUMENTS.get(owner)
    if layout:
        required = list(layout)
        if owner == 'ZStack' and 'spacing' not in labels:
            required.remove('spacing')
        if (labels != [*required, 'content'] or row['parameters'][:-1] != [layout[k] for k in required]
                or row['parameters'][-1] != ('() -> V' if owner == 'ZStack' and 'spacing' in labels else '() -> Content')):
            return None
    multi = owner in ('Picker', 'Toggle') and 'sources' in labels
    if multi:
        start = labels.index('sources')
        key, value = ('selection', 'SelectionValue') if owner == 'Picker' else ('isOn', 'Bool')
        path = f'KeyPath<C.Element, Binding<{value}>>'
        constraints = text.partition(' where ')[2].split(', ')
        if (labels[start:start+2] != ['sources', key] or row['parameters'][start:start+2] != ['C', path]
                or f'sources: C, {key}: {path}' not in text or 'C : RandomAccessCollection' not in constraints
                or any(c not in ('C : RandomAccessCollection', 'S : StringProtocol',
                                 f'C.Element == Binding<{value}>') for c in constraints)):
            return None
    kinds = []
    for label, typ in zip(labels, row['parameters']):
        if layout and label in layout:
            kinds.append(typ)
        elif typ in ('() -> Void', '@MainActor () -> Void') and label in ('action', 'primaryAction'):
            kinds.append('action')
        elif typ in ('Binding<Bool>', 'Binding<String>') and label in ('isOn', 'isExpanded', 'text'):
            kinds.append(typ)
        elif owner == 'DatePicker' and (label, typ) in (
                ('selection', 'Binding<Date>'), ('displayedComponents', 'DatePicker<Label>.Components'),
                ('in', 'ClosedRange<Date>'), ('in', 'PartialRangeFrom<Date>'), ('in', 'PartialRangeThrough<Date>')):
            kinds.append(typ)
        elif typ == 'Binding<SelectionValue>' and owner == 'Picker' and label == 'selection':
            kinds.append(typ)
        elif multi and label in ('sources', key):
            kinds.append('PickerSources' if label == 'sources' else 'PickerKeyPath')
        elif owner in ('Picker', 'Toggle', 'Button', 'Menu', 'ControlGroup', 'Label') and label == 'image' and typ == 'ImageResource':
            kinds.append(typ)
        elif owner == 'Button' and label == 'role' and typ in ('ButtonRole', 'ButtonRole?'):
            kinds.append(typ)
        elif owner == 'ShareLink' and (typ, label) in (('Text?', 'subject'), ('Text?', 'message'), ('Text', '_')):
            kinds.append(typ)
        elif owner == 'ContentUnavailableView' and label == 'description' and typ == 'Text?':
            kinds.append(typ)
        elif owner == 'ProgressView' and (typ, label) in (('V?', 'value'), ('V', 'total')) and re.search(
                r'\bV : BinaryFloatingPoint\b', text):
            kinds.append('Double?' if typ == 'V?' else 'Double')
        elif owner == 'ProgressView' and (typ, label) in (('ClosedRange<Date>', 'timerInterval'), ('Bool', 'countsDown')):
            kinds.append(typ)
        elif binding and (typ, label) in (('Text?', 'prompt'), ('Axis', 'axis')):
            kinds.append(typ)
        elif re.fullmatch(r'\(\) -> (?:\w+|some View)', typ) and re.search(
                r'@ContentBuilder\s+' + re.escape(label) + r':\s*(?:@escaping\s+)?' + re.escape(typ) + r'\b', text):
            kinds.append('view')
        elif typ == 'S' and re.search(r'\bS : StringProtocol\b', text):
            kinds.append('String')
        elif typ in ('String', 'LocalizedStringKey', 'LocalizedStringResource', 'URL'):
            kinds.append(typ)
        else:
            return None
    bindings = sum(k.startswith('Binding<') for k in kinds)
    if multi or bindings == 1 or (not bindings and ('view' in kinds or owner in VALUE_VIEWS)):
        return owner, list(zip(labels, kinds))
    return None


def append(emitter, rows, owners, *, selection=False):
    existing = {r['id'] for r in emitter.report if r['module'] == 'SwiftUI' and
                r['status'] in ('swift-wrapper', 'swift-async', 'adapter', 'direct')}
    names = set()
    tabs = 'Tab' in owners
    if tabs:
        tab_builders.handles(emitter)
    emitter.managed.append('namespace SwiftBindings.SwiftUI { public static class ViewFactory {')
    if selection:
        import selection_fields
        selection_fields.views(emitter, rows)
    for row in rows:
        tab = None
        if tabs and row['kind'] == 'init' and row['status'] in ('available', 'introduced-later'):
            tab = tab_builders.plan(row['name'], row['declaration'], row['parameters'])
        plan = ('Tab', tab[0]) if tab else shape(row, owners)
        if plan is None or row['id'] in existing:
            continue
        owner, parameters = plan
        existing.add(row['id'])
        symbol = 'vsbbuilder' + hashlib.sha256(row['id'].encode()).hexdigest()[:16]
        result = tab_builders.FAMILIES[tab[1]['Value']] if tab else 'AnyView'
        method = 'Create' + (result if tab else owner)
        data_document = ('for', 'ReferenceDataDocument') in parameters
        if data_document:
            method = 'CreateNewDataDocumentButton'
        state = None
        formals, abi, native, steps, args, setup, inputs = [], [], [], [], [], [], []
        for index, (label, kind) in enumerate(parameters):
            var = 'title' if label == '_' else label
            if kind == 'PickerKeyPath':
                inputs.append(label + r': \.self')
                continue
            if kind == 'ReferenceDataDocument':
                inputs.append('for: VSBReferenceDataDocument.self')
                continue
            if kind == 'DocumentDataProvider':
                var = 'prepareDocument'
            elif kind == 'DocumentUrlProvider':
                var = 'prepareDocumentUrl'
            elif kind in ('UTType', 'UTType?'):
                var = 'contentType'
            raw, local = f'raw{index}', f'item{index}'
            prefix = '' if label == '_' else label + ': '
            if kind == 'DatePicker<Label>.Components':
                formals.append('DatePickerParts displayedComponents')
                steps.append('if (displayedComponents == 0 || (displayedComponents & ~DatePickerParts.All) != 0) '
                             'throw new ArgumentOutOfRangeException(nameof(displayedComponents));')
                abi.append('byte components')
                args.append('(byte)displayedComponents')
                native.append('_ components: UInt8')
                inputs.append(prefix + 'vsbDateParts(components)')
                continue
            if kind in ('PartialRangeFrom<Date>', 'PartialRangeThrough<Date>'):
                lower = kind == 'PartialRangeFrom<Date>'
                method += 'From' if lower else 'Through'
                bound = 'start' if lower else 'end'
                formals.append('DateTimeOffset ' + bound)
                abi.append('double bound')
                args.append(f'({bound} - DateTimeOffset.UnixEpoch).TotalSeconds')
                native.append('_ bound: Double')
                value = 'Foundation.Date(timeIntervalSince1970: bound)'
                inputs.append(prefix + (value + '...' if lower else '...' + value))
                continue
            if kind == 'ClosedRange<Date>':
                formals.extend(['DateTimeOffset start', 'DateTimeOffset end'])
                steps.append('if (end < start) throw new ArgumentOutOfRangeException(nameof(end));')
                abi.extend(['double start', 'double end'])
                args.extend(['(start - DateTimeOffset.UnixEpoch).TotalSeconds', '(end - DateTimeOffset.UnixEpoch).TotalSeconds'])
                native.extend(['_ start: Double', '_ end: Double'])
                setup.append(f'let {local} = Foundation.Date(timeIntervalSince1970: start)...Foundation.Date(timeIntervalSince1970: end)')
                inputs.append(prefix + local)
                continue
            if kind == 'CGFloat?':
                formals.append(f'double? {var}')
                abi.extend([f'byte has{index}', f'double {raw}'])
                args.extend([f'{var}.HasValue ? (byte)1 : (byte)0', f'{var}.GetValueOrDefault()'])
                native.extend([f'_ has{index}: UInt8', f'_ {raw}: Double'])
                setup.append(f'let {local}: CGFloat? = has{index} != 0 ? CGFloat({raw}) : nil')
                inputs.append(prefix + local)
                continue
            if kind == 'Axis.Set':
                var = 'axes'
            if kind in ('Double?', 'Double', 'Bool'):
                if kind == 'Bool':
                    formals.append(f'bool {var}')
                    abi.append(f'byte {raw}')
                    args.append(f'{var} ? (byte)1 : (byte)0')
                    native.append(f'_ {raw}: UInt8')
                    inputs.append(prefix + raw + ' != 0')
                else:
                    if kind == 'Double?':
                        formals.append(f'double? {var}')
                        abi.append(f'byte has{index}')
                        args.append(f'{var}.HasValue ? (byte)1 : (byte)0')
                        native.append(f'_ has{index}: UInt8')
                        setup.append(f'let {local}: Double? = has{index} != 0 ? {raw} : nil')
                    else:
                        formals.append(f'double {var}')
                    abi.append(f'double {raw}')
                    args.append(var + ('.GetValueOrDefault()' if kind == 'Double?' else ''))
                    native.append(f'_ {raw}: Double')
                    inputs.append(prefix + (local if kind == 'Double?' else raw))
                continue
            if not kind.endswith('?'):
                steps.append(f'ArgumentNullException.ThrowIfNull({var});')
            if kind in ('String', 'ImageResource'):
                formals.append(f'string {var}')
                native.extend([f'_ {raw}: UnsafeRawPointer?', f'_ n{index}: Int'])
                abi.extend([f'[In] byte[] {raw}', f'nint n{index}'])
                steps.append(f'var {local} = Encoding.UTF8.GetBytes({var});')
                args.extend([local, local + '.Length'])
                setup.append(f'let {local} = vsbString({raw}, n{index})')
                if kind == 'ImageResource':
                    inputs.append(prefix + f'DeveloperToolsSupport.ImageResource(name: {local}, bundle: .main)')
                else:
                    inputs.append(prefix + local)
                if label != '_' and not (tab and label == 'value'):
                    method += 'With' + var[0].upper() + var[1:]
                    if kind == 'ImageResource' and owner != 'Picker':
                        method += 'Resource'
                continue
            optional = '?' if kind.endswith('?') else ''
            native.append(f'_ {raw}: UnsafeMutableRawPointer{optional}')
            if kind == 'URL':
                formals.append(f'SwiftFoundationUrl {var}')
                abi.append(f'global::Foundation.ObjCHandle {raw}')
                args.append(f'global::Foundation.SwiftFoundation.Borrow({var})')
                setup.append(f'let {local} = Unmanaged<Foundation.NSURL>.fromOpaque({raw}).takeUnretainedValue() as Foundation.URL')
                inputs.append(prefix + local)
                continue
            abi.append(f'SwiftHandle {raw}')
            # VSBBoundContent reconstructs the control on each state update.
            # Copy values and retain callbacks before leaving the P/Invoke frame.
            if kind == '[GridItem]':
                formals.append(f'GridItem[] {var}')
                steps.append(f'using var {local} = SwiftHandle.Pack({var}, static item => item.Handle);')
                args.append(local)
                setup.append(f'let {local} = vsbUnpackArray({raw}, SwiftUI.GridItem.self)')
                inputs.append(prefix + local)
                continue
            if kind in ('Axis.Set', 'Alignment', 'VerticalAlignment', 'HorizontalAlignment', 'PinnedScrollableViews'):
                formals.append(f"{kind.replace('.', '')} {var}")
                args.append(f'{var}.Handle')
                setup.append(f'let {local} = vsbBorrow({raw}, SwiftUI.{kind}.self).value')
                inputs.append(prefix + local)
                continue
            if kind == 'PickerSources':
                value = 'String' if owner == 'Picker' else 'Bool'
                formals.append(f'{value}Binding[] sources')
                steps.append('if (sources.Length == 0) throw new ArgumentException("Expected at least one selection.", nameof(sources));')
                steps.append(f'using var {local} = SwiftHandle.Pack(sources, static s => s.Handle);')
                args.append(local)
                setup.append(f'let {local} = VSBSelectionStates(vsbUnpackArray({raw}, VSB{value}State.self))')
                state = local
                inputs.append('sources: bindings')
                continue
            if kind.startswith('Binding<'):
                value = {'Binding<Bool>': 'Bool', 'Binding<Date>': 'Date'}.get(kind, 'String')
                formals.append(f'{value}Binding {var}')
                args.append(f'{var}.Handle')
                setup.append(f'let {local} = vsbBorrow({raw}, VSB{value}State.self).value')
                state = local
                inputs.append(prefix + 'binding')
                continue
            if kind == 'DocumentDataProvider':
                formals.append(f'DocumentDataProvider {var}')
                args.append(f'{var}.Handle')
                setup.append(f'let {local} = vsbBorrow({raw}, VSBDocumentDataProvider.self).value')
                inputs.append(prefix + '{ try await ' + local + '.document() }')
                continue
            if kind == 'DocumentUrlProvider':
                formals.append(f'DocumentUrlProvider {var}')
                args.append(f'{var}.Handle')
                setup.append(f'let {local} = vsbBorrow({raw}, VSBDocumentURLProvider.self).value')
                inputs.append(prefix + '{ try await ' + local + '.prepare() }')
                continue
            if kind in ('UTType', 'UTType?', 'DocumentCreationSource'):
                native_type = 'UniformTypeIdentifiers.UTType' if kind.startswith('UTType') else 'SwiftUI.DocumentCreationSource'
                managed_type = 'global::SwiftBindings.UniformTypeIdentifiers.UTType' if kind.startswith('UTType') else kind
                formals.append(f'{managed_type}{optional} {var}')
                if optional:
                    args.append(f'{var}?.Handle ?? SwiftHandle.Nil')
                    setup.append(f'let {local} = {raw}.map {{ vsbBorrow($0, {native_type}.self).value }}')
                else:
                    args.append(f'{var}.Handle')
                    setup.append(f'let {local} = vsbBorrow({raw}, {native_type}.self).value')
                inputs.append(prefix + local)
                continue
            if optional:
                formals.append(f'{kind} {var}')
                args.append(f'{var}?.Handle ?? SwiftHandle.Nil')
                setup.append(f'let {local} = {raw}.map {{ vsbBorrow($0, SwiftUI.{kind[:-1]}.self).value }}')
                inputs.append(prefix + local)
                continue
            if kind in ('LocalizedStringKey', 'LocalizedStringResource', 'Axis', 'Text', 'ButtonRole'):
                if kind.startswith('Localized'):
                    method += 'Localized' if kind == 'LocalizedStringKey' else 'Resource'
                formals.append(f'{kind} {var}')
                args.append(f'{var}.Handle')
                module = 'Foundation' if kind == 'LocalizedStringResource' else 'SwiftUI'
                setup.append(f'let {local} = vsbBorrow({raw}, {module}.{kind}.self).value')
                inputs.append(prefix + local)
                continue
            callback, bridge, call = (('Func<View>', 'PresentationFactory', 'build') if kind == 'view'
                                      else ('Action', 'ViewAction', 'perform'))
            formals.append(f'{callback} {var}')
            steps.append(f'using var {local} = {bridge}.Retain({var});')
            args.append(local + '!')
            setup.append(f'let {local} = vsbBorrow({raw}, VSB{bridge}.self).value')
            inputs.append(prefix + '{ ' + local + '.' + call + '() }')
            if label in ('header', 'footer', 'primaryAction'):
                method += 'With' + label[0].upper() + label[1:]
        signature = (method, tuple(t.split()[0] for t in formals))
        if signature in names:
            raise ValueError('Ambiguous view factory signature: ' + str(signature))
        names.add(signature)
        entry = dict(module='SwiftUI', id=row['id'], name=row['name'], contentBuilder=True,
                     managed='SwiftBindings.SwiftUI.ViewFactory.' + method, status='swift-wrapper',
                     imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')})
        if data_document:
            entry['builderSpecialization'] = {'D': 'VSBReferenceDataDocument'}
        if tab:
            entry['builderSpecialization'] = tab[1]
        if 'Binding<SelectionValue>' in row['parameters']:
            entry['builderSpecialization'] = {'SelectionValue': 'String'}
        multiple = ('sources', 'PickerSources') in parameters
        if multiple:
            entry['builderSpecialization'] = ({'C': '[Binding<String>]', 'SelectionValue': 'String'}
                                              if owner == 'Picker' else {'C': '[Binding<Bool>]'})
        if 'V?' in row['parameters']:
            entry['builderSpecialization'] = {'V': 'Double'}
        emitter.report.append(entry)
        minimum = row['introduced'] if row['status'] == 'introduced-later' else None
        emitter.wrappers[len(emitter.swift)] = (symbol, entry, minimum)
        invoke = f'SwiftUI.{owner}({", ".join(inputs)})'
        if multiple:
            invoke = f'VSBSelectionContent(states: {state}) {{ bindings in SwiftUI.AnyView({invoke}) }}'
        elif state:
            invoke = f'VSBBoundContent(state: {state}) {{ binding in SwiftUI.AnyView({invoke}) }}'
        if tab:
            value, label = tab[1]['Value'], tab[1]['Label']
            setup.append(f'let tab = SwiftUI.Tab<{value}, SwiftUI.AnyView, SwiftUI.{label}>({", ".join(inputs)})')
            setup.append(f'return vsbRetain(SwiftUI.AnyTabContent<{value}>(tab))')
        else:
            setup.append(f'return vsbRetain(SwiftUI.AnyView({invoke}))')
        emitter.swift.append(f'@MainActor public func {symbol}({", ".join(native)}) -> UnsafeMutableRawPointer {{ '
                             + '; '.join(setup) + ' }')
        steps.insert(0, 'global::UIKit.MainThread.VerifyAccess();')
        steps.append(f'return new {result}({symbol}({", ".join(args)}));')
        body = '\n        '.join(steps)
        emitter.managed.append(f'''    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}({", ".join(abi)});
    /*available:{symbol}*/public static {result} {method}({", ".join(formals)}) {{
        /*guard:{symbol}*/{body}
    }}''')
    if 'SharePreview' in owners and 'ShareLink' in owners:
        import share_builders
        share_builders.append(emitter, rows)
    if 'TableColumn' in owners:
        import table_builders
        table_builders.append(emitter, rows)
    if 'List' in owners:
        import list_builders
        list_builders.append(emitter, rows)
    if tabs and 'TabView' in owners:
        tab_builders.append_views(emitter, rows)
    emitter.managed.append('} }')
    if tabs and 'TabView' in owners:
        import tab_modifiers
        tab_modifiers.append(emitter, rows)
    if 'SharePreview' in owners and 'ShareLink' in owners:
        emitter.managed.append(share_builders.HANDLE)
