public func vsbqueryhas(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(RealityKit.QueryPredicate<RealityKit.Entity>.has(vsbComponent(raw)!))
}

public func vsbquerywhere(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let predicate = vsbBorrow(raw, RealityKit.QueryPredicate<RealityKit.Entity>.self).value
    return vsbRetain(RealityKit.EntityQuery(where: predicate))
}

@MainActor public func vsbperformquery(_ raw: UnsafeMutableRawPointer,
                                       _ query: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let scene = vsbBorrow(raw, RealityKit.Scene.self).value
    return vsbRetain(scene.performQuery(vsbBorrow(query, RealityKit.EntityQuery.self).value))
}

@MainActor public func vsbqueryiterator(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, RealityKit.QueryResult<RealityKit.Entity>.self).value.makeIterator())
}

@MainActor public func vsbquerynext(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbBorrow(raw, RealityKit.QueryResult<RealityKit.Entity>.Iterator.self).value.next().map(vsbRetain)
}
