private final class VSBPlacementBuilder {
    typealias Callback = @convention(c) (Int, UnsafeMutableRawPointer?, Int, UnsafeMutablePointer<Int>?, UnsafeMutablePointer<Double>?) -> UInt8
    let token: Int
    let invoke: Callback

    init(_ token: Int, _ invoke: @escaping Callback) {
        self.token = token
        self.invoke = invoke
    }

    deinit { _ = invoke(token, nil, 0, nil, nil) }
}

public func vsbnewplacementbuilder(_ token: Int,
        _ invoke: @escaping @convention(c) (Int, UnsafeMutableRawPointer?, Int, UnsafeMutablePointer<Int>?, UnsafeMutablePointer<Double>?) -> UInt8) -> UnsafeMutableRawPointer {
    vsbRetain(VSBPlacementBuilder(token, invoke))
}

@available(visionOS @minimum@, *)
private final class VSBPlacementRequest {
    let root: WindowLayoutRoot
    let windows: [WindowProxy]
    init(_ root: WindowLayoutRoot, _ context: WindowPlacementContext) {
        self.root = root
        self.windows = context.windows
    }

    static func read(_ raw: UnsafeMutableRawPointer) -> VSBPlacementRequest {
        Unmanaged<VSBPlacementRequest>.fromOpaque(raw).takeUnretainedValue()
    }

    func resolve(_ handler: VSBPlacementBuilder) -> SwiftUI.WindowPlacement {
        var relative = 0
        var dimensions = [Double](repeating: .nan, count: 3)
        let kind = withExtendedLifetime(self) {
            handler.invoke(handler.token, Unmanaged.passUnretained(self).toOpaque(), windows.count, &relative, &dimensions)
        }
        var position: WindowPlacement.Position?
        if kind == 1 { position = .utilityPanel }
        if windows.indices.contains(relative) {
            let window = windows[relative]
            switch kind {
            case 2: position = .leading(window)
            case 3: position = .trailing(window)
            case 4: position = .above(window)
            case 5: position = .below(window)
            default: break
            }
        }
        func length(_ index: Int) -> CGFloat? {
            dimensions[index].isNaN ? nil : CGFloat(dimensions[index])
        }
        return WindowPlacement(position, width: length(0), height: length(1), depth: length(2))
    }
}

@available(visionOS @minimum@, *)
public func vsbplacementwindow(_ raw: UnsafeMutableRawPointer, _ index: Int,
        _ phase: UnsafeMutablePointer<UInt8>) -> UnsafeMutableRawPointer? {
    let proxy = VSBPlacementRequest.read(raw).windows[index]
    switch proxy.phase {
    case .active: phase.pointee = 1
    case .inactive: phase.pointee = 2
    case .background: phase.pointee = 3
    @unknown default: phase.pointee = 0
    }
    return proxy.id.map(vsbCopy)
}

@available(visionOS @minimum@, *)
public func vsbplacementsize(_ raw: UnsafeMutableRawPointer, _ width: Double, _ height: Double,
        _ resultWidth: UnsafeMutablePointer<Double>, _ resultHeight: UnsafeMutablePointer<Double>) {
    let size = VSBPlacementRequest.read(raw).root.sizeThatFits(ProposedViewSize(
        width: width.isNaN ? nil : CGFloat(width), height: height.isNaN ? nil : CGFloat(height)))
    resultWidth.pointee = size.width
    resultHeight.pointee = size.height
}

// entry point
@MainActor public func vsbdefaultwindowplacement(_ raw: UnsafeMutableRawPointer,
        _ callback: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let handler = vsbBorrow(callback, VSBPlacementBuilder.self).value
    let configuration = vsbBorrow(raw, VSBSceneConfiguration.self).value
    return vsbRetain(configuration.appending { scene in
        scene.defaultWindowPlacement { root, context in
            VSBPlacementRequest(root, context).resolve(handler)
        }
    })
}
