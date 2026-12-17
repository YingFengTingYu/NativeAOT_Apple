// Keep the concrete source as well as the display snapshot. An AnyView
// alone loses both the associated Body type and its getter.
@MainActor private final class VSBRealityNode: VSBViewBodyBox {
    let display: AnyView
    let source: any SwiftUI.View

    init<V: SwiftUI.View>(_ view: V) {
        display = AnyView(view)
        source = view
    }

    // WithAnimation changes the display transaction, leaving the source intact.
    init(_ node: VSBRealityNode, animation: SwiftUI.Animation) {
        display = AnyView(node.display.transaction { $0.animation = animation })
        source = node.source
    }

    func readBody() -> AnyView? { vsbReadBody(source) }
    func retained() -> UnsafeMutableRawPointer { Unmanaged.passRetained(self).toOpaque() }
}

private func vsbRealityNode(_ raw: UnsafeMutableRawPointer) -> VSBRealityNode {
    Unmanaged<VSBRealityNode>.fromOpaque(raw).takeUnretainedValue()
}

private protocol VSBRealitySource {
    @MainActor func retainBody() -> UnsafeMutableRawPointer
}

extension RealityView: VSBRealitySource {
    @MainActor fileprivate func retainBody() -> UnsafeMutableRawPointer {
        VSBRealityNode(body).retained()
    }
}

private protocol VSBRealityContent {
    @MainActor func contentBody() -> AnyView
}

extension RealityViewContent.Body: VSBRealityContent {
    @MainActor fileprivate func contentBody() -> AnyView { AnyView(body) }
}

@MainActor public func vsbrealitybody(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    (vsbRealityNode(raw).source as? any VSBRealitySource)?.retainBody()
}

@MainActor public func vsbcontentbody(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let node = vsbRealityNode(raw)
    // Attachment builders have a different opaque result. Open the actual
    // View conformance instead of assuming a placeholder specialization.
    if let content = node.source as? any VSBRealityContent { return vsbRetain(content.contentBody()) }
    return node.readBody().map(vsbRetain)
}
