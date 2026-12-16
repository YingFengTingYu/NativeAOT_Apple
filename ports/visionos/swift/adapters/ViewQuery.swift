// A modifier may invoke these synchronously during layout or input dispatch.
// The Swift closure owns this object and releases the managed target exactly once.
private final class VSBViewQuery: @unchecked Sendable {
    typealias Invoke = @convention(c) (Int, UInt8, Double, UnsafeMutableRawPointer?) -> Double
    let context: Int
    let invoke: Invoke
    init(_ context: Int, _ invoke: @escaping Invoke) {
        self.context = context
        self.invoke = invoke
    }
    func guide(_ dimensions: SwiftUI.ViewDimensions) -> CGFloat {
        CGFloat(invoke(context, 1, 0, vsbRetain(dimensions)))
    }
    func depth(_ dimensions: SwiftUI.ViewDimensions3D) -> CGFloat {
        CGFloat(invoke(context, 2, 0, vsbRetain(dimensions)))
    }
    func length(_ proposed: CGFloat, _ axis: SwiftUI.Axis) -> CGFloat {
        CGFloat(invoke(context, 3, Double(proposed), vsbRetain(axis)))
    }
    func key() -> SwiftUI.KeyPress.Result {
        invoke(context, 4, 0, nil) == 1 ? .handled : .ignored
    }
    func press(_ key: SwiftUI.KeyPress) -> SwiftUI.KeyPress.Result {
        invoke(context, 5, 0, vsbRetain(key)) == 1 ? .handled : .ignored
    }
    deinit { _ = invoke(context, 0, 0, nil) }
}

public func vsbnewviewquery(_ context: Int,
        _ invoke: @escaping @convention(c) (Int, UInt8, Double, UnsafeMutableRawPointer?) -> Double) -> UnsafeMutableRawPointer {
    vsbRetain(VSBViewQuery(context, invoke))
}
