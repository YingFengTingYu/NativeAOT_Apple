// Keep Binding<String> distinct from Binding<String?>. A missing value ends
// item presentation but cannot represent the contents of an editable field.
private typealias VSBStringState = VSBObservedState<String>

@MainActor public func vsbnewtextstate(_ data: UnsafeRawPointer?, _ count: Int,
                                        _ callback: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let action = callback.map { vsbBorrow($0, VSBViewAction.self).value }
    return vsbRetain(VSBStringState(vsbString(data, count)) { action?.changed($0) })
}

@MainActor public func vsbreadtextstate(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbCopy(vsbBorrow(raw, VSBStringState.self).value.value)
}

@MainActor public func vsbwritetextstate(_ raw: UnsafeMutableRawPointer, _ data: UnsafeRawPointer?, _ count: Int) {
    let state = vsbBorrow(raw, VSBStringState.self).value
    let value = vsbString(data, count)
    if state.value != value { state.value = value }
}

@MainActor public func vsbnavstack(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let content = vsbBorrow(raw, AnyView.self).value
    return vsbRetain(AnyView(NavigationStack { content }))
}

@MainActor public func vsbtextfield(_ data: UnsafeRawPointer?, _ count: Int,
                                     _ input: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let title = vsbString(data, count)
    let state = vsbBorrow(input, VSBStringState.self).value
    return vsbRetain(AnyView(VSBBoundContent(state: state) { text in AnyView(TextField(title, text: text)) }))
}
