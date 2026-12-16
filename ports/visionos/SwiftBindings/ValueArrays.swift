import Foundation
import simd

public func orderedIDs(_ values: [UUID]) -> [UUID] {
    Array(values.reversed()) + [UUID(uuidString: "12345678-ABCD-1122-3344-5566778899AA")!]
}

public func firstID(_ values: [UUID]) -> String? {
    values.first?.uuidString
}

public func rotatedPoints(_ values: [SIMD3<Float>]) -> [SIMD3<Float>] {
    values.map { SIMD3($0.y, -$0.z, $0.x) }
}

public func transformedPoint(_ point: SIMD3<Float>?, by transform: simd_float4x4?) -> SIMD3<Float>? {
    guard let point else { return nil }
    guard let transform else { return point }
    let projected = transform * SIMD4(point, 1)
    return SIMD3(projected.x, projected.y, projected.z)
}

public func transformRows(_ values: [simd_float4x4]) -> [simd_float4] {
    values.map { $0.columns.3 }
}

public func swapColumns(_ value: simd_float3x3) -> simd_float3x3 {
    simd_float3x3(columns: (value.columns.2, value.columns.0, value.columns.1))
}
