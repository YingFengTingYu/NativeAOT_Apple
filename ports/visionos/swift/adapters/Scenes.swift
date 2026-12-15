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
