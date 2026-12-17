"""Keep DynamicViewContent intact until SwiftUI has attached reorder behavior."""


def signatures():
    for grouped in (False, True):
        param = 'collectionID: some Hashable & Sendable' if grouped else ''
        selector = 'reorderable(collectionID:)' if grouped else 'reorderable()'
        declaration = f'nonisolated func reorderable({param}) -> some DynamicViewContent<Self.Data>'
        yield 'DynamicViewContent.' + selector, declaration, grouped, rows_factory
    for keyed in (False, True):
        selector = 'reorderDestination(for:itemID:in:)' if keyed else 'reorderDestination(for:in:)'
        generics = 'Item, ItemID, CollectionID' if keyed else 'Item, CollectionID'
        key = 'itemID: KeyPath<Item, ItemID>, ' if keyed else ''
        identifier = 'ItemID' if keyed else 'Item.ID'
        constraints = '' if keyed else ' where Item : Identifiable'
        declaration = (f'nonisolated func reorderDestination<{generics}>(for item: Item.Type, {key}'
                       'in collectionID: CollectionID.Type = ReorderableSingleCollectionIdentifier.self) '
                       f'-> ReorderDifference<{identifier}, CollectionID>.Destination?{constraints}')
        yield 'DropSession.' + selector, declaration, keyed, destination


def rows_factory(grouped):
    method = 'CreateReorderableGroup' if grouped else 'CreateReorderable'
    symbol = 'vsbreordergroup' if grouped else 'vsbreorderrows'
    formals = ', string collectionId' if grouped else ''
    inputs = ', SwiftHandle group' if grouped else ''
    prepare = 'using var group = StringLabels.Pack([collectionId]);' if grouped else ''
    passed = ', group' if grouped else ''
    native = ', _ group: UnsafeMutableRawPointer' if grouped else ''
    argument = 'collectionID: vsbBorrow(group, [String].self).value[0]' if grouped else ''
    swift = f"""@MainActor public func {symbol}(_ raw: UnsafeMutableRawPointer, _ builder: UnsafeMutableRawPointer{native}) -> UnsafeMutableRawPointer? {{
    let keys = vsbBorrow(raw, [String].self).value
    guard Set(keys).count == keys.count else {{ return nil }}
    let factory = vsbBorrow(builder, VSBPresentationFactory.self).value
    let rows = SwiftUI.ForEach(keys, id: \\.self) {{ key in factory.build(key) }}
    return vsbRetain(SwiftUI.AnyView(rows.reorderable({argument})))
}}"""
    managed = f"""public static partial class ForEach {{
    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}(SwiftHandle keys, SwiftHandle builder{inputs});
    /*available:{symbol}*/public static AnyView {method}(string[] ids{formals}, Func<string, View> content) {{
        /*guard:{symbol}*/global::UIKit.MainThread.VerifyAccess();
        using var keys = StringLabels.Pack(ids);
        using var builder = PresentationFactory.Retain(content);
        {prepare}
        var view = {symbol}(keys, builder{passed});
        if (view == 0)
            throw new ArgumentException("ForEach IDs must be unique under Swift String equality.", nameof(ids));
        return new AnyView(view);
    }}
}}"""
    return symbol, 'ForEach.' + method, swift, managed


def destination(keyed):
    method = 'ReorderTextDestination' + ('ByText' if keyed else '')
    symbol = 'vsbreorderdestination' + ('bytext' if keyed else '')
    key = r'itemID: \.text, ' if keyed else ''
    swift = f"""public func {symbol}(_ raw: UnsafeMutableRawPointer, _ grouped: UInt8) -> UnsafeMutableRawPointer? {{
    let session = vsbBorrow(raw, SwiftUI.DropSession.self).value
    func read<C>(_ type: C.Type) -> UnsafeMutableRawPointer? {{
        guard let dest = session.reorderDestination(for: VSBTextDragItem.self, {key}in: type) else {{ return nil }}
        return vsbRetain(vsbReorderFields(dest))
    }}
    return grouped == 0 ? read(SwiftUI.ReorderableSingleCollectionIdentifier.self) : read(String.self)
}}"""
    managed = f"""public sealed partial class DropSession {{
    [DllImport("__Internal", EntryPoint = "@{symbol}@")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint {symbol}(SwiftHandle session, byte grouped);
    /*available:{symbol}*/public TextReorderDestination? {method}(bool grouped = false) {{
        /*guard:{symbol}*/var result = {symbol}(Handle, grouped ? (byte)1 : (byte)0);
        return result == 0 ? null : TextReorderDestination.Read(result, grouped);
    }}
}}"""
    return symbol, 'DropSession.' + method, swift, managed


def append(emitter, rows):
    for name, declaration, flag, build in signatures():
        matches = [r for r in rows if r['name'] == name and r['kind'] == 'method'
                   and r['status'] in ('available', 'introduced-later') and r['declaration'].strip() == declaration]
        if not matches:
            continue
        row, = matches
        symbol, method, swift, managed = build(flag)
        info = dict(module='SwiftUI', id=row['id'], name=name, status='swift-wrapper',
                    managed='SwiftBindings.SwiftUI.' + method,
                    imports={'call': dict(method=symbol, entryPoint='@' + symbol + '@')})
        emitter.report.append(info)
        minimum = row['introduced'] if row['status'] == 'introduced-later' else None
        emitter.wrappers[len(emitter.swift)] = (symbol, info, minimum)
        emitter.swift.append(swift)
        emitter.managed.append('namespace SwiftBindings.SwiftUI {\n' + managed + '\n}')
