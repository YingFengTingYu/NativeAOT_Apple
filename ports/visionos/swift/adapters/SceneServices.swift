@available(visionOS @vsbsceneancestor@, *)
private struct VSBSceneAncestor {
    let space: any Spatial.CoordinateSpace3DFloat
}

@available(visionOS @vsbsceneancestor@, *)
@MainActor public func vsbsceneparent(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let space = vsbBorrow(raw, VSBSceneAncestor.self).value.space
    return space.ancestorSpace.map { vsbRetain(VSBSceneAncestor(space: $0)) }
}

@available(visionOS @vsbsceneancestor@, *)
@MainActor public func vsbsceneparenttransform(_ raw: UnsafeMutableRawPointer, _ single: UInt8) -> UnsafeMutableRawPointer? {
    let space = vsbBorrow(raw, VSBSceneAncestor.self).value.space
    do {
        if single != 0 { return vsbRetain(try space.ancestorFromSpaceTransformFloat()) }
        return vsbRetain(try space.ancestorFromSpaceTransform())
    } catch { return nil }
}

private struct VSBSyncService {
    let value: any RealityKit.SynchronizationService
}

private struct VSBSyncPeer {
    let value: any RealityKit.SynchronizationPeerID
}

@MainActor public func vsbsameprovider(_ raw: UnsafeMutableRawPointer, _ other: UnsafeMutableRawPointer) -> UInt8 {
    vsbBorrow(raw, VSBSyncService.self).value.value === vsbBorrow(other, VSBSyncService.self).value.value ? 1 : 0
}

@MainActor public func vsbsyncentity(_ raw: UnsafeMutableRawPointer, _ id: UInt64) -> UnsafeMutableRawPointer? {
    vsbBorrow(raw, VSBSyncService.self).value.value.entity(for: id).map(vsbRetain)
}

@MainActor public func vsbsyncowner(_ raw: UnsafeMutableRawPointer, _ entity: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let source = vsbBorrow(entity, RealityKit.Entity.self).value
    return vsbBorrow(raw, VSBSyncService.self).value.value.owner(of: source).map { vsbRetain(VSBSyncPeer(value: $0)) }
}

@MainActor public func vsbgiveownership(_ raw: UnsafeMutableRawPointer, _ entity: UnsafeMutableRawPointer,
                                       _ peer: UnsafeMutableRawPointer) -> UInt8 {
    let source = vsbBorrow(entity, RealityKit.Entity.self).value
    let target = vsbBorrow(peer, VSBSyncPeer.self).value.value
    return vsbBorrow(raw, VSBSyncService.self).value.value.giveOwnership(of: source, toPeer: target) ? 1 : 0
}

@available(visionOS @vsbcombineoptions@, *)
private func vsbEmptyWriteOptions() -> RealityKit.Entity.WriteOptions { [] }

// wrapper:vsbsceneancestor
@MainActor public func vsbsceneancestor(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let scene = vsbBorrow(raw, RealityKit.Scene.self).value
    return scene.ancestorSpace.map { vsbRetain(VSBSceneAncestor(space: $0)) }
}

// wrapper:vsbgetsyncservice
@MainActor public func vsbgetsyncservice(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let scene = vsbBorrow(raw, RealityKit.Scene.self).value
    return scene.synchronizationService.map { vsbRetain(VSBSyncService(value: $0)) }
}

// wrapper:vsbsetsyncservice
@MainActor public func vsbsetsyncservice(_ raw: UnsafeMutableRawPointer, _ service: UnsafeMutableRawPointer?) {
    let scene = vsbBorrow(raw, RealityKit.Scene.self).value
    scene.synchronizationService = service.map { vsbBorrow($0, VSBSyncService.self).value.value }
}

// wrapper:vsbcombineoptions
public func vsbcombineoptions(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let options = vsbUnpackArray(raw, RealityKit.Entity.WriteOptions.self)
    var result = vsbEmptyWriteOptions()
    for option in options { result = RealityKit.Entity.WriteOptions(arrayLiteral: result, option) }
    return vsbRetain(result)
}
