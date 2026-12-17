// Objective-C providers cross as retained objects. Swift value wrappers use
// VSBStorage instead, so never box these peers as Swift structs.
public func vsbcopyprovider(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    Unmanaged<NSItemProvider>.fromOpaque(raw).retain().toOpaque()
}

// onDrop can keep its target binding even after it releases the view. The
// binding reports hover changes and must not keep the managed observer alive.
@MainActor private func vsbDropTarget(_ state: VSBBoolState) -> SwiftUI.Binding<Bool> {
    SwiftUI.Binding(get: { [weak state] in state?.value ?? false },
                    set: { [weak state] in state?.value = $0 })
}

private extension VSBTrigger {
    func provideItem() -> NSItemProvider? {
        guard let raw = UnsafeMutableRawPointer(bitPattern: invoke(context, 24, nil, nil)) else { return nil }
        return Unmanaged<NSItemProvider>.fromOpaque(raw).takeRetainedValue()
    }

    func receiveItems(_ providers: [NSItemProvider]) -> Bool {
        invoke(context, 25, vsbRetain(providers as [AnyObject]), nil) != 0
    }

    func receiveItems(_ providers: [NSItemProvider], at point: CGPoint) -> Bool {
        [Double(point.x), Double(point.y)].withUnsafeBufferPointer { lanes in
            invoke(context, 26, vsbRetain(providers as [AnyObject]),
                   UnsafeMutableRawPointer(mutating: lanes.baseAddress)) != 0
        }
    }
}

private struct VSBItemDrops: SwiftUI.DropDelegate {
    weak var owner: VSBTrigger?

    func validateDrop(info: SwiftUI.DropInfo) -> Bool {
        guard let owner else { return false }
        return owner.invoke(owner.context, 27, vsbRetain(info), nil) != 0
    }

    func dropEntered(info: SwiftUI.DropInfo) {
        guard let owner else { return }
        _ = owner.invoke(owner.context, 28, vsbRetain(info), nil)
    }

    func dropExited(info: SwiftUI.DropInfo) {
        guard let owner else { return }
        _ = owner.invoke(owner.context, 29, vsbRetain(info), nil)
    }

    func dropUpdated(info: SwiftUI.DropInfo) -> SwiftUI.DropProposal? {
        guard let owner, let raw = UnsafeMutableRawPointer(bitPattern:
            owner.invoke(owner.context, 30, vsbRetain(info), nil)) else { return nil }
        return Unmanaged<VSBStorage<SwiftUI.DropProposal>>.fromOpaque(raw).takeRetainedValue().value
    }

    func performDrop(info: SwiftUI.DropInfo) -> Bool {
        guard let owner else { return false }
        return owner.invoke(owner.context, 31, vsbRetain(info), nil) != 0
    }
}
