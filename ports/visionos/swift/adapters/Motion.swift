private struct VSBMotionValue: Sendable {
    var opacity: Double
    var scale: Double
    var x: Double
    var y: Double
    var degrees: Double
}

private struct VSBMotionFrame: Sendable {
    let duration: Double
    let value: VSBMotionValue
}

// SwiftUI may evaluate @Sendable content off the main thread. Only the latest
// sample and its sequence number are mutable, and they are read as a pair.
private final class VSBMotionSequence: @unchecked Sendable {
    let frames: [VSBMotionFrame]
    private let lock = NSLock()
    private var count = 0
    private var latest: VSBMotionValue?

    init(_ data: UnsafePointer<Double>, _ length: Int) {
        frames = (0..<length).map { index in
            let p = data.advanced(by: index * 6)
            return VSBMotionFrame(duration: p[0], value: .init(opacity: p[1], scale: p[2], x: p[3], y: p[4], degrees: p[5]))
        }
    }

    func apply<Content: View>(_ content: Content, _ value: VSBMotionValue) -> some View {
        lock.lock()
        count &+= 1
        latest = value
        lock.unlock()
        return content.opacity(value.opacity).scaleEffect(value.scale)
            .rotationEffect(.degrees(value.degrees)).offset(x: value.x, y: value.y)
    }

    func read(_ output: UnsafeMutablePointer<Double>) -> Int {
        lock.lock()
        defer { lock.unlock() }
        if let latest {
            output[0] = latest.opacity
            output[1] = latest.scale
            output[2] = latest.x
            output[3] = latest.y
            output[4] = latest.degrees
        }
        return count
    }

    @KeyframesBuilder<VSBMotionValue>
    func keyframes() -> some Keyframes<VSBMotionValue> {
        KeyframeTrack(\.opacity) {
            for frame in frames.dropFirst() { LinearKeyframe(frame.value.opacity, duration: frame.duration) }
        }
        KeyframeTrack(\.scale) {
            for frame in frames.dropFirst() { LinearKeyframe(frame.value.scale, duration: frame.duration) }
        }
        KeyframeTrack(\.x) {
            for frame in frames.dropFirst() { LinearKeyframe(frame.value.x, duration: frame.duration) }
        }
        KeyframeTrack(\.y) {
            for frame in frames.dropFirst() { LinearKeyframe(frame.value.y, duration: frame.duration) }
        }
        KeyframeTrack(\.degrees) {
            for frame in frames.dropFirst() { LinearKeyframe(frame.value.degrees, duration: frame.duration) }
        }
    }
}

public func vsbnewmotion(_ data: UnsafePointer<Double>, _ count: Int) -> UnsafeMutableRawPointer {
    vsbRetain(VSBMotionSequence(data, count))
}

public func vsbreadmotion(_ raw: UnsafeMutableRawPointer, _ output: UnsafeMutablePointer<Double>) -> Int {
    vsbBorrow(raw, VSBMotionSequence.self).value.read(output)
}

// wrapper:vsbkeyframeanimator
@MainActor public func vsbkeyframeanimator(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer,
                                           _ repeating: UInt8) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let sequence = vsbBorrow(raw, VSBMotionSequence.self).value
    let content = view.keyframeAnimator(initialValue: sequence.frames[0].value, repeating: repeating != 0) {
        sequence.apply($0, $1)
    } keyframes: { _ in sequence.keyframes() }
    return vsbRetain(AnyView(content))
}

// wrapper:vsbkeyframeanimatortrigger
@MainActor public func vsbkeyframeanimatortrigger(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer,
                                                  _ trigger: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let sequence = vsbBorrow(raw, VSBMotionSequence.self).value
    let state = vsbBorrow(trigger, VSBBoolState.self).value
    return vsbRetain(AnyView(VSBBoundContent(state: state) { binding in
        AnyView(view.keyframeAnimator(initialValue: sequence.frames[0].value, trigger: binding.wrappedValue) {
            sequence.apply($0, $1)
        } keyframes: { _ in sequence.keyframes() })
    }))
}

// wrapper:vsbphaseanimator
@MainActor public func vsbphaseanimator(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let sequence = vsbBorrow(raw, VSBMotionSequence.self).value
    let content = view.phaseAnimator(sequence.frames.indices) { content, index in
        sequence.apply(content, sequence.frames[index].value)
    } animation: { .linear(duration: sequence.frames[$0].duration) }
    return vsbRetain(AnyView(content))
}

// wrapper:vsbphaseanimatortrigger
@MainActor public func vsbphaseanimatortrigger(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer,
                                               _ trigger: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let sequence = vsbBorrow(raw, VSBMotionSequence.self).value
    let state = vsbBorrow(trigger, VSBBoolState.self).value
    return vsbRetain(AnyView(VSBBoundContent(state: state) { binding in
        AnyView(view.phaseAnimator(sequence.frames.indices, trigger: binding.wrappedValue) { content, index in
            sequence.apply(content, sequence.frames[index].value)
        } animation: { .linear(duration: sequence.frames[$0].duration) })
    }))
}

// wrapper:vsbmatchedtransitionsource
@MainActor public func vsbmatchedtransitionsource(_ me: UnsafeMutableRawPointer, _ data: UnsafeRawPointer?, _ count: Int,
                                                  _ space: UnsafeMutableRawPointer, _ background: UnsafeMutableRawPointer,
                                                  _ shadow: UnsafeMutableRawPointer, _ corner: Double, _ radius: Double,
                                                  _ x: Double, _ y: Double) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let scope = vsbBorrow(space, SwiftUI.Namespace.ID.self).value
    let fill = vsbBorrow(background, SwiftUI.Color.self).value
    let tint = vsbBorrow(shadow, SwiftUI.Color.self).value
    return vsbRetain(AnyView(view.matchedTransitionSource(id: vsbString(data, count), in: scope) {
        $0.background(fill).clipShape(RoundedRectangle(cornerRadius: corner))
            .shadow(color: tint, radius: radius, x: x, y: y)
    }))
}
