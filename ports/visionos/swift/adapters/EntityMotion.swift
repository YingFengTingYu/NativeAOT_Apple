// The runtime tag selects a concrete BindableData conformance. Keep all
// generic values inside Swift, including the padded SIMD3 and Transform.
private struct VSBParameter {
    let base: any RealityKit.BindableData
    var animated: (any RealityKit.BindableData)? = nil
}

private func vsbParameterType(_ kind: UInt8) -> any RealityKit.BindableData.Type {
    switch kind {
    case 0: Float.self
    case 1: Double.self
    case 2: SIMD2<Float>.self
    case 3: SIMD3<Float>.self
    case 4: SIMD4<Float>.self
    case 5: simd_quatf.self
    case 6: RealityKit.Transform.self
    case 7: Bool.self
    case 8: Int.self
    default: String.self
    }
}

public func vsbparameterinput(_ kind: UInt8, _ bytes: UnsafeRawPointer?, _ count: Int,
                              _ transform: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let value: any RealityKit.BindableData
    func lane(_ index: Int) -> Float { bytes!.loadUnaligned(fromByteOffset: index * 4, as: Float.self) }
    switch kind {
    case 0: value = lane(0)
    case 1: value = bytes!.loadUnaligned(as: Double.self)
    case 2: value = SIMD2(lane(0), lane(1))
    case 3: value = SIMD3(lane(0), lane(1), lane(2))
    case 4: value = SIMD4(lane(0), lane(1), lane(2), lane(3))
    case 5: value = simd_quatf(vector: SIMD4(lane(0), lane(1), lane(2), lane(3)))
    case 6: value = vsbBorrow(transform!, RealityKit.Transform.self).value
    case 7: value = bytes!.load(as: UInt8.self) != 0
    case 8: value = bytes!.loadUnaligned(as: Int.self)
    default: value = vsbString(bytes, count)
    }
    return vsbRetain(VSBParameter(base: value))
}

public func vsbparameterpart(_ raw: UnsafeMutableRawPointer, _ animated: UInt8) -> UnsafeMutableRawPointer? {
    let pair = vsbBorrow(raw, VSBParameter.self).value
    guard let value = animated != 0 ? pair.animated : pair.base else { return nil }
    func pack<T: BitwiseCopyable>(_ items: T...) -> UnsafeMutableRawPointer {
        vsbCopyValues(items, MemoryLayout<T>.stride) { $1.storeBytes(of: $0, as: T.self) }
    }
    switch value {
    case let v as Float: return pack(v)
    case let v as Double: return pack(v)
    case let v as SIMD2<Float>: return pack(v.x, v.y)
    case let v as SIMD3<Float>: return pack(v.x, v.y, v.z)
    case let v as SIMD4<Float>: return pack(v.x, v.y, v.z, v.w)
    case let v as simd_quatf: return pack(v.vector.x, v.vector.y, v.vector.z, v.vector.w)
    case let v as RealityKit.Transform: return vsbRetain(v)
    case let v as Bool: return pack(UInt8(v ? 1 : 0))
    case let v as Int: return pack(v)
    case let v as String: return vsbCopy(v)
    default: return nil
    }
}

// wrapper:vsbparamget
@MainActor public func vsbparamget(_ raw: UnsafeMutableRawPointer, _ name: UnsafeRawPointer?,
                                   _ length: Int, _ kind: UInt8) -> UnsafeMutableRawPointer? {
    func read<T: RealityKit.BindableData>(_ type: T.Type) -> UnsafeMutableRawPointer? {
        let parameters = vsbBorrow(raw, RealityKit.Entity.ParameterSet.self).value
        guard let value = parameters[vsbString(name, length), type] else { return nil }
        return vsbRetain(VSBParameter(base: value.baseValue, animated: value.animatedValue))
    }
    return read(vsbParameterType(kind))
}

// wrapper:vsbparamset
@MainActor public func vsbparamset(_ raw: UnsafeMutableRawPointer, _ name: UnsafeRawPointer?,
                                   _ length: Int, _ kind: UInt8, _ base: UnsafeMutableRawPointer?,
                                   _ animated: UnsafeMutableRawPointer?) {
    func write<T: RealityKit.BindableData>(_ type: T.Type) {
        let parameters = vsbBorrow(raw, RealityKit.Entity.ParameterSet.self)
        let value = base.map { pointer in
            let first = vsbBorrow(pointer, VSBParameter.self).value.base as! T
            let second = animated.map { vsbBorrow($0, VSBParameter.self).value.base as! T }
            return RealityKit.BindableValue(first, animatedValue: second)
        }
        parameters.value[vsbString(name, length), type] = value
    }
    write(vsbParameterType(kind))
}

// wrapper:vsbmovecharacter
@MainActor public func vsbmovecharacter(_ raw: UnsafeMutableRawPointer, _ x: Float, _ y: Float, _ z: Float,
                                        _ deltaTime: Float, _ reference: UnsafeMutableRawPointer?,
                                        _ action: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let entity = vsbBorrow(raw, RealityKit.Entity.self).value
    let relativeTo = reference.map { vsbBorrow($0, RealityKit.Entity.self).value }
    let handler: ((RealityKit.CharacterControllerComponent.Collision) -> Void)? = action.map {
        let target = vsbBorrow($0, VSBViewAction.self).value
        return { target.forward(vsbRetain($0)) }
    }
    return vsbRetain(entity.moveCharacter(by: SIMD3(x, y, z), deltaTime: deltaTime,
                                          relativeTo: relativeTo, collisionHandler: handler))
}
