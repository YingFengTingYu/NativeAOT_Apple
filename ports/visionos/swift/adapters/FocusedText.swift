import Observation

private struct VSBFocusedTextKey: FocusedValueKey {
    typealias Value = String
}

private extension FocusedValues {
    var vsbText: String? {
        get { self[VSBFocusedTextKey.self] }
        set { self[VSBFocusedTextKey.self] = newValue }
    }
}

@Observable @MainActor private final class VSBFocusedTextModel {
    var value: String
    init(_ value: String) { self.value = value }
}

@MainActor public func vsbfocusmodelnew(_ data: UnsafeRawPointer?, _ count: Int) -> UnsafeMutableRawPointer {
    vsbRetain(VSBFocusedTextModel(vsbString(data, count)))
}
@MainActor public func vsbfocusmodelread(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbCopy(vsbBorrow(raw, VSBFocusedTextModel.self).value.value)
}
@MainActor public func vsbfocusmodelwrite(_ raw: UnsafeMutableRawPointer, _ data: UnsafeRawPointer?, _ count: Int) {
    vsbBorrow(raw, VSBFocusedTextModel.self).value.value = vsbString(data, count)
}

private struct VSBFocusedTextSnapshot {
    let text: String?
    let object: String?
    let model: String?
}

@MainActor private struct VSBFocusedTextReader: SwiftUI.View {
    @FocusedValue(\.vsbText) private var text
    @FocusedObject private var object: VSBStringState?
    @FocusedValue(VSBFocusedTextModel.self) private var model
    let factory: VSBPresentationFactory

    var body: some SwiftUI.View {
        factory.buildDynamicValue(VSBFocusedTextSnapshot(text: text, object: object?.value, model: model?.value))
    }
}

@MainActor public func vsbfocustextreader(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let factory = vsbBorrow(raw, VSBPresentationFactory.self).value
    return vsbRetain(AnyView(VSBFocusedTextReader(factory: factory)))
}

@MainActor public func vsbfocustextread(_ raw: UnsafeMutableRawPointer, _ slot: UInt8) -> UnsafeMutableRawPointer? {
    let snapshot = vsbBorrow(raw, VSBFocusedTextSnapshot.self).value
    switch slot {
    case 0: return snapshot.text.map(vsbCopy)
    case 1: return snapshot.object.map(vsbCopy)
    default: return snapshot.model.map(vsbCopy)
    }
}
