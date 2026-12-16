public func orderedIndices(_ values: [UInt16]) -> [UInt16] {
    Array(values.reversed())
}

public func selectedPoints(_ positions: [SIMD3<Float>], indices: [UInt16]) async -> [SIMD3<Float>] {
    await Task.yield()
    return indices.map { positions[Int($0)] }
}

public func delayedSamples(_ values: [Double]) async -> [Double] {
    await Task.yield()
    return values
}
