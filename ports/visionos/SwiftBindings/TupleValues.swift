public struct TupleValues {
    private var reads: Int32 = 0
    public init() {}
    public var limits: (Float, Float)?
    public var count: Int32 { reads }

    public mutating func next() -> (left: Meter?, right: Meter?) {
        reads += 1
        let value = Meter(start: reads)
        return (value, reads == 1 ? nil : value)
    }
}
