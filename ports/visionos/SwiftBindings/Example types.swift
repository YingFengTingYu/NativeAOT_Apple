public final class Meter {
    public var value: Int32
    public var label: String?
    public var next: Meter?
    public init(start: Int32) { value = start }
    public func advance(by step: Int32) -> Int32 { value &+= step; return value }
    public static func twice(_ n: Int32) -> Int32 { n &* 2 }
    public func matches(_ other: Meter) -> Bool { value == other.value }
    public func copy(if condition: Bool) -> Meter? { condition ? Meter(start: value) : nil }
}

public final class DelayedMeter: Sendable {
    public let value: Int32
    public init(value: Int32) { self.value = value }
    public func sum(with other: DelayedMeter) async -> Int32 {
        await Task.yield()
        return value &+ other.value
    }
}
