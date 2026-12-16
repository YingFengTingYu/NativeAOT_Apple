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

extension Meter {
    public struct Sample: Sendable {
        public enum Unit: Sendable { case meters, centimeters }
        public let count: Int32
        public var unit: Meter.Sample.Unit
        public init(count: Int32, unit: Meter.Sample.Unit) {
            self.count = count
            self.unit = unit
        }
        public var meters: Double { unit == .meters ? Double(count) : Double(count) / 100 }
    }
    public static func readings(_ values: [Meter.Sample]?) async -> [Meter.Sample]? {
        await Task.yield()
        return values
    }
}

// Names used by the host's focus adapters remain available to app modules.
public struct FocusObject {
    public let value: Int32
    public init(_ value: Int32) { self.value = value }
}

public struct FocusModel {
    public let item: FocusObject?
    public init(_ item: FocusObject?) { self.item = item }
}

public func echoFocus(_ model: FocusModel?) -> FocusModel? { model }
