// Model values, not native closures or pointers, cross the JSON boundary.
// An absent children array is a leaf. An empty array is an expandable group.
private struct VSBListRow: Identifiable, Equatable, Codable {
    let id: Int
    var text: String
    var children: [VSBListRow]?

    static func row(_ id: Int, in rows: [Self]) -> Self? {
        for item in rows {
            if item.id == id { return item }
            if let children = item.children, let match = row(id, in: children) { return match }
        }
        return nil
    }

    static func update(_ id: Int, _ text: String, in rows: inout [Self]) -> Bool {
        for i in rows.indices {
            if rows[i].id == id { rows[i].text = text; return true }
            if var children = rows[i].children, update(id, text, in: &children) {
                rows[i].children = children
                return true
            }
        }
        return false
    }
}

private typealias VSBListRows = VSBObservedState<[VSBListRow]>
private typealias VSBListSingle = VSBObservedState<Int?>
private typealias VSBListMultiple = VSBObservedState<Set<Int>>

private func vsbListEncode<Value: Encodable>(_ value: Value) -> String {
    // All values consist solely of finite integers, strings, arrays and null.
    String(decoding: try! JSONEncoder().encode(value), as: UTF8.self)
}

@MainActor public func vsbnewliststate(_ kind: UInt8, _ bytes: UnsafeRawPointer, _ length: Int,
                                        _ callback: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer? {
    let action = callback.map { vsbBorrow($0, VSBViewAction.self).value }
    func state<T: Codable & Equatable>(_ type: T.Type) throws -> UnsafeMutableRawPointer {
        let initial = try JSONDecoder().decode(type, from: Data(bytes: bytes, count: length))
        return vsbRetain(VSBObservedState<T>(initial) { value in action?.changed(vsbListEncode(value)) })
    }
    switch kind {
    case 0: return try? state([VSBListRow].self)
    case 1: return try? state(Int?.self)
    case 2: return try? state(Set<Int>.self)
    default: return nil
    }
}

@MainActor public func vsbreadliststate(_ kind: UInt8, _ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    switch kind {
    case 0: return vsbCopy(vsbListEncode(vsbBorrow(raw, VSBListRows.self).value.value))
    case 1: return vsbCopy(vsbListEncode(vsbBorrow(raw, VSBListSingle.self).value.value))
    default: return vsbCopy(vsbListEncode(vsbBorrow(raw, VSBListMultiple.self).value.value))
    }
}

@MainActor public func vsbwriteliststate(_ kind: UInt8, _ raw: UnsafeMutableRawPointer,
                                         _ bytes: UnsafeRawPointer, _ length: Int) -> UInt8 {
    func update<T: Codable & Equatable>(_ state: VSBObservedState<T>) throws {
        let value = try JSONDecoder().decode(T.self, from: Data(bytes: bytes, count: length))
        if state.value != value { state.value = value }
    }
    do {
        switch kind {
        case 0: try update(vsbBorrow(raw, VSBListRows.self).value)
        case 1: try update(vsbBorrow(raw, VSBListSingle.self).value)
        case 2: try update(vsbBorrow(raw, VSBListMultiple.self).value)
        default: return 0
        }
        return 1
    } catch { return 0 }
}

// SwiftUI's binding into a collection is index-based. Resolve edits against
// the stable ID so reordered or removed rows cannot update a different item.
@MainActor private final class VSBListEditor {
    weak var state: VSBListRows?
    let id: Int

    init(_ state: VSBListRows, _ row: Binding<VSBListRow>) {
        self.state = state
        self.id = row.wrappedValue.id
    }
}

@MainActor public func vsbreadlisteditor(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let editor = vsbBorrow(raw, VSBListEditor.self).value
    guard let state = editor.state, let item = VSBListRow.row(editor.id, in: state.value) else { return nil }
    return vsbCopy(vsbListEncode(item))
}

@MainActor public func vsbwritelisteditor(_ raw: UnsafeMutableRawPointer,
                                          _ bytes: UnsafeRawPointer?, _ count: Int) -> UInt8 {
    let editor = vsbBorrow(raw, VSBListEditor.self).value
    guard let state = editor.state else { return 0 }
    var rows = state.value
    guard VSBListRow.update(editor.id, vsbString(bytes, count), in: &rows) else { return 0 }
    if rows != state.value { state.value = rows }
    return 1
}

private extension VSBPresentationFactory {
    @MainActor func listEditor(_ state: VSBListRows, _ item: Binding<VSBListRow>) -> AnyView {
        let editor = VSBListEditor(state, item)
        guard let result = invoke(context, 0, vsbRetain(editor)) else { return AnyView(EmptyView()) }
        return vsbTakeView(result)
    }
}

private func vsbEdits(_ flags: UInt8) -> SwiftUI.EditActions<[VSBListRow]> {
    var actions = SwiftUI.EditActions<[VSBListRow]>()
    if flags & 1 != 0 { actions.insert(.delete) }
    if flags & 2 != 0 { actions.insert(.move) }
    return actions
}
