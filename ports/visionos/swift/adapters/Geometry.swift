private extension VSBPresentationFactory {
    @MainActor func buildDynamicValue<Value>(_ value: Value) -> AnyView {
        guard let child = invoke(context, 0, vsbRetain(value)) else { return AnyView(EmptyView()) }
        return vsbTakeView(child)
    }
}

@MainActor public func vsbgeometryreader(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let factory = vsbBorrow(raw, VSBPresentationFactory.self).value
    return vsbRetain(AnyView(GeometryReader { proxy in factory.buildDynamicValue(proxy) }))
}

@MainActor public func vsbgeometryreader3d(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let factory = vsbBorrow(raw, VSBPresentationFactory.self).value
    return vsbRetain(AnyView(GeometryReader3D { proxy in factory.buildDynamicValue(proxy) }))
}

// Read the DynamicProperty inside body. IDs obtained outside the installed
// view hierarchy would be different on successive accesses.
private struct VSBNamespaceReader: SwiftUI.View {
    @SwiftUI.Namespace var scope
    let factory: VSBPresentationFactory
    var body: some SwiftUI.View { factory.buildDynamicValue(scope) }
}

@MainActor public func vsbnamespacereader(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let factory = vsbBorrow(raw, VSBPresentationFactory.self).value
    return vsbRetain(AnyView(VSBNamespaceReader(factory: factory)))
}

private extension VSBViewAction {
    // The managed callback copies two CGFloat components synchronously.
    // Never expose a pointer into a retained Swift value as a SwiftHandle.
    func sizeChanged(_ size: CGSize) {
        var current = (Double(size.width), Double(size.height))
        withUnsafeMutablePointer(to: &current) { invoke(context, 9, nil, $0) }
    }

    func sizeChanged(_ before: CGSize, _ after: CGSize) {
        var old = (Double(before.width), Double(before.height))
        var new = (Double(after.width), Double(after.height))
        withUnsafeMutablePointer(to: &old) { previous in
            withUnsafeMutablePointer(to: &new) { invoke(context, 9, previous, $0) }
        }
    }

    func volumeChanged(_ size: Spatial.Size3D) {
        invoke(context, 10, nil, vsbRetain(size))
    }

    func volumeChanged(_ before: Spatial.Size3D, _ after: Spatial.Size3D) {
        invoke(context, 10, vsbRetain(before), vsbRetain(after))
    }
}

@MainActor private func vsbTransformView<Input: SwiftUI.View>(
    _ input: Input, _ context: Int,
    _ transform: @convention(c) (Int, UnsafeMutableRawPointer) -> UnsafeMutableRawPointer?
) -> SwiftUI.AnyView {
    guard let view = transform(context, vsbRetain(AnyView(input))) else { return AnyView(EmptyView()) }
    return vsbTakeView(view)
}

private struct VSBContentModifier: SwiftUI.ViewModifier {
    let factory: VSBPresentationFactory

    func body(content: Content) -> some SwiftUI.View {
        factory.buildDynamicValue(AnyView(content))
    }
}

private struct VSBButtonStyle: SwiftUI.ButtonStyle {
    let factory: VSBPresentationFactory

    func makeBody(configuration: Configuration) -> some SwiftUI.View {
        factory.buildDynamicValue(configuration)
    }
}
