import SwiftUI

// Primitive views deliberately trap in their body getter. Check the associated
// type before evaluating the getter, while V still has its concrete identity.
@MainActor private func vsbReadBody<V: SwiftUI.View>(_ view: V) -> AnyView? {
    guard V.Body.self != Never.self else { return nil }
    return AnyView(view.body)
}

private protocol VSBViewBodyBox: AnyObject {
    @MainActor func readBody() -> AnyView?
}

extension VSBStorage: VSBViewBodyBox where Element: SwiftUI.View {
    @MainActor fileprivate func readBody() -> AnyView? { vsbReadBody(value) }
}

@MainActor public func vsbviewbody(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let object = Unmanaged<AnyObject>.fromOpaque(raw).takeUnretainedValue()
    guard let source = object as? any VSBViewBodyBox else { return nil }
    return source.readBody().map(vsbRetain)
}
