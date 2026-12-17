private protocol VSBTrackedAnchor {
    var anchor: any ARKit.Anchor { get }
}

extension VSBStorage: VSBTrackedAnchor where Element: ARKit.Anchor {
    fileprivate var anchor: any ARKit.Anchor { value }
}

public func vsbhastrackedanchors() -> UInt8 {
#if targetEnvironment(simulator)
    return 0
#else
    return 1
#endif
}

// wrapper:vsbtrackedanchor
@MainActor public func vsbtrackedanchor(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
#if targetEnvironment(simulator)
    return nil
#else
    let storage = Unmanaged<AnyObject>.fromOpaque(raw).takeUnretainedValue() as! any VSBTrackedAnchor
    return vsbRetain(RealityKit.AnchorEntity(storage.anchor))
#endif
}
