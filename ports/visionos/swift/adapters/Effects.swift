// A SwiftUI effect can run during layout, including outside the main actor.
// Only numeric output crosses the callback boundary. Never let a borrowed
// GeometryProxy or ScrollTransitionPhase escape the current invocation.
private final class VSBEffect: @unchecked Sendable {
    typealias Invoke = @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutablePointer<Double>?) -> Void
    let context: Int
    let invoke: Invoke

    init(_ context: Int, _ invoke: @escaping Invoke) {
        self.context = context
        self.invoke = invoke
    }

    struct Values {
        let opacity, scaleX, scaleY, rotation, x, y, z: Double
    }

    func read<Input>(_ operation: UInt8, _ input: Input) -> Values {
        withUnsafeTemporaryAllocation(of: Double.self, capacity: 7) { values in
            values.initialize(repeating: 0)
            values[0] = 1
            values[1] = 1
            values[2] = 1
            invoke(context, operation, vsbRetain(input), values.baseAddress)
            return Values(opacity: values[0], scaleX: values[1], scaleY: values[2], rotation: values[3],
                          x: values[4], y: values[5], z: values[6])
        }
    }

    func visual<Input>(_ effect: SwiftUI.EmptyVisualEffect, _ operation: UInt8, _ input: Input) -> some SwiftUI.VisualEffect {
        let v = read(operation, input)
        return effect.scaleEffect(x: v.scaleX, y: v.scaleY, anchor: SwiftUI.UnitPoint.center)
            .rotationEffect(.degrees(v.rotation)).offset(x: v.x, y: v.y).offset(z: v.z).opacity(v.opacity)
    }

    deinit { invoke(context, 0, nil, nil) }
}

public func vsbneweffect(_ context: Int,
        _ invoke: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutablePointer<Double>?) -> Void
) -> UnsafeMutableRawPointer {
    vsbRetain(VSBEffect(context, invoke))
}

@MainActor public func vsbscrollview(_ axes: UnsafeMutableRawPointer,
                                    _ content: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let directions = vsbBorrow(axes, SwiftUI.Axis.Set.self).value
    let view = vsbBorrow(content, SwiftUI.AnyView.self).value
    return vsbRetain(AnyView(SwiftUI.ScrollView(directions) { view }))
}

@MainActor public func vsbscrollindicators(_ axes: UnsafeMutableRawPointer, _ indicators: UInt8,
                                          _ content: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let directions = vsbBorrow(axes, SwiftUI.Axis.Set.self).value
    let view = vsbBorrow(content, SwiftUI.AnyView.self).value
    return vsbRetain(AnyView(SwiftUI.ScrollView(directions, showsIndicators: indicators != 0) { view }))
}

@MainActor public func vsbrows(_ raw: UnsafeMutableRawPointer, _ builder: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let keys = vsbBorrow(raw, [String].self).value
    guard Set(keys).count == keys.count else { return nil }
    let factory = vsbBorrow(builder, VSBPresentationFactory.self).value
    return vsbRetain(AnyView(SwiftUI.ForEach(keys, id: \.self) { key in factory.build(key) }))
}

@MainActor public func vsbstack(_ raw: UnsafeMutableRawPointer, _ specified: UInt8, _ spacing: Double,
                                _ content: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let alignment = vsbBorrow(raw, SwiftUI.HorizontalAlignment.self).value
    let body = vsbBorrow(content, SwiftUI.AnyView.self).value
    return vsbRetain(AnyView(SwiftUI.VStack(alignment: alignment, spacing: specified == 0 ? nil : spacing) { body }))
}
