@AVAILABILITY@@MainActor public func vsbnew@KEY@binding(_ initial: UnsafeMutableRawPointer,
                                            _ callback: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let action = callback.map { vsbBorrow($0, VSBViewAction.self).value }
    let inputValue = vsbBorrow(initial, SwiftUI.@VALUE@.self).value
    return vsbRetain(VSBObservedState<SwiftUI.@VALUE@>(inputValue@EQUALITY@) { _ in action?.perform() })
}

@AVAILABILITY@@MainActor public func vsbread@KEY@binding(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, VSBObservedState<SwiftUI.@VALUE@>.self).value.value)
}

@AVAILABILITY@@MainActor public func vsbwrite@KEY@binding(_ raw: UnsafeMutableRawPointer, _ input: UnsafeMutableRawPointer) {
    let state = vsbBorrow(raw, VSBObservedState<SwiftUI.@VALUE@>.self).value
    let inputValue = vsbBorrow(input, SwiftUI.@VALUE@.self).value
    if !state.equal(state.value, inputValue) { state.value = inputValue }
}
