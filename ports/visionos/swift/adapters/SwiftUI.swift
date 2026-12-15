// Every copy of the SwiftUI closure retains the same target. The temporary
// storage used by the P/Invoke is released as soon as the modifier returns.
private final class VSBViewAction {
    let context: Int
    let invoke: @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> Void

    init(_ context: Int, _ invoke: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> Void) {
        self.context = context
        self.invoke = invoke
    }

    func perform() { invoke(context, 0, nil, nil) }
    func changed(_ value: Bool) { invoke(context, value ? 1 : 0, nil, nil) }
    @available(visionOS @introduced(ImmersionChangeContext.amount)@, *)
    func immersionChanged(_ old: ImmersionChangeContext, _ new: ImmersionChangeContext) {
        invoke(context, 3, vsbRetain(old), vsbRetain(new))
    }
    deinit { invoke(context, 2, nil, nil) }
}

public func vsbnewviewaction(_ context: Int,
    _ invoke: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> Void) -> UnsafeMutableRawPointer {
    vsbRetain(VSBViewAction(context, invoke))
}

// Use the environment of a live SwiftUI scene, never a default-constructed EnvironmentValues.
@MainActor private enum VSBScenes {
    static var window: (id: String, view: AnyView)!
    static var space: (id: String, view: AnyView)?
    static var styles: VSBImmersionStyles?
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

@MainActor private final class VSBImmersionStyles: ObservableObject {
    var choices: [any ImmersionStyle] = []
    @Published var selected = 0
    var binding: Binding<any ImmersionStyle> {
        Binding(get: { self.choices[self.selected] }, set: { style in
            let type = ObjectIdentifier(Swift.type(of: style))
            if let index = self.choices.firstIndex(where: { ObjectIdentifier(Swift.type(of: $0)) == type }) {
                self.selected = index
            }
        })
    }

    // Swift variadics have no array splat. There are four distinct style types.
    func apply<S: SwiftUI.Scene>(_ scene: S) -> some SwiftUI.Scene {
        switch choices.count {
        case 1: return scene.immersionStyle(selection: binding, in: choices[0])
        case 2: return scene.immersionStyle(selection: binding, in: choices[0], choices[1])
        case 3: return scene.immersionStyle(selection: binding, in: choices[0], choices[1], choices[2])
        default: return scene.immersionStyle(selection: binding, in: choices[0], choices[1], choices[2], choices[3])
        }
    }
}

@MainActor public func vsbnewstyles() -> UnsafeMutableRawPointer {
    vsbRetain(VSBImmersionStyles())
}

@MainActor public func vsbaddstyle(_ raw: UnsafeMutableRawPointer, _ kind: UInt8, _ value: UnsafeMutableRawPointer) {
    let options = vsbBorrow(raw, VSBImmersionStyles.self).value
    switch kind {
    case 0: options.choices.append(vsbBorrow(value, AutomaticImmersionStyle.self).value)
    case 1: options.choices.append(vsbBorrow(value, MixedImmersionStyle.self).value)
    case 2: options.choices.append(vsbBorrow(value, ProgressiveImmersionStyle.self).value)
    case 3: options.choices.append(vsbBorrow(value, FullImmersionStyle.self).value)
    default: break
    }
}

@MainActor public func vsbselectstyle(_ raw: UnsafeMutableRawPointer, _ index: Int) -> Int {
    let options = vsbBorrow(raw, VSBImmersionStyles.self).value
    if options.choices.indices.contains(index) { options.selected = index }
    return options.selected
}

@MainActor private struct VSBStyledSpaceApp: SwiftUI.App {
    @ObservedObject private var styles = VSBScenes.styles!
    var body: some SwiftUI.Scene {
        WindowGroup(id: VSBScenes.window.id, makeContent: { VSBRoot(content: VSBScenes.window.view) })
        styles.apply(ImmersiveSpace(id: VSBScenes.space!.id, makeContent: { VSBRoot(content: VSBScenes.space!.view) }))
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

@MainActor public func vsbrunapplication(_ styles: UnsafeMutableRawPointer?, _ phaseChanged: @escaping @convention(c) (UInt8) -> Void) {
    VSBScenes.phaseChanged = phaseChanged
    if VSBScenes.space == nil { VSBWindowApp.main() }
    else if let styles {
        VSBScenes.styles = vsbBorrow(styles, VSBImmersionStyles.self).value
        VSBStyledSpaceApp.main()
    } else { VSBSpaceApp.main() }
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
