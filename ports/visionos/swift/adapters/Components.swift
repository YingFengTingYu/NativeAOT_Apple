// Components retain their Swift representation. A value read from a set can
// be written back even when the component came from an app or a newer SDK.
private protocol VSBComponentBox {
    var component: any RealityKit.Component { get }
}

extension VSBStorage: VSBComponentBox where Element: RealityKit.Component {
    fileprivate var component: any RealityKit.Component { value }
}

private final class VSBAnyComponent: VSBComponentBox {
    let component: any RealityKit.Component
    init(_ value: any RealityKit.Component) { component = value }
}

private func vsbUnboxComponent(_ raw: UnsafeMutableRawPointer) -> any RealityKit.Component {
    (Unmanaged<AnyObject>.fromOpaque(raw).takeUnretainedValue() as! any VSBComponentBox).component
}

private func vsbBoxComponent(_ value: any RealityKit.Component) -> UnsafeMutableRawPointer {
    Unmanaged.passRetained(VSBAnyComponent(value)).toOpaque()
}

@MainActor public func vsbcomponentcopy(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbBoxComponent(vsbUnboxComponent(raw))
}

@MainActor public func vsbcomponentkind(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let kind: any RealityKit.Component.Type = Swift.type(of: vsbUnboxComponent(raw))
    return vsbRetain(kind)
}

@MainActor public func vsbcomponentcast(_ raw: UnsafeMutableRawPointer,
                                       _ kind: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    func copy<C: RealityKit.Component>(_ value: C) -> UnsafeMutableRawPointer { vsbRetain(value) }
    let value = vsbUnboxComponent(raw)
    guard ObjectIdentifier(Swift.type(of: value)) == ObjectIdentifier(vsbComponent(kind)!) else { return nil }
    return copy(value)
}

@MainActor public func vsbcomponentlist() -> UnsafeMutableRawPointer {
    vsbRetain([any RealityKit.Component]())
}

@MainActor public func vsbcomponentappend(_ raw: UnsafeMutableRawPointer, _ item: UnsafeMutableRawPointer) {
    vsbBorrow(raw, [any RealityKit.Component].self).value.append(vsbUnboxComponent(item))
}

@MainActor public func vsbcomphas(_ raw: UnsafeMutableRawPointer, _ type: UnsafeMutableRawPointer) -> UInt8 {
    vsbBorrow(raw, Entity.ComponentSet.self).value.has(vsbComponent(type)!) ? 1 : 0
}

@MainActor public func vsbcompremove(_ raw: UnsafeMutableRawPointer, _ type: UnsafeMutableRawPointer) {
    vsbBorrow(raw, Entity.ComponentSet.self).value.remove(vsbComponent(type)!)
}

@MainActor public func vsbcompset(_ raw: UnsafeMutableRawPointer, _ item: UnsafeMutableRawPointer) {
    func insert<C: RealityKit.Component>(_ component: C) {
        vsbBorrow(raw, Entity.ComponentSet.self).value.set(component)
    }
    insert(vsbUnboxComponent(item))
}

@MainActor public func vsbcompsetanimated(_ raw: UnsafeMutableRawPointer, _ item: UnsafeMutableRawPointer) -> UInt8 {
    func insert<C: RealityKit._ImplicitlyAnimatableBuiltinComponent>(_ component: C) {
        vsbBorrow(raw, Entity.ComponentSet.self).value.set(component)
    }
    guard let component = vsbUnboxComponent(item) as? any RealityKit._ImplicitlyAnimatableBuiltinComponent else { return 0 }
    insert(component)
    return 1
}

@MainActor public func vsbcompsetlist(_ raw: UnsafeMutableRawPointer, _ list: UnsafeMutableRawPointer) {
    vsbBorrow(raw, Entity.ComponentSet.self).value.set(vsbBorrow(list, [any RealityKit.Component].self).value)
}

@MainActor public func vsbcompget(_ raw: UnsafeMutableRawPointer,
                                  _ type: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    // Suppress implicit existential opening. Without the cast Swift selects
    // the generic subscript and changes overload with the deployment target.
    let set = vsbBorrow(raw, Entity.ComponentSet.self).value
    return set[vsbComponent(type)! as any RealityKit.Component.Type].map(vsbBoxComponent)
}

@MainActor public func vsbcompput(_ raw: UnsafeMutableRawPointer, _ type: UnsafeMutableRawPointer,
                                  _ item: UnsafeMutableRawPointer?) -> UInt8 {
    let key = vsbComponent(type)!
    let value = item.map(vsbUnboxComponent)
    if let value, ObjectIdentifier(Swift.type(of: value)) != ObjectIdentifier(key) { return 0 }
    vsbBorrow(raw, Entity.ComponentSet.self).value[key] = value
    return 1
}

@MainActor public func vsbcompnext(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbBorrow(raw, Entity.ComponentSet.Iterator.self).value.next().map(vsbBoxComponent)
}

@MainActor public func vsbcompat(_ raw: UnsafeMutableRawPointer,
                                 _ position: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let list = vsbBorrow(raw, Entity.ComponentSet.self).value
    let index = vsbBorrow(position, Entity.ComponentSet.Index.self).value
    guard index >= list.startIndex, index < list.endIndex else { return nil }
    return vsbBoxComponent(list[index])
}

@MainActor public func vsbcompindexat(_ raw: UnsafeMutableRawPointer,
                                      _ position: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let list = vsbBorrow(raw, Entity.ComponentSet.Indices.self).value
    let index = vsbBorrow(position, Entity.ComponentSet.Index.self).value
    guard index >= list.startIndex, index < list.endIndex else { return nil }
    return vsbRetain(list[index])
}

@MainActor public func vsbcompslice(_ raw: UnsafeMutableRawPointer, _ first: UnsafeMutableRawPointer,
                                    _ end: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let list = vsbBorrow(raw, Entity.ComponentSet.Indices.self).value
    let i = vsbBorrow(first, Entity.ComponentSet.Index.self).value
    let j = vsbBorrow(end, Entity.ComponentSet.Index.self).value
    guard i >= list.startIndex, i <= j, j <= list.endIndex else { return nil }
    return vsbRetain(list[i..<j])
}

@MainActor public func vsbcompadvance(_ raw: UnsafeMutableRawPointer, _ position: UnsafeMutableRawPointer) -> UInt8 {
    let list = vsbBorrow(raw, Entity.ComponentSet.self).value
    let index = vsbBorrow(position, Entity.ComponentSet.Index.self)
    guard index.value >= list.startIndex, index.value < list.endIndex else { return 0 }
    list.formIndex(after: &index.value)
    return 1
}

@MainActor public func vsbcompindexadvance(_ raw: UnsafeMutableRawPointer, _ position: UnsafeMutableRawPointer) -> UInt8 {
    let list = vsbBorrow(raw, Entity.ComponentSet.Indices.self).value
    let index = vsbBorrow(position, Entity.ComponentSet.Index.self)
    guard index.value >= list.startIndex, index.value < list.endIndex else { return 0 }
    list.formIndex(after: &index.value)
    return 1
}
