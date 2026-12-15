// The collection owns strong references until ARKit.run has captured the Swift array.
private protocol VSBProviderBox {
    var provider: any ARKit.DataProvider { get }
}

extension VSBStorage: VSBProviderBox where Element: ARKit.DataProvider {
    fileprivate var provider: any ARKit.DataProvider { value }
}

public func vsbproviders() -> UnsafeMutableRawPointer {
    vsbRetain([any ARKit.DataProvider]())
}

public func vsbappendprovider(_ list: UnsafeMutableRawPointer, _ provider: UnsafeMutableRawPointer) -> UInt8 {
    let object = Unmanaged<AnyObject>.fromOpaque(provider).takeUnretainedValue()
    guard let box = object as? any VSBProviderBox else { return 0 }
    vsbBorrow(list, [any ARKit.DataProvider].self).value.append(box.provider)
    return 1
}

public func vsbsessionproviders(_ handle: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    if #available(visionOS @introduced(ARKitSession.dataProviders)@, *) {
        return vsbRetain(vsbBorrow(handle, ARKit.ARKitSession.self).value.dataProviders)
    }
    return nil
}

public func vsbprovidercount(_ list: UnsafeMutableRawPointer) -> Int {
    vsbBorrow(list, [any ARKit.DataProvider].self).value.count
}

public func vsbproviderat(_ list: UnsafeMutableRawPointer, _ index: Int,
                          _ kind: UnsafeMutablePointer<UInt32>) -> UnsafeMutableRawPointer? {
    let provider = vsbBorrow(list, [any ARKit.DataProvider].self).value[index]
@providerTypes@
    kind.pointee = 0
    return nil
}

public func vsbrunsession(_ handle: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer, _ context: Int,
                          _ reply: @escaping @convention(c) (Int, UnsafeMutableRawPointer?, UInt32) -> Void) {
    let session = vsbBorrow(handle, ARKit.ARKitSession.self).value
    let providers = vsbBorrow(list, [any ARKit.DataProvider].self).value
    Task {
        do {
            try await session.run(providers)
            reply(context, nil, 0)
        } catch {
            reply(context, vsbCopy(String(describing: error)), 0)
        }
    }
}

private func vsbpermissions() -> [(UInt32, ARKit.ARKitSession.AuthorizationType)] {
    var values: [(UInt32, ARKit.ARKitSession.AuthorizationType)] = [(0, .handTracking), (1, .worldSensing)]
    if #available(visionOS @introduced(ARKitSession.AuthorizationType.cameraAccess)@, *) {
        values.append((2, .cameraAccess))
    }
    if #available(visionOS @introduced(ARKitSession.AuthorizationType.accessoryTracking)@, *) {
        values.append((3, .accessoryTracking))
    }
    return values
}

private func vsbRequiredPermissions(_ types: [ARKit.ARKitSession.AuthorizationType]) -> UInt32 {
    let supported = vsbpermissions()
    return types.reduce(0) { mask, type in
        guard let index = supported.first(where: { $0.1 == type })?.0 else { return mask | 0x80000000 }
        return mask | (1 << index)
    }
}

public func vsbsupportedpermissions() -> UInt32 {
    vsbpermissions().reduce(0) { $0 | (1 << $1.0) }
}

public func vsbauthorizations(_ handle: UnsafeMutableRawPointer, _ mask: UInt32, _ request: UInt8, _ context: Int,
                              _ reply: @escaping @convention(c) (Int, UnsafeMutableRawPointer?, UInt32) -> Void) {
    let session = vsbBorrow(handle, ARKit.ARKitSession.self).value
    let values = vsbpermissions().filter { mask & (1 << $0.0) != 0 }
    let keys = values.map { $0.1 }
    Task {
        let result = request != 0 ? await session.requestAuthorization(for: keys)
                                  : await session.queryAuthorization(for: keys)
        var bits: UInt32 = 0
        for (index, key) in values {
            guard let value = result[key] else { continue }
            let status: UInt32
            switch value {
            case .allowed: status = 1
            case .denied: status = 2
            case .notDetermined: status = 3
            @unknown default: status = 4
            }
            bits |= status << (index * 8)
        }
        reply(context, nil, bits)
    }
}

public func vsbplanes(_ flags: UInt8) -> UnsafeMutableRawPointer {
    var alignments: [ARKit.PlaneAnchor.Alignment] = []
    if flags & 1 != 0 { alignments.append(.horizontal) }
    if flags & 2 != 0 { alignments.append(.vertical) }
    if #available(visionOS @introduced(PlaneAnchor.Alignment.slanted)@, *), flags & 4 != 0 {
        alignments.append(.slanted)
    }
    return vsbRetain(ARKit.PlaneDetectionProvider(alignments: alignments))
}

public func vsbslantedplanes() -> UInt8 {
    if #available(visionOS @introduced(PlaneAnchor.Alignment.slanted)@, *) { return 1 }
    return 0
}

public func vsbreconstruction(_ classify: UInt8) -> UnsafeMutableRawPointer {
    vsbRetain(ARKit.SceneReconstructionProvider(modes: classify == 0 ? [] : [.classification]))
}

public func vsbproviderstate(_ handle: UnsafeMutableRawPointer) -> UInt8 {
    switch vsbBorrow(handle, ARKit.DataProviderState.self).value {
    case .initialized: return 1
    case .running: return 2
    case .paused: return 3
    case .stopped: return 4
    @unknown default: return 0
    }
}
