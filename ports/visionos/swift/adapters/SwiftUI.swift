import UniformTypeIdentifiers
import Combine
import DeveloperToolsSupport

// Every copy of the SwiftUI closure retains the same target. The temporary
// storage used by the P/Invoke is released as soon as the modifier returns.
private final class VSBViewAction {
    let context: Int
    let invoke: @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> Void

    init(_ context: Int, _ invoke: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> Void) {
        self.context = context
        self.invoke = invoke
    }

    func openURL(_ url: Foundation.URL) {
        invoke(context, 6, nil, Unmanaged.passRetained(url as Foundation.NSURL).toOpaque())
    }

    func fileResult(_ result: Result<Foundation.URL, any Error>) {
        switch result {
        case .success(let url):
            invoke(context, 7, nil, Unmanaged.passRetained(url as Foundation.NSURL).toOpaque())
        case .failure(let error):
            invoke(context, 7, Unmanaged.passRetained(error as Foundation.NSError).toOpaque(), nil)
        }
    }

    func fileResults(_ result: Result<[Foundation.URL], any Error>) {
        switch result {
        case .success(let urls):
            // The array ABI retains each Objective-C peer when managed code
            // reads it. Never pass these through VSBStorage<URL>.
            let objects: [AnyObject] = urls.map { $0 as Foundation.NSURL }
            invoke(context, 8, nil, vsbRetain(objects))
        case .failure(let error):
            invoke(context, 8, Unmanaged.passRetained(error as Foundation.NSError).toOpaque(), nil)
        }
    }
    // The C# trampoline consumes the retained boxes before this buffer expires.
    func forward(_ boxes: UnsafeMutableRawPointer...) {
        boxes.withUnsafeBufferPointer { items in
            invoke(context, UInt8(10 + items.count), nil, UnsafeMutableRawPointer(mutating: items.baseAddress))
        }
    }
    func tapped(_ point: CGPoint) {
        [Double(point.x), Double(point.y)].withUnsafeBufferPointer { lanes in
            invoke(context, 14, nil, UnsafeMutableRawPointer(mutating: lanes.baseAddress))
        }
    }
    func perform() { invoke(context, 0, nil, nil) }
    func changed(_ value: String?) { invoke(context, 4, nil, value.map(vsbCopy)) }
    func changed(_ value: Foundation.Date) {
        var instant = value.timeIntervalSince1970
        withUnsafeMutablePointer(to: &instant) { invoke(context, 15, nil, UnsafeMutableRawPointer($0)) }
    }
    func changed(_ value: Bool) { invoke(context, value ? 1 : 0, nil, nil) }
    @available(visionOS @introduced(ImmersionChangeContext.amount)@, *)
    func immersionChanged(_ old: ImmersionChangeContext, _ new: ImmersionChangeContext) {
        invoke(context, 3, vsbRetain(old), vsbRetain(new))
    }
    deinit { invoke(context, 2, nil, nil) }
}

// Retain the managed target for exactly as long as the modified view.
// System callbacks can outlive their view and must capture the target weakly.
private struct VSBActionLifetime<Handler, Content: SwiftUI.View>: SwiftUI.View {
    let handler: Handler
    let content: Content
    var body: some SwiftUI.View { content }
}

public func vsbnewviewaction(_ context: Int,
    _ invoke: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?, UnsafeMutableRawPointer?) -> Void) -> UnsafeMutableRawPointer {
    vsbRetain(VSBViewAction(context, invoke))
}

// Foundation owns localization and fallback. Keep byte lengths separate so
// empty strings and nil table/locale arguments remain distinct.
public func vsbnewresource(_ key: UnsafeRawPointer?, _ count: Int, _ table: UnsafeRawPointer?, _ tableCount: Int,
                           _ locale: UnsafeRawPointer?, _ localeCount: Int) -> UnsafeMutableRawPointer {
    let value = String.LocalizationValue(stringLiteral: vsbString(key, count))
    return vsbRetain(Foundation.LocalizedStringResource(value, table: tableCount < 0 ? nil : vsbString(table, tableCount),
        locale: localeCount < 0 ? .current : Locale(identifier: vsbString(locale, localeCount))))
}

public func vsbresourcevalue(_ raw: UnsafeMutableRawPointer, _ key: UInt8) -> UnsafeMutableRawPointer {
    let resource = vsbBorrow(raw, Foundation.LocalizedStringResource.self).value
    return vsbCopy(key != 0 ? resource.key : String(localized: resource))
}

public func vsbnewlabels() -> UnsafeMutableRawPointer { vsbRetain([String]()) }

public func vsbappendlabel(_ raw: UnsafeMutableRawPointer, _ bytes: UnsafeRawPointer?, _ count: Int) {
    vsbBorrow(raw, [String].self).value.append(vsbString(bytes, count))
}

// Bindings must be observable by the SwiftUI view tree. An unobserved
// Binding(get:set:) alone would not redraw after a write made from C#.
@MainActor private final class VSBObservedState<Value>: ObservableObject {
    let changed: (Value) -> Void
    let equal: (Value, Value) -> Bool
    @Published var value: Value {
        didSet { if !equal(oldValue, value) { changed(value) } }
    }

    init(_ value: Value, equal: @escaping (Value, Value) -> Bool, _ changed: @escaping (Value) -> Void) {
        self.equal = equal
        self.value = value
        self.changed = changed
    }
}

private extension VSBObservedState where Value: Equatable {
    convenience init(_ value: Value, _ changed: @escaping (Value) -> Void) {
        self.init(value, equal: (==), changed)
    }
}

private typealias VSBDateState = VSBObservedState<Foundation.Date>
private typealias VSBBoolState = VSBObservedState<Bool>
private typealias VSBOptionalStringState = VSBObservedState<String?>

private struct VSBPresentationItem: Identifiable {
    let id: String
}

@MainActor private func vsbPresentationBinding(_ source: Binding<String?>) -> Binding<VSBPresentationItem?> {
    Binding(get: { source.wrappedValue.map(VSBPresentationItem.init(id:)) },
            set: { value, transaction in source.transaction(transaction).wrappedValue = value?.id })
}

// Observe each source independently. A change from SwiftUI or managed
// code rebuilds the control, without retaining the observer in a cycle.
@MainActor private final class VSBSelectionStates<Value>: ObservableObject {
    private var subscriptions: [AnyCancellable] = []
    let sources: [VSBObservedState<Value>]

    init(_ sources: [VSBObservedState<Value>]) {
        self.sources = sources
        subscriptions = sources.map { source in
            source.objectWillChange.sink { [weak self] in self?.objectWillChange.send() }
        }
    }
}

@MainActor private struct VSBSelectionContent<Value>: SwiftUI.View {
    @ObservedObject var states: VSBSelectionStates<Value>
    let content: @MainActor ([Binding<Value>]) -> AnyView

    var body: some SwiftUI.View {
        let items = states.sources.map { source in
            Binding(get: { source.value }, set: { value, txn in
                withTransaction(txn) { source.value = value }
            })
        }
        content(items)
    }
}

@MainActor private struct VSBBoundContent<Value>: SwiftUI.View {
    @ObservedObject var state: VSBObservedState<Value>
    let content: @MainActor (Binding<Value>) -> AnyView

    var body: some SwiftUI.View { content($state.value) }
}

@MainActor public func vsbnewstringbinding(_ data: UnsafeRawPointer?, _ count: Int,
                                           _ callback: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let action = callback.map { vsbBorrow($0, VSBViewAction.self).value }
    return vsbRetain(VSBOptionalStringState(count < 0 ? nil : vsbString(data, count)) { action?.changed($0) })
}

@MainActor public func vsbreadstringbinding(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbBorrow(raw, VSBOptionalStringState.self).value.value.map(vsbCopy)
}

@MainActor public func vsbwritestringbinding(_ raw: UnsafeMutableRawPointer, _ data: UnsafeRawPointer?, _ count: Int) {
    let state = vsbBorrow(raw, VSBOptionalStringState.self).value
    let value = count < 0 ? nil : vsbString(data, count)
    if state.value != value { state.value = value }
}

private func vsbDateParts(_ bits: UInt8) -> SwiftUI.DatePicker<SwiftUI.AnyView>.Components {
    var parts: SwiftUI.DatePicker<SwiftUI.AnyView>.Components = []
    if bits & 1 != 0 { parts.insert(.date) }
    if bits & 2 != 0 { parts.insert(.hourAndMinute) }
    return parts
}

@MainActor public func vsbnewdatebinding(_ initial: Double, _ callback: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let action = callback.map { vsbBorrow($0, VSBViewAction.self).value }
    return vsbRetain(VSBDateState(Foundation.Date(timeIntervalSince1970: initial)) { action?.changed($0) })
}

@MainActor public func vsbreaddatebinding(_ raw: UnsafeMutableRawPointer) -> Double {
    vsbBorrow(raw, VSBDateState.self).value.value.timeIntervalSince1970
}

@MainActor public func vsbwritedatebinding(_ raw: UnsafeMutableRawPointer, _ value: Double) {
    let state = vsbBorrow(raw, VSBDateState.self).value
    let instant = Foundation.Date(timeIntervalSince1970: value)
    if state.value != instant { state.value = instant }
}

@MainActor public func vsbnewboolbinding(_ initial: UInt8, _ callback: UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    let action = callback.map { vsbBorrow($0, VSBViewAction.self).value }
    return vsbRetain(VSBBoolState(initial != 0) { action?.changed($0) })
}

@MainActor public func vsbreadboolbinding(_ raw: UnsafeMutableRawPointer) -> UInt8 {
    vsbBorrow(raw, VSBBoolState.self).value.value ? 1 : 0
}

@MainActor public func vsbwriteboolbinding(_ raw: UnsafeMutableRawPointer, _ value: UInt8) {
    let state = vsbBorrow(raw, VSBBoolState.self).value
    if state.value != (value != 0) { state.value = value != 0 }
}

// Keep the Error and LocalizedError overloads distinct in overload resolution.
// String payloads surface the native description and round-trip via Binding.
private protocol VSBMessageError: Error {
    var message: String { get }
    init(message: String)
}

private struct VSBLocalizedDialogError: VSBMessageError, LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

private struct VSBDialogError: VSBMessageError, CustomNSError {
    let message: String
    var errorUserInfo: [String: Any] { [NSLocalizedDescriptionKey: message] }
}

@MainActor private func vsbErrorBinding<E: VSBMessageError>(_ source: Binding<String?>, _: E.Type) -> Binding<E?> {
    Binding(get: { source.wrappedValue.map(E.init(message:)) },
            set: { source.wrappedValue = $0?.message })
}

// SwiftUI can create the presented content repeatedly, long after the
// modifier call. The last native reference releases the managed factory.
private final class VSBPresentationFactory {
    let context: Int
    let invoke: @convention(c) (Int, UInt8, UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer?

    init(_ context: Int, _ invoke: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer?) {
        self.context = context
        self.invoke = invoke
    }

    @MainActor func build(_ value: String? = nil) -> AnyView {
        guard let result = invoke(context, 0, value.map(vsbCopy)) else { return AnyView(EmptyView()) }
        return vsbTakeView(result)
    }

    deinit { _ = invoke(context, 1, nil) }
}

public func vsbnewpresentationfactory(_ context: Int,
    _ invoke: @escaping @convention(c) (Int, UInt8, UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer {
    vsbRetain(VSBPresentationFactory(context, invoke))
}

// Use the environment of a live SwiftUI scene, never a default-constructed EnvironmentValues.
@MainActor private enum VSBScenes {
    static var window: (id: String, view: AnyView)!
    static var space: (id: String, view: AnyView)?
    static var windowID: String?
    static var spaceID: String?
    static var configuredWindow: (any SwiftUI.Scene)!
    static var configuredSpace: (any SwiftUI.Scene)!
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

// Opening the configured existential once gives App.Body a concrete type.
// Only Swift stores these scenes and the closures that produce their content.
@MainActor private struct VSBSceneConfiguration {
    var apply: @MainActor (any SwiftUI.Scene) -> any SwiftUI.Scene = { $0 }

    func appending(_ modify: @escaping @MainActor (any SwiftUI.Scene) -> any SwiftUI.Scene) -> Self {
        Self { scene in modify(apply(scene)) }
    }

    static func read(_ raw: UnsafeMutableRawPointer?) -> Self {
        raw.map { vsbBorrow($0, Self.self).value } ?? Self()
    }
}

private func vsbWindowStyle(_ raw: UnsafeMutableRawPointer, _ kind: UInt8) -> any SwiftUI.WindowStyle {
    switch kind {
    case 0: return vsbBorrow(raw, DefaultWindowStyle.self).value
    case 1: return vsbBorrow(raw, PlainWindowStyle.self).value
    case 2: return vsbBorrow(raw, VolumetricWindowStyle.self).value
    default: preconditionFailure("Invalid window style")
    }
}

public func vsbnewstrings() -> UnsafeMutableRawPointer { vsbRetain(Set<String>()) }

public func vsbaddstring(_ raw: UnsafeMutableRawPointer, _ bytes: UnsafeRawPointer?, _ length: Int) {
    vsbBorrow(raw, Set<String>.self).value.insert(vsbString(bytes, length))
}

@MainActor public func vsbnewsceneconfiguration() -> UnsafeMutableRawPointer {
    vsbRetain(VSBSceneConfiguration())
}

@MainActor private struct VSBWindowApp<Window: SwiftUI.Scene>: SwiftUI.App {
    var body: some SwiftUI.Scene {
        VSBScenes.configuredWindow as! Window
    }

    static func run(_ window: Window) {
        VSBScenes.configuredWindow = window
        Self.main()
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

@MainActor private struct VSBStyledSpace: SwiftUI.Scene {
    @ObservedObject var styles: VSBImmersionStyles
    var body: some SwiftUI.Scene {
        styles.apply(ImmersiveSpace(id: VSBScenes.space!.id, makeContent: { VSBRoot(content: VSBScenes.space!.view) }))
    }
}

@MainActor private struct VSBSpaceApp<Window: SwiftUI.Scene, Space: SwiftUI.Scene>: SwiftUI.App {
    var body: some SwiftUI.Scene {
        VSBScenes.configuredWindow as! Window
        VSBScenes.configuredSpace as! Space
    }

    static func run(_ window: Window, _ space: Space) {
        VSBScenes.configuredWindow = window
        VSBScenes.configuredSpace = space
        Self.main()
    }
}

@MainActor private func vsbLaunchWindow<W: SwiftUI.Scene>(_ window: W) {
    VSBWindowApp<W>.run(window)
}

@MainActor private func vsbLaunchSpace<W: SwiftUI.Scene, S: SwiftUI.Scene>(_ window: W, _ space: S) {
    VSBSpaceApp<W, S>.run(window, space)
}

// The managed subclass owns a real UIKit controller. Only controllers created
// with this exact specialization can be passed through the private imports.
private typealias VSBHost = SwiftUI.UIHostingController<SwiftUI.AnyView>

@MainActor private func vsbHost(_ raw: UnsafeMutableRawPointer) -> VSBHost {
    Unmanaged<VSBHost>.fromOpaque(raw).takeUnretainedValue()
}

@MainActor public func vsbnewhost(_ view: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    Unmanaged.passRetained(VSBHost(rootView: vsbTakeView(view))).toOpaque()
}

@MainActor public func vsbdecodehost(_ decoder: UnsafeMutableRawPointer,
                                    _ view: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let coder = Unmanaged<NSCoder>.fromOpaque(decoder).takeUnretainedValue()
    let root = vsbBorrow(view, SwiftUI.AnyView.self).value
    guard let host = VSBHost(coder: coder, rootView: root) else { return nil }
    return Unmanaged.passRetained(host).toOpaque()
}

// The base class implementation of init(coder:) traps. SwiftUI requires
// subclasses to implement that initializer and supply a root to super.
@MainActor private final class VSBRestoringHost: VSBHost {
    private static var request: (coder: NSCoder, make: () -> UnsafeMutableRawPointer?)?

    required init?(coder: NSCoder) {
        guard let current = Self.request, current.coder === coder else { return nil }
        Self.request = nil
        guard let view = current.make() else { return nil }
        super.init(coder: coder, rootView: vsbTakeView(view))
    }

    static func restore(_ coder: NSCoder, make: @escaping () -> UnsafeMutableRawPointer?) -> VSBRestoringHost? {
        // Main-actor only, consumed once. Nested decodes use their own request.
        let previous = request
        defer { request = previous }
        request = (coder, make)
        return VSBRestoringHost(coder: coder)
    }
}

@MainActor public func vsbrestorehost(_ decoder: UnsafeMutableRawPointer, _ context: Int,
                                    _ make: @escaping @convention(c) (Int) -> UnsafeMutableRawPointer?) -> UnsafeMutableRawPointer? {
    let coder = Unmanaged<NSCoder>.fromOpaque(decoder).takeUnretainedValue()
    guard let host = VSBRestoringHost.restore(coder, make: { make(context) }) else { return nil }
    return Unmanaged.passRetained(host).toOpaque()
}

@MainActor public func vsbhostchildforstatusbarhidden(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbHost(raw).childForStatusBarHidden.map { Unmanaged.passRetained($0).toOpaque() }
}

@MainActor public func vsbhostchildforstatusbarstyle(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbHost(raw).childForStatusBarStyle.map { Unmanaged.passRetained($0).toOpaque() }
}

@MainActor public func vsbhostpreferredstatusbarstyle(_ raw: UnsafeMutableRawPointer) -> Int {
    vsbHost(raw).preferredStatusBarStyle.rawValue
}

@MainActor public func vsbhostpreferredstatusbarupdateanimation(_ raw: UnsafeMutableRawPointer) -> Int {
    vsbHost(raw).preferredStatusBarUpdateAnimation.rawValue
}

@MainActor public func vsbhostprefersstatusbarhidden(_ raw: UnsafeMutableRawPointer) -> UInt8 {
    vsbHost(raw).prefersStatusBarHidden ? 1 : 0
}

@MainActor public func vsbhostgetview(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbHost(raw).rootView)
}

@MainActor public func vsbhostsetview(_ raw: UnsafeMutableRawPointer, _ view: UnsafeMutableRawPointer) {
    vsbHost(raw).rootView = vsbBorrow(view, SwiftUI.AnyView.self).value
}

@MainActor public func vsbhostgetsafe(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbHost(raw).safeAreaRegions)
}

@MainActor public func vsbhostsetsafe(_ raw: UnsafeMutableRawPointer, _ regions: UnsafeMutableRawPointer) {
    vsbHost(raw).safeAreaRegions = vsbBorrow(regions, SafeAreaRegions.self).value
}

@MainActor public func vsbhostgetsizing(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbHost(raw).sizingOptions)
}

@MainActor public func vsbhostsetsizing(_ raw: UnsafeMutableRawPointer, _ options: UnsafeMutableRawPointer) {
    vsbHost(raw).sizingOptions = vsbBorrow(options, UIHostingControllerSizingOptions.self).value
}

@MainActor public func vsbhostmeasure(_ raw: UnsafeMutableRawPointer, _ width: Double, _ height: Double,
                                      _ outWidth: UnsafeMutablePointer<Double>, _ outHeight: UnsafeMutablePointer<Double>) {
    let result = vsbHost(raw).sizeThatFits(in: CGSize(width: width, height: height))
    outWidth.pointee = result.width
    outHeight.pointee = result.height
}

@MainActor private func vsbTakeView(_ raw: UnsafeMutableRawPointer) -> AnyView {
    let pointer = raw.assumingMemoryBound(to: AnyView.self)
    defer { pointer.deallocate() }
    return pointer.move()
}

@MainActor private func vsbBuildView(_ context: Int, _ make: @convention(c) (Int) -> UnsafeMutableRawPointer?) -> AnyView {
    // Errors cannot cross the unmanaged frame. C# discards the whole result
    // and rethrows the captured failure immediately after the modifier returns.
    guard let view = make(context) else { return AnyView(EmptyView()) }
    return vsbTakeView(view)
}

@MainActor public func vsbconsumeview(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(vsbTakeView(raw))
}

@MainActor public func vsbregisterview(_ raw: UnsafeMutableRawPointer, _ bytes: UnsafeRawPointer,
                                       _ length: Int, _ space: UInt8) {
    let scene = (id: vsbString(bytes, length), view: vsbTakeView(raw))
    if space == 0 { VSBScenes.window = scene } else { VSBScenes.space = scene }
}

@MainActor public func vsbrunapplication(_ styles: UnsafeMutableRawPointer?,
                                        _ windowConfiguration: UnsafeMutableRawPointer?,
                                        _ spaceConfiguration: UnsafeMutableRawPointer?,
                                        _ phaseChanged: @escaping @convention(c) (UInt8) -> Void) {
    VSBScenes.phaseChanged = phaseChanged
    VSBScenes.windowID = VSBScenes.window.id
    VSBScenes.spaceID = VSBScenes.space?.id
    let group = WindowGroup(id: VSBScenes.window.id, makeContent: { VSBRoot(content: VSBScenes.window.view) })
    let window = VSBSceneConfiguration.read(windowConfiguration).apply(group)
    guard let registered = VSBScenes.space else { vsbLaunchWindow(window); return }
    let space: any SwiftUI.Scene
    if let styles {
        space = VSBStyledSpace(styles: vsbBorrow(styles, VSBImmersionStyles.self).value)
    } else {
        space = ImmersiveSpace(id: registered.id, makeContent: { VSBRoot(content: registered.view) })
    }
    vsbLaunchSpace(window, VSBSceneConfiguration.read(spaceConfiguration).apply(space))
}

public func vsbsceneaction(_ action: UInt8, _ context: Int, _ reply: @escaping @convention(c) (Int, UInt8) -> Void) {
    Task { @MainActor in
        guard let actions = VSBScenes.actions else { reply(context, 0); return }
        switch action {
        case 0, 1:
            guard let id = VSBScenes.windowID else { reply(context, 0); return }
            if action == 0 { actions.open(id: id) } else { actions.dismiss(id: id) }
        case 2:
            guard let id = VSBScenes.spaceID else { reply(context, 0); return }
            switch await actions.enter(id: id) {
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

// FileWrapperDocumentWriter handles coordinated writes to the system-selected URL.
@available(visionOS @introduced(WritableDocument|FileWrapperDocumentWriter)@, *)
private final class VSBTextDocument: SwiftUI.WritableDocument {
    static let writableContentTypes: [UTType] = [.utf8PlainText, .plainText]
    let text: String
    init(_ text: String) { self.text = text }

    @MainActor func snapshot(contentType: UTType) async throws -> sending Data {
        guard Self.writableContentTypes.contains(contentType) else {
            throw CocoaError(.fileWriteInapplicableStringEncoding)
        }
        return Data(text.utf8)
    }

    func writer(configuration: sending WriteConfiguration) -> sending SwiftUI.FileWrapperDocumentWriter<Data> {
        SwiftUI.FileWrapperDocumentWriter(configuration) { data, _ in
            Foundation.FileWrapper(regularFileWithContents: data)
        }
    }
}
