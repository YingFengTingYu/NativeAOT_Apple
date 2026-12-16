private struct VSBHasStringObject: SwiftUI.EnvironmentKey {
    static let defaultValue = false
}

private extension SwiftUI.EnvironmentValues {
    var vsbHasStringObject: Bool {
        get { self[VSBHasStringObject.self] }
        set { self[VSBHasStringObject.self] = newValue }
    }
}

private struct VSBEnvironmentTextSnapshot {
    let object: String?
    let model: String?
}

@MainActor private struct VSBEnvironmentObjectReader: SwiftUI.View {
    @EnvironmentObject private var object: VSBStringState
    let model: String?
    let factory: VSBPresentationFactory

    var body: some SwiftUI.View {
        factory.buildDynamicValue(VSBEnvironmentTextSnapshot(object: object.value, model: model))
    }
}

@MainActor private struct VSBEnvironmentTextReader: SwiftUI.View {
    @Environment(\.vsbHasStringObject) private var hasObject
    @Environment(VSBFocusedTextModel.self) private var model: VSBFocusedTextModel?
    let factory: VSBPresentationFactory

    var body: some SwiftUI.View {
        if hasObject {
            VSBEnvironmentObjectReader(model: model?.value, factory: factory)
        } else {
            factory.buildDynamicValue(VSBEnvironmentTextSnapshot(object: nil, model: model?.value))
        }
    }
}

@MainActor public func vsbenvtextreader(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let factory = vsbBorrow(raw, VSBPresentationFactory.self).value
    return vsbRetain(AnyView(VSBEnvironmentTextReader(factory: factory)))
}

@MainActor public func vsbenvtextread(_ raw: UnsafeMutableRawPointer, _ slot: UInt8) -> UnsafeMutableRawPointer? {
    let snapshot = vsbBorrow(raw, VSBEnvironmentTextSnapshot.self).value
    return (slot == 0 ? snapshot.object : snapshot.model).map(vsbCopy)
}
