// One SwiftUI preference key combines independent names across siblings.
// A later value replaces just its own name. Anchors remain unresolved until
// the caller has an ancestor's live GeometryProxy.
private struct VSBPreferences: PreferenceKey, Equatable {
    var strings: [String: String] = [:]
    var anchors: [String: SwiftUI.Anchor<CGRect>] = [:]
    static var defaultValue: Self { Self() }

    static func reduce(value: inout Self, nextValue: () -> Self) {
        let next = nextValue()
        value.strings.merge(next.strings) { _, rhs in rhs }
        value.anchors.merge(next.anchors) { _, rhs in rhs }
    }
}

private extension VSBTrigger {
    func observePreferences(_ values: VSBPreferences) {
        _ = invoke(context, 10, vsbRetain(values), nil)
    }
    func editPreferences(_ values: inout VSBPreferences) {
        let box = VSBStorage(values)
        if invoke(context, 10, Unmanaged.passRetained(box).toOpaque(), nil) != 0 {
            values = box.value
        }
    }
    func editAnchors(_ values: inout VSBPreferences, _ bounds: SwiftUI.Anchor<CGRect>) {
        let box = VSBStorage(values)
        if invoke(context, 11, Unmanaged.passRetained(box).toOpaque(), vsbRetain(bounds)) != 0 {
            values = box.value
        }
    }
    func makeAnchors(_ bounds: SwiftUI.Anchor<CGRect>) -> VSBPreferences {
        var values = VSBPreferences()
        editAnchors(&values, bounds)
        return values
    }
}

public func vsbpreferences() -> UnsafeMutableRawPointer {
    vsbRetain(VSBPreferences())
}

public func vsbpreferencescopy(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, VSBPreferences.self).value)
}

public func vsbpreferencesread(_ raw: UnsafeMutableRawPointer, _ key: UnsafeRawPointer?, _ count: Int) -> UnsafeMutableRawPointer? {
    vsbBorrow(raw, VSBPreferences.self).value.strings[vsbString(key, count)].map(vsbCopy)
}

public func vsbpreferenceswrite(_ raw: UnsafeMutableRawPointer, _ key: UnsafeRawPointer?, _ count: Int,
                                _ text: UnsafeRawPointer?, _ size: Int) {
    let name = vsbString(key, count)
    vsbBorrow(raw, VSBPreferences.self).value.strings[name] = size < 0 ? nil : vsbString(text, size)
}

public func vsbpreferencesanchor(_ raw: UnsafeMutableRawPointer, _ key: UnsafeRawPointer?, _ count: Int,
                                 _ bounds: UnsafeMutableRawPointer?) {
    vsbBorrow(raw, VSBPreferences.self).value.anchors[vsbString(key, count)] =
        bounds.map { vsbBorrow($0, SwiftUI.Anchor<CGRect>.self).value }
}

@MainActor public func vsbpreferencesresolve(_ raw: UnsafeMutableRawPointer, _ key: UnsafeRawPointer?, _ count: Int,
                                            _ proxy: UnsafeMutableRawPointer, _ out: UnsafeMutablePointer<Double>) -> UInt8 {
    guard let anchor = vsbBorrow(raw, VSBPreferences.self).value.anchors[vsbString(key, count)] else { return 0 }
    let rect = vsbBorrow(proxy, SwiftUI.GeometryProxy.self).value[anchor]
    out[0] = rect.origin.x
    out[1] = rect.origin.y
    out[2] = rect.size.width
    out[3] = rect.size.height
    return 1
}
