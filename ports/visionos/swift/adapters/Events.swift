import Combine

private protocol VSBEventSource {
    var source: any RealityKit.EventSource { get }
}

extension VSBStorage: VSBEventSource where Element: RealityKit.EventSource {
    fileprivate var source: any RealityKit.EventSource { value }
}

private func vsbSource(_ raw: UnsafeMutableRawPointer?) -> (any RealityKit.EventSource)? {
    guard let raw else { return nil }
    return (Unmanaged<AnyObject>.fromOpaque(raw).takeUnretainedValue() as! any VSBEventSource).source
}

private func vsbComponent(_ raw: UnsafeMutableRawPointer?) -> (any RealityKit.Component.Type)? {
    raw.map { vsbBorrow($0, (any RealityKit.Component.Type).self).value }
}

public func vsbcomponentname(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbCopy(String(describing: vsbComponent(raw)!))
}

public func vsbcomponentmatches(_ a: UnsafeMutableRawPointer, _ b: UnsafeMutableRawPointer) -> UInt8 {
    ObjectIdentifier(vsbComponent(a)!) == ObjectIdentifier(vsbComponent(b)!) ? 1 : 0
}

public func vsbcomponenttype(_ kind: Int) -> UnsafeMutableRawPointer {
    let type: any RealityKit.Component.Type
    switch kind {
@components@
    default: preconditionFailure("Unknown RealityKit component")
    }
    return vsbRetain(type)
}

private func vsbEventType(_ kind: Int) -> any RealityKit.Event.Type {
    switch kind {
@events@
    default: preconditionFailure("Unknown RealityKit event")
    }
}

// The native subscription owns this sink. The framework and any enqueued
// callbacks retain it weakly, so cancelling cuts off pending deliveries too.
private final class VSBEventSink {
    let context: Int
    let deliver: @convention(c) (Int, UnsafeMutableRawPointer?) -> Void

    init(_ context: Int, _ deliver: @escaping @convention(c) (Int, UnsafeMutableRawPointer?) -> Void) {
        self.context = context
        self.deliver = deliver
    }

    func send<E: RealityKit.Event>(_ value: E) {
        if Thread.isMainThread {
            withExtendedLifetime(self) { deliver(context, vsbRetain(value)) }
        } else {
            DispatchQueue.main.async { [weak self] in self?.send(value) }
        }
    }

    deinit { deliver(context, nil) }
}

public func vsbeventsink(_ context: Int,
        _ deliver: @escaping @convention(c) (Int, UnsafeMutableRawPointer?) -> Void) -> UnsafeMutableRawPointer {
    vsbRetain(VSBEventSink(context, deliver))
}

private final class VSBEventRegistration {
    let target: VSBEventSink
    let cancel: () -> Void

    init(_ target: VSBEventSink, _ cancel: @escaping () -> Void) {
        self.target = target
        self.cancel = cancel
    }

    deinit { cancel() }
}

private protocol VSBPublisher {
    func receive(_ sink: VSBEventSink) -> VSBEventRegistration
}

private struct VSBScenePublisher<E: RealityKit.Event>: VSBPublisher {
    let publisher: RealityKit.Scene.Publisher<E>

    func receive(_ sink: VSBEventSink) -> VSBEventRegistration {
        let subscriber = Subscribers.Sink<E, Never>(receiveCompletion: { _ in },
                                                     receiveValue: { [weak sink] value in sink?.send(value) })
        publisher.receive(subscriber: subscriber)
        return VSBEventRegistration(sink, subscriber.cancel)
    }
}

private func vsbStorePublisher<E: RealityKit.Event>(_ value: RealityKit.Scene.Publisher<E>) -> UnsafeMutableRawPointer {
    vsbRetain(VSBScenePublisher(publisher: value) as any VSBPublisher)
}
