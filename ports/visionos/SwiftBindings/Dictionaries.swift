public func translations(_ values: [String: String]) -> [String: String] { values }

public func delayedMap(_ values: [String: DelayedMeter]?) async -> [String: DelayedMeter]? {
    await Task.yield()
    return values
}
