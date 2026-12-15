public func vsblengthunit(_ kind: UInt8, _ symbol: UnsafeRawPointer?, _ length: Int, _ scale: Double) -> UnsafeMutableRawPointer {
    let value: Foundation.UnitLength
    switch kind {
    case 0: value = .meters
    case 1: value = .centimeters
    case 2: value = .millimeters
    case 3: value = .inches
    case 4: value = .feet
    default:
        value = Foundation.UnitLength(symbol: vsbString(symbol, length), converter: UnitConverterLinear(coefficient: scale))
    }
    return vsbRetain(value)
}

// The SwiftUI scene retains the factory. No bare pointer borrowed from a
// constructor survives its return. String satisfies Codable and Hashable on
// both sides of SwiftUI's window and immersive-space routing.
private final class VSBSceneFactory {
    typealias Callback = @convention(c) (Int, UInt8, UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer?
    let context: Int
    let invoke: Callback

    init(_ context: Int, _ invoke: @escaping Callback) {
        self.context = context
        self.invoke = invoke
    }

    @MainActor func make(_ value: VSBSceneBinding?) -> AnyView {
        guard let raw = invoke(context, 0, value.map { vsbRetain($0) }) else { return AnyView(EmptyView()) }
        return vsbTakeView(raw)
    }

    func initial() -> String {
        guard let raw = invoke(context, 1, nil) else { return "" }
        return Unmanaged<VSBStorage<String>>.fromOpaque(raw).takeRetainedValue().value
    }

    deinit { _ = invoke(context, 2, nil) }
}

public func vsbnewscenefactory(_ context: Int,
        _ invoke: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    vsbRetain(VSBSceneFactory(context, invoke))
}

public func vsbscenedefault(_ bytes: UnsafeRawPointer?, _ length: Int) -> UnsafeMutableRawPointer {
    vsbRetain(vsbString(bytes, length))
}

@MainActor private enum VSBSceneBinding {
    case required(Binding<String>)
    case optional(Binding<String?>)

    var value: String? {
        get {
            switch self {
            case .required(let binding): return binding.wrappedValue
            case .optional(let binding): return binding.wrappedValue
            }
        }
        nonmutating set {
            switch self {
            case .required(let binding): if let newValue { binding.wrappedValue = newValue }
            case .optional(let binding): binding.wrappedValue = newValue
            }
        }
    }
}

@MainActor public func vsbscenevalueoptional(_ raw: UnsafeMutableRawPointer) -> UInt8 {
    if case .optional = vsbBorrow(raw, VSBSceneBinding.self).value { return 1 }
    return 0
}

@MainActor public func vsbscenevaluecopy(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, VSBSceneBinding.self).value)
}

@MainActor public func vsbscenevalueread(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbBorrow(raw, VSBSceneBinding.self).value.value.map(vsbCopy)
}

@MainActor public func vsbscenevaluewrite(_ raw: UnsafeMutableRawPointer, _ bytes: UnsafeRawPointer?, _ length: Int) {
    let binding = vsbBorrow(raw, VSBSceneBinding.self).value
    binding.value = length < 0 ? nil : vsbString(bytes, length)
}

// Access to the projected value takes place in the dynamic property scope
// of the actual window, including subsequent SwiftUI body evaluations.
@MainActor private struct VSBValueRoot<Value>: SwiftUI.View {
    @Binding var value: Value
    let make: @MainActor (Binding<Value>) -> AnyView

    var body: some SwiftUI.View {
        VSBRoot(content: make($value))
    }
}

@MainActor private struct VSBSceneDefinition {
    let scene: any SwiftUI.Scene
    let id: String?

    init<S: SwiftUI.Scene>(_ scene: S, id: String?) {
        self.scene = scene
        self.id = id
    }
}

@MainActor private struct VSBScenePair<A: SwiftUI.Scene, B: SwiftUI.Scene>: SwiftUI.Scene {
    let primary: A
    let secondary: B
    var body: some SwiftUI.Scene { primary; secondary }
}

@MainActor private func vsbPair<A: SwiftUI.Scene, B: SwiftUI.Scene>(_ a: A, _ b: B) -> any SwiftUI.Scene {
    VSBScenePair(primary: a, secondary: b)
}

@MainActor public func vsbrunscenes(_ primary: UnsafeMutableRawPointer, _ secondary: UnsafeMutableRawPointer?,
    _ immersive: UnsafeMutableRawPointer?, _ primaryOptions: UnsafeMutableRawPointer?,
    _ secondaryOptions: UnsafeMutableRawPointer?, _ spaceOptions: UnsafeMutableRawPointer?,
    _ phaseChanged: @escaping @convention(c) (UInt8) -> Void) {
    VSBScenes.phaseChanged = phaseChanged
    let first = vsbBorrow(primary, VSBSceneDefinition.self).value
    VSBScenes.windowID = first.id
    var windows = VSBSceneConfiguration.read(primaryOptions).apply(first.scene)
    if let secondary {
        let second = vsbBorrow(secondary, VSBSceneDefinition.self).value
        windows = vsbPair(windows, VSBSceneConfiguration.read(secondaryOptions).apply(second.scene))
    }
    guard let immersive else { vsbLaunchWindow(windows); return }
    let space = vsbBorrow(immersive, VSBSceneDefinition.self).value
    VSBScenes.spaceID = space.id
    vsbLaunchSpace(windows, VSBSceneConfiguration.read(spaceOptions).apply(space.scene))
}

public func vsbscenevalueaction(_ action: UInt8, _ id: UnsafeRawPointer?, _ idLength: Int,
    _ bytes: UnsafeRawPointer?, _ length: Int, _ context: Int,
    _ reply: @escaping @convention(c) (Int, UInt8) -> Void) {
    let name = idLength < 0 ? nil : vsbString(id, idLength)
    let value = length < 0 ? nil : vsbString(bytes, length)
    Task { @MainActor in
        guard let actions = VSBScenes.actions else { reply(context, 0); return }
        switch (action, name, value) {
        case (0, let id?, let data?): actions.open(id: id, value: data)
        case (0, nil, let data?): actions.open(value: data)
        case (0, let id?, nil): actions.open(id: id)
        case (1, let id?, let data?): actions.dismiss(id: id, value: data)
        case (1, nil, let data?): actions.dismiss(value: data)
        case (1, let id?, nil): actions.dismiss(id: id)
        case (1, nil, nil): actions.dismiss()
        case (2, let id, let data?):
            let result: OpenImmersiveSpaceAction.Result
            if let id { result = await actions.enter(id: id, value: data) }
            else { result = await actions.enter(value: data) }
            switch result {
            case .opened: break
            case .userCancelled: reply(context, 2); return
            case .error: reply(context, 3); return
            @unknown default: reply(context, 3); return
            }
        default: reply(context, 0); return
        }
        reply(context, 1)
    }
}

// Only the SwiftUI constructors with a known non-primitive Body are passed
// through this accessor. Primitive scenes may use Never and cannot be read.
@MainActor private func vsbReadSceneBody<S: SwiftUI.Scene>(_ scene: S) -> any SwiftUI.Scene {
    scene.body
}

@MainActor private struct VSBBody {
    let value: any SwiftUI.Scene
    let window: String?
    let space: String?
}

@MainActor public func vsbscenebody(_ raw: UnsafeMutableRawPointer, _ space: UInt8) -> UnsafeMutableRawPointer {
    let definition = vsbBorrow(raw, VSBSceneDefinition.self).value
    return vsbRetain(VSBBody(value: vsbReadSceneBody(definition.scene),
        window: space == 0 ? definition.id : nil, space: space == 0 ? nil : definition.id))
}

@MainActor public func vsbcombinedbody(_ a: UnsafeMutableRawPointer, _ b: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let first = vsbBorrow(a, VSBBody.self).value
    let second = vsbBorrow(b, VSBBody.self).value
    return vsbRetain(VSBBody(value: vsbPair(first.value, second.value),
        window: first.window ?? second.window, space: first.space ?? second.space))
}

@MainActor public func vsbconfiguredbody(_ raw: UnsafeMutableRawPointer, _ options: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let body = vsbBorrow(raw, VSBBody.self).value
    return vsbRetain(VSBBody(value: VSBSceneConfiguration.read(options).apply(body.value),
                             window: body.window, space: body.space))
}

// SwiftUI calls App.init() without arguments. Scope the typed scene to that
// initialization, restoring the previous value after constructing a draft.
@MainActor private enum VSBAppContext {
    static var initial: (any SwiftUI.Scene)?
}

@MainActor private struct VSBClientApp<Content: SwiftUI.Scene>: SwiftUI.App {
    let body: Content
    init() { body = VSBAppContext.initial as! Content }
}

@MainActor private struct VSBAppInstance {
    let read: @MainActor () -> VSBBody
    let launch: @MainActor () -> Void

    init<S: SwiftUI.Scene>(_ content: S, window: String?, space: String?) {
        let previous = VSBAppContext.initial
        VSBAppContext.initial = content
        defer { VSBAppContext.initial = previous }
        let app = VSBClientApp<S>()
        read = { VSBBody(value: app.body, window: window, space: space) }
        launch = {
            VSBScenes.windowID = window
            VSBScenes.spaceID = space
            VSBAppContext.initial = content
            defer { VSBAppContext.initial = nil }
            VSBClientApp<S>.main()
        }
    }
}

@MainActor public func vsbnewapp(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let body = vsbBorrow(raw, VSBBody.self).value
    return vsbRetain(VSBAppInstance(body.value, window: body.window, space: body.space))
}

@MainActor public func vsbappbody(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbBorrow(raw, VSBAppInstance.self).value.read())
}

@MainActor public func vsblaunchapp(_ raw: UnsafeMutableRawPointer,
    _ phaseChanged: @escaping @convention(c) (UInt8) -> Void) {
    VSBScenes.phaseChanged = phaseChanged
    vsbBorrow(raw, VSBAppInstance.self).value.launch()
}

import CompositorServices

// A scene can outlive its C# owner. SwiftUI retains the renderer closure and
// the scene binding until it no longer needs the layer.
private struct VSBLayerContext {
    let session: VSBLayerSession
    var renderer: CompositorServices.LayerRenderer { session.renderer }
    let binding: VSBSceneBinding?
}

extension VSBSceneFactory {
    @MainActor func layer(_ binding: VSBSceneBinding?) -> CompositorLayer {
        func start(_ renderer: CompositorServices.LayerRenderer) {
            let layer = VSBLayerContext(session: VSBLayerSession(renderer), binding: binding)
            _ = invoke(context, 3, vsbRetain(layer))
        }
        if #available(visionOS 2.0, *) {
            return CompositorLayer(renderer: start)
        }
        // The original renderer callback did not guarantee MainActor isolation.
        return CompositorLayer(renderer: { renderer in Task { @MainActor in start(renderer) } }, ())
    }
}

@MainActor public func vsblayerbinding(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbBorrow(raw, VSBLayerContext.self).value.binding.map { vsbRetain($0) }
}

public func vsblayercopy(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    // Renderer copies do not keep SwiftUI's scene binding alive.
    vsbRetain(VSBLayerContext(session: vsbBorrow(raw, VSBLayerContext.self).value.session, binding: nil))
}

public func vsblayernative(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    Unmanaged.passUnretained(vsbBorrow(raw, VSBLayerContext.self).value.renderer).toOpaque()
}

public func vsblayerdevice(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbCopy(vsbBorrow(raw, VSBLayerContext.self).value.renderer.device.name)
}

public func vsblayerstate(_ raw: UnsafeMutableRawPointer) -> UInt8 {
    switch vsbBorrow(raw, VSBLayerContext.self).value.renderer.state {
    case .paused: return 1
    case .running: return 2
    case .invalidated: return 3
    @unknown default: return 0
    }
}

public func vsblayerconfiguration(_ raw: UnsafeMutableRawPointer, _ views: UnsafeMutablePointer<Int>,
        _ textures: UnsafeMutablePointer<Int>, _ layout: UnsafeMutablePointer<UInt8>,
        _ color: UnsafeMutablePointer<UInt>, _ depth: UnsafeMutablePointer<UInt>) -> UInt8 {
    let renderer = vsbBorrow(raw, VSBLayerContext.self).value.renderer
    let properties = renderer.properties
    views.pointee = properties.viewCount
    textures.pointee = properties.textureTopologies.count
    let config = renderer.configuration
    switch config.layout {
    case .dedicated: layout.pointee = 1
    case .shared: layout.pointee = 2
    case .layered: layout.pointee = 3
    @unknown default: layout.pointee = 0
    }
    color.pointee = config.colorFormat.rawValue
    depth.pointee = config.depthFormat.rawValue
    return config.isFoveationEnabled ? 1 : 0
}
