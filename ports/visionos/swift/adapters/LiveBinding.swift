@AVAILABILITY@@MainActor public func vsbnew@KEY@binding(_ initial: UnsafeMutableRawPointer,
                                            _ callback: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let action = callback.map { vsbBorrow($0, VSBViewAction.self).value }
    let input = vsbBorrow(initial, SwiftUI.@VALUE@.self).value
    return vsbRetain(VSBLiveState(input, action).binding)
}

@AVAILABILITY@@MainActor public func vsbread@KEY@binding(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, SwiftUI.Binding<SwiftUI.@VALUE@>.self).value.wrappedValue)
}

@AVAILABILITY@@MainActor public func vsbwrite@KEY@binding(_ raw: UnsafeMutableRawPointer, _ input: UnsafeMutableRawPointer) {
    let binding = vsbBorrow(raw, SwiftUI.Binding<SwiftUI.@VALUE@>.self).value
    binding.wrappedValue = vsbBorrow(input, SwiftUI.@VALUE@.self).value
}
