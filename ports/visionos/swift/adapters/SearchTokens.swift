// A canonical UUID is always 36 ASCII bytes. Decode the suffix separately
// so that text may start with combining characters and contain embedded NULs.
private struct VSBSearchToken: Identifiable, Equatable {
    let id: UUID
    var text: String

    init(_ data: UnsafeRawPointer, _ count: Int) {
        id = UUID(uuidString: vsbString(data, 36))!
        text = vsbString(data + 36, count - 36)
    }
    func copy() -> UnsafeMutableRawPointer { vsbCopy(id.uuidString + text) }
}

private typealias VSBSearchTokensState = VSBObservedState<[VSBSearchToken]>

public func vsbnewtokens() -> UnsafeMutableRawPointer { vsbRetain([VSBSearchToken]()) }

public func vsbappendtoken(_ list: UnsafeMutableRawPointer, _ data: UnsafeRawPointer, _ size: Int) {
    vsbBorrow(list, [VSBSearchToken].self).value.append(VSBSearchToken(data, size))
}

public func vsbtokencount(_ raw: UnsafeMutableRawPointer) -> Int {
    vsbBorrow(raw, [VSBSearchToken].self).value.count
}

public func vsbtokenat(_ raw: UnsafeMutableRawPointer, _ index: Int) -> UnsafeMutableRawPointer {
    vsbBorrow(raw, [VSBSearchToken].self).value[index].copy()
}

@MainActor public func vsbnewtokensstate(_ list: UnsafeMutableRawPointer,
                                         _ callback: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let action = callback.map { vsbBorrow($0, VSBViewAction.self).value }
    return vsbRetain(VSBSearchTokensState(vsbBorrow(list, [VSBSearchToken].self).value) { tokens in
        if let action { action.invoke(action.context, 5, nil, vsbRetain(tokens)) }
    })
}

@MainActor public func vsbreadtokens(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, VSBSearchTokensState.self).value.value)
}

@MainActor public func vsbwritetokens(_ raw: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer) {
    let state = vsbBorrow(raw, VSBSearchTokensState.self).value
    let next = vsbBorrow(list, [VSBSearchToken].self).value
    if state.value != next { state.value = next }
}

// SwiftUI supplies an index-based element binding. A C# event handler may
// outlive that index. Re-resolve the token by stable ID before every access.
@MainActor private final class VSBTokenEditor {
    weak var state: VSBSearchTokensState?
    let id: UUID
    init(_ value: Binding<VSBSearchToken>, in state: VSBSearchTokensState) {
        self.state = state
        id = value.wrappedValue.id
    }
}

@MainActor public func vsbreadeditor(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let editor = vsbBorrow(raw, VSBTokenEditor.self).value
    return editor.state?.value.first(where: { $0.id == editor.id })?.copy()
}

@MainActor public func vsbwriteeditor(_ raw: UnsafeMutableRawPointer, _ data: UnsafeRawPointer?, _ count: Int) -> UInt8 {
    let editor = vsbBorrow(raw, VSBTokenEditor.self).value
    guard let state = editor.state, let index = state.value.firstIndex(where: { $0.id == editor.id }) else { return 0 }
    let text = vsbString(data, count)
    if state.value[index].text != text {
        var next = state.value
        next[index].text = text
        state.value = next
    }
    return 1
}

private extension VSBPresentationFactory {
    @MainActor func buildToken(_ token: VSBSearchToken) -> AnyView {
        guard let raw = invoke(context, 0, token.copy()) else { return AnyView(EmptyView()) }
        return vsbTakeView(raw)
    }

    @MainActor func buildToken(_ value: Binding<VSBSearchToken>, in state: VSBSearchTokensState) -> AnyView {
        let editor = VSBTokenEditor(value, in: state)
        guard let raw = invoke(context, 0, vsbRetain(editor)) else { return AnyView(EmptyView()) }
        return vsbTakeView(raw)
    }
}
