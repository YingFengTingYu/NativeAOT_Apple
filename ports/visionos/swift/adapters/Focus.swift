@MainActor private struct VSB@name@Reader: SwiftUI.View {
    @@state@ private var focus: @native@
    let factory: VSBPresentationFactory

    var body: some SwiftUI.View { factory.buildDynamicValue($focus) }
}

@MainActor public func @key@reader(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let factory = vsbBorrow(raw, VSBPresentationFactory.self).value
    return vsbRetain(AnyView(VSB@name@Reader(factory: factory)))
}

@MainActor public func @key@copy(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, SwiftUI.@binding@.self).value)
}

@MainActor public func @key@get(_ raw: UnsafeMutableRawPointer) -> @result@ {
    let value = vsbBorrow(raw, SwiftUI.@binding@.self).value.wrappedValue
    return @read@
}

@MainActor public func @key@set(_ raw: UnsafeMutableRawPointer, @input@) {
    let binding = vsbBorrow(raw, SwiftUI.@binding@.self).value
    binding.wrappedValue = @write@
}
