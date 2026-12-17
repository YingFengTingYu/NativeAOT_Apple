// HasAnchoring is a class-bound protocol. A user-defined Entity subclass
// can conform without being an AnchorEntity. Keep its actual identity.
private struct VSBAnchoringReference {
    let value: any RealityKit.HasAnchoring
}

@MainActor private func vsbAnchoring(_ raw: UnsafeMutableRawPointer) -> any RealityKit.HasAnchoring {
    vsbBorrow(raw, VSBAnchoringReference.self).value.value
}

@MainActor private func vsbAnchoringList(_ raw: UnsafeMutableRawPointer) -> [any RealityKit.HasAnchoring] {
    vsbUnpackArray(raw, VSBAnchoringReference.self).map { $0.value }
}

@MainActor public func vsbtryanchoring(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    guard let anchor = vsbBorrow(raw, RealityKit.Entity.self).value as? any RealityKit.HasAnchoring else { return nil }
    return vsbRetain(VSBAnchoringReference(value: anchor))
}

@MainActor public func vsbanchoringentity(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbAnchoring(raw) as RealityKit.Entity)
}

@MainActor public func vsbrootanchors(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let roots = vsbBorrow(raw, RealityKit.RealityViewContent.self).value.entities
    let anchors = roots.compactMap { ($0 as? any RealityKit.HasAnchoring).map { VSBAnchoringReference(value: $0) } }
    return vsbPackArray(anchors)
}

@MainActor public func vsbanchornext(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbBorrow(raw, RealityKit.Scene.AnchorCollection.Iterator.self).value.next().map {
        vsbRetain(VSBAnchoringReference(value: $0))
    }
}

// wrapper:vsbanchorat
@MainActor public func vsbanchorat(_ raw: UnsafeMutableRawPointer, _ index: Int) -> UnsafeMutableRawPointer? {
    let anchors = vsbBorrow(raw, RealityKit.Scene.AnchorCollection.self).value
    guard anchors.startIndex <= index, index < anchors.endIndex else { return nil }
    return vsbRetain(VSBAnchoringReference(value: anchors[index]))
}

// wrapper:vsbanchorset
@MainActor public func vsbanchorset(_ raw: UnsafeMutableRawPointer, _ index: Int,
                                   _ value: UnsafeMutableRawPointer) -> UInt8 {
    let anchors = vsbBorrow(raw, RealityKit.Scene.AnchorCollection.self)
    guard anchors.value.startIndex <= index, index < anchors.value.endIndex else { return 0 }
    anchors.value[index] = vsbAnchoring(value)
    return 1
}

// wrapper:vsbanchorappend
@MainActor public func vsbanchorappend(_ raw: UnsafeMutableRawPointer, _ value: UnsafeMutableRawPointer) {
    vsbBorrow(raw, RealityKit.Scene.AnchorCollection.self).value.append(vsbAnchoring(value))
}

// wrapper:vsbanchorarray
@MainActor public func vsbanchorarray(_ raw: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer) {
    vsbBorrow(raw, RealityKit.Scene.AnchorCollection.self).value.append(contentsOf: vsbAnchoringList(list))
}

// wrapper:vsbanchorsequence
@MainActor public func vsbanchorsequence(_ raw: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer) {
    let sequence = AnySequence(vsbUnpackArray(list, RealityKit.AnchorEntity.self))
    vsbBorrow(raw, RealityKit.Scene.AnchorCollection.self).value.append(contentsOf: sequence)
}

// wrapper:vsbanchorremove
@MainActor public func vsbanchorremove(_ raw: UnsafeMutableRawPointer, _ value: UnsafeMutableRawPointer) {
    vsbBorrow(raw, RealityKit.Scene.AnchorCollection.self).value.remove(vsbAnchoring(value))
}

// wrapper:vsbanchorreplace
@MainActor public func vsbanchorreplace(_ raw: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer) {
    vsbBorrow(raw, RealityKit.Scene.AnchorCollection.self).value.replaceAll(vsbAnchoringList(list))
}

// wrapper:vsbanchorreplaceall
@MainActor public func vsbanchorreplaceall(_ raw: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer) {
    let sequence = AnySequence(vsbUnpackArray(list, RealityKit.AnchorEntity.self))
    vsbBorrow(raw, RealityKit.Scene.AnchorCollection.self).value.replaceAll(sequence)
}

// wrapper:vsbsceneanchoriterator
@MainActor public func vsbsceneanchoriterator(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, RealityKit.Scene.AnchorCollection.self).value.makeIterator())
}
