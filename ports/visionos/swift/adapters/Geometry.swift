private extension VSBPresentationFactory {
    @MainActor func buildGeometry<Proxy>(_ geometry: Proxy) -> AnyView {
        guard let child = invoke(context, 0, vsbRetain(geometry)) else { return AnyView(EmptyView()) }
        return vsbTakeView(child)
    }
}

@MainActor public func vsbgeometryreader(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let factory = vsbBorrow(raw, VSBPresentationFactory.self).value
    return vsbRetain(AnyView(GeometryReader { proxy in factory.buildGeometry(proxy) }))
}

@MainActor public func vsbgeometryreader3d(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let factory = vsbBorrow(raw, VSBPresentationFactory.self).value
    return vsbRetain(AnyView(GeometryReader3D { proxy in factory.buildGeometry(proxy) }))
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
