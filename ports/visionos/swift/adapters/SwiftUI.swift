// Every copy of the SwiftUI closure retains the same target. The temporary
// storage used by the P/Invoke is released as soon as the modifier returns.
private final class VSBViewAction {
    let context: Int
    let invoke: @convention(c) (Int, UInt8) -> Void

    init(_ context: Int, _ invoke: @escaping @convention(c) (Int, UInt8) -> Void) {
        self.context = context
        self.invoke = invoke
    }

    func perform() { invoke(context, 0) }
    func changed(_ value: Bool) { invoke(context, value ? 1 : 0) }
    deinit { invoke(context, 2) }
}

public func vsbnewviewaction(_ context: Int,
    _ invoke: @escaping @convention(c) (Int, UInt8) -> Void) -> UnsafeMutableRawPointer {
    vsbRetain(VSBViewAction(context, invoke))
}

// Use the environment of a live SwiftUI scene, never a default-constructed EnvironmentValues.
@MainActor private enum VSBScenes {
    static var window: (id: String, view: AnyView)!
    static var space: (id: String, view: AnyView)?
    static var phaseChanged: (@convention(c) (UInt8) -> Void)?
    static var contexts: [UUID: VSBActions] = [:]
    static var active: UUID?
    static var phaseEnvironment: EnvironmentValues?
    static var actions: VSBActions? { active.flatMap { contexts[$0] } ?? contexts.values.first }
}

private struct VSBActions {
    let open: OpenWindowAction
    let dismiss: DismissWindowAction
    let enter: OpenImmersiveSpaceAction
    let leave: DismissImmersiveSpaceAction
}

@MainActor private struct VSBRoot: SwiftUI.View {
    let content: AnyView
    @State private var token = UUID()
    @Environment(\.self) private var environment
    @Environment(\.scenePhase) private var phase
    @Environment(\.openWindow) private var open
    @Environment(\.dismissWindow) private var dismiss
    @Environment(\.openImmersiveSpace) private var enter
    @Environment(\.dismissImmersiveSpace) private var leave

    var body: some SwiftUI.View {
        content.onAppear {
            VSBScenes.contexts[token] = VSBActions(open: open, dismiss: dismiss, enter: enter, leave: leave)
            report()
        }.onChange(of: phase) { report() }.onDisappear {
            VSBScenes.contexts[token] = nil
            if VSBScenes.active == token { VSBScenes.active = nil }
        }
    }

    private func report() {
        // Scope the value to the actual reporting scene, including reentrant callbacks.
        let previous = VSBScenes.phaseEnvironment
        VSBScenes.phaseEnvironment = environment
        defer { VSBScenes.phaseEnvironment = previous }
        switch phase {
        case .active:
            VSBScenes.active = token
            VSBScenes.phaseChanged?(1)
        case .inactive: VSBScenes.phaseChanged?(2)
        case .background: VSBScenes.phaseChanged?(3)
        @unknown default: VSBScenes.phaseChanged?(0)
        }
    }
}

@MainActor public func vsbphaseenvironment() -> UnsafeMutableRawPointer? {
    VSBScenes.phaseEnvironment.map { vsbRetain($0) }
}

@MainActor private struct VSBWindowApp: SwiftUI.App {
    var body: some SwiftUI.Scene {
        WindowGroup(id: VSBScenes.window.id, makeContent: { VSBRoot(content: VSBScenes.window.view) })
    }
}

@MainActor private struct VSBSpaceApp: SwiftUI.App {
    var body: some SwiftUI.Scene {
        WindowGroup(id: VSBScenes.window.id, makeContent: { VSBRoot(content: VSBScenes.window.view) })
        ImmersiveSpace(id: VSBScenes.space!.id, makeContent: { VSBRoot(content: VSBScenes.space!.view) })
    }
}

@MainActor private func vsbTakeView(_ raw: UnsafeMutableRawPointer) -> AnyView {
    let pointer = raw.assumingMemoryBound(to: AnyView.self)
    defer { pointer.deallocate() }
    return pointer.move()
}

@MainActor public func vsbconsumeview(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbTakeView(raw))
}

@MainActor public func vsbregisterview(_ raw: UnsafeMutableRawPointer, _ bytes: UnsafeRawPointer,
                                       _ length: Int, _ space: UInt8) {
    let scene = (id: vsbString(bytes, length), view: vsbTakeView(raw))
    if space == 0 { VSBScenes.window = scene } else { VSBScenes.space = scene }
}

@MainActor public func vsbrunapplication(_ phaseChanged: @escaping @convention(c) (UInt8) -> Void) {
    VSBScenes.phaseChanged = phaseChanged
    if VSBScenes.space == nil { VSBWindowApp.main() } else { VSBSpaceApp.main() }
}

public func vsbsceneaction(_ action: UInt8, _ context: Int, _ reply: @escaping @convention(c) (Int, UInt8) -> Void) {
    Task { @MainActor in
        guard let actions = VSBScenes.actions else { reply(context, 0); return }
        switch action {
        case 0: actions.open(id: VSBScenes.window.id)
        case 1: actions.dismiss(id: VSBScenes.window.id)
        case 2:
            guard let space = VSBScenes.space else { reply(context, 0); return }
            switch await actions.enter(id: space.id) {
            case .opened: break
            case .userCancelled: reply(context, 2); return
            case .error: reply(context, 3); return
            @unknown default: reply(context, 3); return
            }
        case 3: await actions.leave()
        default: reply(context, 0); return
        }
        reply(context, 1)
    }
}
