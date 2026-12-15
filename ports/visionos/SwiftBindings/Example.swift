public func add(_ left: Int32, to right: Int32) -> Int32 { left &+ right }
public func optionalDouble(_ value: Double?) -> Double? { value }
public func optionalBool(_ value: Bool?) -> Bool? { value }
public func optionalInteger(_ value: Int?) -> Int? { value }
public func meters(_ values: [Meter]?) -> [Meter]? { values }
public func delayedList(_ values: [DelayedMeter], fail: Bool) async throws -> [DelayedMeter]? {
    await Task.yield()
    if fail { throw Trouble.failed }
    return values.isEmpty ? nil : values
}
public func delayedObject(_ value: DelayedMeter?) async -> DelayedMeter? {
    await Task.yield()
    return value
}

public func zoom(_ x: Double) -> Double { x * 2 }
public func greet(_ name: String) -> String { "Hello " + name }

private enum Trouble: Error { case failed }

public func ratio(_ a: Int, _ b: Int) throws -> Int {
    guard b != 0 else { throw Trouble.failed }
    return a / b
}

// These must never become callable from the generated C# surface.
public func identity<T>(_ value: T) -> T { value }
@available(visionOS, unavailable)
public func hidden() {}
func internalOnly() {}

public func later(_ value: Int32) async -> Int32 {
    await Task.yield()
    return value &+ 7
}

public func echo(_ text: String, fail: Bool) async throws -> String {
    await Task.yield()
    if fail { throw Trouble.failed }
    return text
}

public func waitForTurn() async { await Task.yield() }
