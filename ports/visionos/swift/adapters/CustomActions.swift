// RealityKit can fault while serializing a non-ASCII key or fallback in
// an AccessibilityComponent. Keep the resource so localized translations
// (including Unicode) are still resolved by Foundation at the point of use.
private func vsbActionResource(_ action: Foundation.LocalizedStringResource) -> Bool {
    func safe(_ value: String) -> Bool { value.utf8.allSatisfy { $0 > 0 && $0 < 128 } }
    return safe(action.key) && safe(action.table ?? "") &&
        action.defaultValue == String.LocalizationValue(stringLiteral: action.key)
}

// wrapper:vsbgetcustomactions
@MainActor public func vsbgetcustomactions(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbPackArray(vsbBorrow(raw, RealityKit.Entity.self).value.accessibilityCustomActions)
}

// wrapper:vsbsetcustomactions
@MainActor public func vsbsetcustomactions(_ raw: UnsafeMutableRawPointer, _ source: UnsafeMutableRawPointer) -> Int {
    let actions = vsbUnpackArray(source, Foundation.LocalizedStringResource.self)
    if let invalid = actions.firstIndex(where: { !vsbActionResource($0) }) { return invalid }
    vsbBorrow(raw, RealityKit.Entity.self).value.accessibilityCustomActions = actions
    return -1
}
