private struct VSBSpatialAction {
    let invoke: @MainActor (SwiftUI.SpatialEventCollection) -> Void
}

private final class VSBSpatialListener {
    let context: Int
    let invoke: @convention(c) (Int, UnsafeMutableRawPointer?) -> Void

    init(_ context: Int, _ invoke: @escaping @convention(c) (Int, UnsafeMutableRawPointer?) -> Void) {
        self.context = context
        self.invoke = invoke
    }

    deinit { invoke(context, nil) }
}

@MainActor public func vsbnewspatialaction(_ context: Int,
        _ invoke: @escaping @convention(c) (Int, UnsafeMutableRawPointer?) -> Void) -> UnsafeMutableRawPointer {
    let listener = VSBSpatialListener(context, invoke)
    return vsbRetain(VSBSpatialAction { events in listener.invoke(listener.context, vsbRetain(events)) })
}

@MainActor public func vsbinvokespatialaction(_ raw: UnsafeMutableRawPointer, _ events: UnsafeMutableRawPointer) {
    let callback = vsbBorrow(raw, VSBSpatialAction.self).value
    callback.invoke(vsbBorrow(events, SwiftUI.SpatialEventCollection.self).value)
}

public func vsbcopyspatialevents(_ events: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(events, SwiftUI.SpatialEventCollection.self).value)
}

// wrapper:vsbspatialworld
public func vsbspatialworld() -> UnsafeMutableRawPointer {
    vsbRetain(Spatial.WorldReferenceCoordinateSpace.worldReference)
}

// wrapper:vsbspatialgesture
public func vsbspatialgesture(_ space: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let world = vsbBorrow(space, Spatial.WorldReferenceCoordinateSpace.self).value
    return vsbRetain(SwiftUI.SpatialEventGesture(coordinateSpace3D: world))
}

// wrapper:vsbspatialposition
public func vsbspatialposition(_ raw: UnsafeMutableRawPointer, _ key: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let events = vsbBorrow(raw, SwiftUI.SpatialEventCollection.self).value
    let index = vsbBorrow(key, SwiftUI.SpatialEventCollection.Index.self).value
    guard events.indices.contains(index) else { return nil }
    return vsbRetain(events[index])
}

// wrapper:vsbspatiallookup
public func vsbspatiallookup(_ raw: UnsafeMutableRawPointer, _ key: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let events = vsbBorrow(raw, SwiftUI.SpatialEventCollection.self).value
    return events[vsbBorrow(key, SwiftUI.SpatialEventCollection.Event.ID.self).value].map(vsbRetain)
}

// wrapper:vsbspatialtarget
public func vsbspatialtarget(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbBorrow(raw, SwiftUI.SpatialEventCollection.Event.self).value.targetedEntity.map(vsbRetain)
}

// wrapper:vsbsetspatialtarget
public func vsbsetspatialtarget(_ raw: UnsafeMutableRawPointer, _ target: UnsafeMutableRawPointer?) {
    let event = vsbBorrow(raw, SwiftUI.SpatialEventCollection.Event.self)
    event.value.targetedEntity = target.map { vsbBorrow($0, RealityKit.Entity.self).value }
}

// wrapper:vsbspatialarea
public func vsbspatialarea(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, SwiftUI.SpatialEventCollection.Event.self).value.trackingAreaIdentifier)
}

// wrapper:vsbgetspatialaction
@MainActor public func vsbgetspatialaction(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let current = vsbBorrow(raw, VSBLayerContext.self).value.renderer.onSpatialEvent
    return vsbRetain(VSBSpatialAction { current($0) })
}

// wrapper:vsbsetspatialaction
@MainActor public func vsbsetspatialaction(_ raw: UnsafeMutableRawPointer, _ action: UnsafeMutableRawPointer) {
    let callback = vsbBorrow(action, VSBSpatialAction.self).value
    vsbBorrow(raw, VSBLayerContext.self).value.renderer.onSpatialEvent = callback.invoke
}
