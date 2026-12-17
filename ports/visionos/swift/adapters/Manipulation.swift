@available(visionOS @vsbmanipulable@, *)
private struct VSBManipulation {
    let operations: Manipulable.Operation.Set
    let inertia: Manipulable.Inertia
    let enabled: Bool
    let handler: VSBViewAction?
    let changed: ((Manipulable.Event) -> Void)?

    init(_ set: UnsafeMutableRawPointer, _ mode: UnsafeMutableRawPointer, _ enabled: UInt8, _ raw: UnsafeMutableRawPointer?) {
        self.operations = vsbBorrow(set, Manipulable.Operation.Set.self).value
        self.inertia = vsbBorrow(mode, Manipulable.Inertia.self).value
        self.enabled = enabled != 0
        let target = raw.map { vsbBorrow($0, VSBViewAction.self).value }
        self.handler = target
        self.changed = target.map { action in
            { [weak action] event in action?.forward(vsbRetain(event)) }
        }
    }
}

@available(visionOS @vsbmanipulable@, *)
public func vsbmanipulationphase(_ raw: UnsafeMutableRawPointer) -> UInt8 {
    switch vsbBorrow(raw, SwiftUI.Manipulable.Event.self).value.phase {
    case .active: return 1
    case .ended: return 2
    case .failed: return 3
    @unknown default: return 0
    }
}

// wrapper:vsbmanipulable
@MainActor public func vsbmanipulable(_ me: UnsafeMutableRawPointer, _ space: UnsafeMutableRawPointer,
                                      _ set: UnsafeMutableRawPointer, _ mode: UnsafeMutableRawPointer,
                                      _ enabled: UInt8, _ raw: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let options = VSBManipulation(set, mode, enabled, raw)
    func apply<Space: CoordinateSpaceProtocol>(_ coordinates: Space) -> AnyView {
        let result = view.manipulable(coordinateSpace: coordinates, operations: options.operations,
                                      inertia: options.inertia, isEnabled: options.enabled, onChanged: options.changed)
        return AnyView(VSBActionLifetime(handler: options.handler, content: result))
    }
    return vsbRetain(apply(vsbCoordinateSpaceProtocol(space)))
}

// wrapper:vsbmanipulabletransform
@MainActor public func vsbmanipulabletransform(_ me: UnsafeMutableRawPointer, _ input: UnsafeMutableRawPointer,
                                               _ space: UnsafeMutableRawPointer, _ set: UnsafeMutableRawPointer,
                                               _ mode: UnsafeMutableRawPointer, _ enabled: UInt8,
                                               _ raw: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let options = VSBManipulation(set, mode, enabled, raw)
    let state = vsbBorrow(input, VSBObservedState<Spatial.AffineTransform3D>.self).value
    func apply<Space: CoordinateSpaceProtocol>(_ coordinates: Space) -> AnyView {
        AnyView(VSBBoundContent(state: state) { binding in
            let result = view.manipulable(transform: binding, coordinateSpace: coordinates, operations: options.operations,
                                          inertia: options.inertia, isEnabled: options.enabled, onChanged: options.changed)
            return AnyView(VSBActionLifetime(handler: options.handler, content: result))
        })
    }
    return vsbRetain(apply(vsbCoordinateSpaceProtocol(space)))
}

// wrapper:vsbmanipulationgesture
@MainActor public func vsbmanipulationgesture(_ me: UnsafeMutableRawPointer, _ input: UnsafeMutableRawPointer,
                                              _ space: UnsafeMutableRawPointer, _ set: UnsafeMutableRawPointer,
                                              _ mode: UnsafeMutableRawPointer, _ enabled: UInt8,
                                              _ raw: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let options = VSBManipulation(set, mode, enabled, raw)
    let state = vsbBorrow(input, VSBObservedState<SwiftUI.Manipulable.GestureState>.self).value
    func apply<Space: CoordinateSpaceProtocol>(_ coordinates: Space) -> AnyView {
        AnyView(VSBBoundContent(state: state) { binding in
            let result = view.manipulationGesture(updating: binding, coordinateSpace: coordinates,
                                                 operations: options.operations, inertia: options.inertia,
                                                 isEnabled: options.enabled, onChanged: options.changed)
            return AnyView(VSBActionLifetime(handler: options.handler, content: result))
        })
    }
    return vsbRetain(apply(vsbCoordinateSpaceProtocol(space)))
}
