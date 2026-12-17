// Keep Binding<String> distinct from Binding<String?>. A missing value ends
// item presentation but cannot represent the contents of an editable field.
private typealias VSBStringState = VSBObservedState<String>

@MainActor public func vsbnewtextstate(_ data: UnsafeRawPointer?, _ count: Int,
                                        _ callback: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let action = callback.map { vsbBorrow($0, VSBViewAction.self).value }
    // Swift equality normalizes equivalent text. .NET strings and selections
    // distinguish encodings with different UTF-16 offsets.
    return vsbRetain(VSBStringState(vsbString(data, count), equal: { $0.utf8.elementsEqual($1.utf8) }) {
        action?.changed($0)
    })
}

@MainActor public func vsbreadtextstate(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbCopy(vsbBorrow(raw, VSBStringState.self).value.value)
}

@MainActor public func vsbwritetextstate(_ raw: UnsafeMutableRawPointer, _ data: UnsafeRawPointer?, _ count: Int) {
    let state = vsbBorrow(raw, VSBStringState.self).value
    let value = vsbString(data, count)
    if !state.equal(state.value, value) { state.value = value }
}

@MainActor public func vsbnavstack(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let content = vsbBorrow(raw, AnyView.self).value
    return vsbRetain(AnyView(NavigationStack { content }))
}

private typealias VSBTextPath = VSBObservedState<[String]>

@MainActor public func vsbnewtextpath(_ raw: UnsafeMutableRawPointer,
                                       _ callback: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let initial = vsbBorrow(raw, [String].self).value
    let action = callback.map { vsbBorrow($0, VSBViewAction.self).value }
    return vsbRetain(VSBTextPath(initial) { action?.forward(vsbRetain($0)) })
}

@MainActor public func vsbreadtextpath(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, VSBTextPath.self).value.value)
}

@MainActor public func vsbwritetextpath(_ raw: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer) {
    let state = vsbBorrow(raw, VSBTextPath.self).value
    let path = vsbBorrow(list, [String].self).value
    if state.value != path { state.value = path }
}

@MainActor public func vsbtextnavstack(_ raw: UnsafeMutableRawPointer,
                                       _ root: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let state = vsbBorrow(raw, VSBTextPath.self).value
    let content = vsbBorrow(root, AnyView.self).value
    return vsbRetain(AnyView(VSBBoundContent(state: state) { path in
        AnyView(NavigationStack(path: path) { content })
    }))
}

@MainActor public func vsbtextfield(_ data: UnsafeRawPointer?, _ count: Int,
                                     _ input: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let title = vsbString(data, count)
    let state = vsbBorrow(input, VSBStringState.self).value
    return vsbRetain(AnyView(VSBBoundContent(state: state) { text in AnyView(TextField(title, text: text)) }))
}
