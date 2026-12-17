// Resolve the actual associated attribute and clamp only explicit kerning.
// A run without a value keeps the font's native spacing.
@available(visionOS @format@, *)
private struct VSBKerning: AttributedTextValueConstraint {
    typealias Scope = AttributeScopes.SwiftUIAttributes
    typealias AttributeKey = Scope.KerningAttribute
    let lower: CGFloat
    let upper: CGFloat

    func constrain(_ attributes: inout Attributes) {
        if let value = attributes.kern { attributes.kern = min(upper, max(lower, value)) }
    }
}

@available(visionOS @format@, *)
public func vsbconstrainkern(_ value: Double, _ lower: Double, _ upper: Double) -> Double {
    var text = AttributedString("A")
    text.swiftUI.kern = CGFloat(value)
    VSBKerning(lower: lower, upper: upper).constrain(&text)
    return text.swiftUI.kern.map(Double.init) ?? .nan
}

// SwiftUI can render on a worker thread. Keep immutable styles in Swift and
// protect the counters without entering managed code during draw().
private final class VSBLineStyles: @unchecked Sendable {
    let styles: [SIMD3<Double>]
    private let lock = NSLock()
    private var draws = 0
    private var lines = 0

    init(_ data: UnsafePointer<Double>, _ count: Int) {
        styles = (0..<count).map { i in SIMD3(data[i*3], data[i*3+1], data[i*3+2]) }
    }

    func record(_ count: Int) {
        lock.lock()
        draws += 1
        lines = count
        lock.unlock()
    }

    func count(_ lineCount: Bool) -> Int {
        lock.lock()
        defer { lock.unlock() }
        return lineCount ? lines : draws
    }
}

public func vsblinestyles(_ data: UnsafePointer<Double>, _ count: Int) -> UnsafeMutableRawPointer {
    vsbRetain(VSBLineStyles(data, count))
}

public func vsblinestats(_ raw: UnsafeMutableRawPointer, _ lineCount: UInt8) -> Int {
    vsbBorrow(raw, VSBLineStyles.self).value.count(lineCount != 0)
}

@available(visionOS @render@, *)
private struct VSBLineRenderer: SwiftUI.TextRenderer {
    let source: VSBLineStyles

    func draw(layout: Text.Layout, in context: inout GraphicsContext) {
        for (index, line) in layout.enumerated() {
            var layer = context
            let style = source.styles[index % source.styles.count]
            layer.opacity *= style.x
            layer.translateBy(x: style.y, y: style.z)
            layer.draw(line)
        }
        source.record(layout.count)
    }
}

// wrapper:vsbformatdefinition
@MainActor public func vsbformatdefinition(_ me: UnsafeMutableRawPointer, _ lower: Double,
                                           _ upper: Double) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let definition = VSBKerning(lower: lower, upper: upper)
    return vsbRetain(AnyView(view.attributedTextFormattingDefinition(definition)))
}

// wrapper:vsbformatscope
@MainActor public func vsbformatscope(_ me: UnsafeMutableRawPointer, _ scope: UInt8) -> UnsafeMutableRawPointer? {
    let view = vsbBorrow(me, AnyView.self).value
    func apply<S: AttributeScope>(_ type: S.Type) -> UnsafeMutableRawPointer {
        vsbRetain(AnyView(view.attributedTextFormattingDefinition(type)))
    }
    switch scope {
    case 0: return apply(AttributeScopes.FoundationAttributes.self)
    case 1: return apply(AttributeScopes.SwiftUIAttributes.self)
    case 2: return apply(AttributeScopes.UIKitAttributes.self)
    default: return nil
    }
}

// wrapper:vsbformatpath
@MainActor public func vsbformatpath(_ me: UnsafeMutableRawPointer, _ scope: UInt8) -> UnsafeMutableRawPointer? {
    let view = vsbBorrow(me, AnyView.self).value
    func apply<S: AttributeScope>(_ path: KeyPath<AttributeScopes, S.Type>) -> UnsafeMutableRawPointer {
        vsbRetain(AnyView(view.attributedTextFormattingDefinition(path)))
    }
    switch scope {
    case 0: return apply(\.foundation)
    case 1: return apply(\.swiftUI)
    case 2: return apply(\.uiKit)
    default: return nil
    }
}

// wrapper:vsbtextrenderer
@MainActor public func vsbtextrenderer(_ me: UnsafeMutableRawPointer,
                                        _ styles: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let renderer = VSBLineRenderer(source: vsbBorrow(styles, VSBLineStyles.self).value)
    return vsbRetain(AnyView(view.textRenderer(renderer)))
}
