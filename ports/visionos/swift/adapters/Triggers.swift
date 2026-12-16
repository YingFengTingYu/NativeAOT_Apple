// SwiftUI owns a callback for the lifetime of all copies of the modifier.
private final class VSBTrigger {
    typealias Invoke = @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> Int
    let context: Int
    let invoke: Invoke
    init(_ context: Int, _ invoke: @escaping Invoke) {
        self.context = context
        self.invoke = invoke
    }

    func activity(_ activity: NSUserActivity) {
        _ = invoke(context, 7, Unmanaged.passRetained(activity).toOpaque(), nil)
    }
    func element(_ item: String, _ activity: NSUserActivity) {
        _ = invoke(context, 8, Unmanaged.passRetained(activity).toOpaque(), vsbCopy(item))
    }
    func perform() { _ = invoke(context, 1, nil, nil) }
    func changed(_ before: String, _ after: String) {
        _ = invoke(context, 2, vsbCopy(before), vsbCopy(after))
    }
    func condition(_ before: String, _ after: String) -> Bool {
        invoke(context, 3, vsbCopy(before), vsbCopy(after)) != 0
    }
    @available(visionOS @introduced(SensoryFeedback)@, *)
    private func consume(_ pointer: Int) -> SwiftUI.SensoryFeedback? {
        guard let raw = UnsafeMutableRawPointer(bitPattern: pointer) else { return nil }
        return Unmanaged<VSBStorage<SwiftUI.SensoryFeedback>>.fromOpaque(raw).takeRetainedValue().value
    }
    @available(visionOS @introduced(SensoryFeedback)@, *)
    func feedback() -> SwiftUI.SensoryFeedback? { consume(invoke(context, 4, nil, nil)) }
    @available(visionOS @introduced(SensoryFeedback)@, *)
    func pairFeedback(_ before: String, _ after: String) -> SwiftUI.SensoryFeedback? {
        consume(invoke(context, 5, vsbCopy(before), vsbCopy(after)))
    }

    func edit(_ value: inout SwiftUI.Transaction) {
        // Keep our own strong reference until writeback. The managed wrapper
        // consumes a second reference even if its callback throws.
        let storage = VSBStorage(value)
        if invoke(context, 6, Unmanaged.passRetained(storage).toOpaque(), nil) != 0 {
            value = storage.value
        }
    }
    deinit { _ = invoke(context, 0, nil, nil) }
}

private extension VSBTrigger {
    func changeEnvironment<Value>(_ key: WritableKeyPath<SwiftUI.EnvironmentValues, Value>, _ value: inout Value) {
        // Only the selected value crosses the callback boundary. Keep the input
        // unchanged if managed code fails before completing the assignment.
        let storage = VSBStorage(SwiftUI.EnvironmentValues())
        storage.value[keyPath: key] = value
        if invoke(context, 9, Unmanaged.passRetained(storage).toOpaque(), nil) != 0 {
            value = storage.value[keyPath: key]
        }
    }
}

public func vsbnewtrigger(_ context: Int, _ invoke: @escaping @convention(c)
        (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> Int) -> UnsafeMutableRawPointer {
    vsbRetain(VSBTrigger(context, invoke))
}

public func vsbretaintriggerresult(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    Unmanaged<AnyObject>.fromOpaque(raw).retain().toOpaque()
}
