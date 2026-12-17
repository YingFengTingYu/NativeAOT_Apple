import Observation

// A control may read the binding in a different view from the one that
// supplied it. Track those reads and keep native-origin bindings live.
@Observable @MainActor private final class VSBLiveState<Value: Equatable> {
    var value: Value
    let callback: VSBViewAction?

    init(_ value: Value, _ callback: VSBViewAction?) {
        self.value = value
        self.callback = callback
    }

    var binding: SwiftUI.Binding<Value> {
        SwiftUI.Binding(get: { self.value }, set: { input in
            guard self.value != input else { return }
            self.value = input
            self.callback?.perform()
        })
    }
}
