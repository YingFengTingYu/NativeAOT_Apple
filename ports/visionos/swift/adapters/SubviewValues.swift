import Combine

// Layout runs outside the main actor. Store only copied scalar values so
// querying a snapshot never calls managed code during a layout pass.
private final class VSBSubviewValues: @unchecked Sendable {
    private let lock = NSLock()
    private var snapshot: [Double]?

    func update(_ items: [Double?]) {
        let values = items.map { $0 ?? .nan }
        lock.lock()
        snapshot = values
        lock.unlock()
    }

    func read() -> [Double]? {
        lock.lock()
        defer { lock.unlock() }
        return snapshot
    }
}

public func vsbnewsubviewvalues() -> UnsafeMutableRawPointer {
    vsbRetain(VSBSubviewValues())
}

public func vsbsubviewvalues(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    guard let values = vsbBorrow(raw, VSBSubviewValues.self).value.read() else { return nil }
    return vsbCopyValues(values, MemoryLayout<Double>.stride) { $1.storeBytes(of: $0, as: Double.self) }
}

private struct VSBLayoutValueKey: LayoutValueKey {
    static let defaultValue: Double? = nil
}

// Delegate placement to SwiftUI so the reader preserves native stack alignment,
// spacing and sizing. Reading the key through LayoutSubview tests the real path.
private struct VSBValueLayout: Layout {
    let reader: VSBSubviewValues
    private let layout = AnyLayout(VStackLayout())

    func makeCache(subviews: Subviews) -> AnyLayout.Cache {
        layout.makeCache(subviews: subviews)
    }
    func updateCache(_ cache: inout AnyLayout.Cache, subviews: Subviews) {
        layout.updateCache(&cache, subviews: subviews)
    }
    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout AnyLayout.Cache) -> CGSize {
        reader.update(subviews.map { $0[VSBLayoutValueKey.self] })
        return layout.sizeThatFits(proposal: proposal, subviews: subviews, cache: &cache)
    }
    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout AnyLayout.Cache) {
        layout.placeSubviews(in: bounds, proposal: proposal, subviews: subviews, cache: &cache)
    }
}

@MainActor public func vsbreadlayoutvalues(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let reader = vsbBorrow(raw, VSBSubviewValues.self).value
    return vsbRetain(AnyView(VSBValueLayout(reader: reader) { view }))
}

@available(visionOS @vsbcontainervalue@, *)
private struct VSBContainerValueKey: ContainerValueKey {
    static let defaultValue: Double? = nil
}

@available(visionOS @vsbcontainervalue@, *)
private extension SwiftUI.ContainerValues {
    var vsbNumber: Double? {
        get { self[VSBContainerValueKey.self] }
        set { self[VSBContainerValueKey.self] = newValue }
    }
}

@available(visionOS @vsbcontainervalue@, *)
@MainActor public func vsbreadcontainervalues(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let reader = vsbBorrow(raw, VSBSubviewValues.self).value
    let content = Group(subviews: view) { subviews in
        let _ = reader.update(subviews.map { $0.containerValues.vsbNumber })
        ForEach(subviews) { $0 }
    }
    return vsbRetain(AnyView(content))
}

@available(visionOS @vsbsearchselection@, *)
@MainActor private final class VSBSearchSelection {
    let input: VSBStringState
    let state = VSBObservedState<SwiftUI.TextSelection?>(nil) { _ in }
    private var subscription: AnyCancellable?

    init(_ input: VSBStringState) {
        self.input = input
        // @Published sends before replacement. Even canonically equivalent
        // text can have different storage offsets for the same grapheme.
        subscription = input.$value.dropFirst().sink { [weak self] next in
            guard let self, !self.input.equal(self.input.value, next) else { return }
            self.state.value = nil
        }
    }
}

@available(visionOS @vsbsearchselection@, *)
@MainActor public func vsbnewsearchselection(_ text: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(VSBSearchSelection(vsbBorrow(text, VSBStringState.self).value))
}

@available(visionOS @vsbsearchselection@, *)
@MainActor public func vsbsearchlength(_ raw: UnsafeMutableRawPointer) -> Int {
    vsbBorrow(raw, VSBSearchSelection.self).value.input.value.utf16.count
}

private func vsbSelectionRanges(_ text: String, _ offsets: UnsafePointer<Int32>?, _ count: Int) -> [Range<String.Index>]? {
    guard count > 0, let offsets else { return nil }
    var ranges = [Range<String.Index>]()
    for i in 0..<count {
        let start = Int(offsets[i * 2]), length = Int(offsets[i * 2 + 1])
        guard (length > 0 || count == 1),
              let range = Range(NSRange(location: start, length: length), in: text),
              range.lowerBound.samePosition(in: text) != nil,
              range.upperBound.samePosition(in: text) != nil else { return nil }
        ranges.append(range)
    }
    return ranges
}

@available(visionOS @vsbsearchselection@, *)
@MainActor public func vsbwritesearchselection(_ raw: UnsafeMutableRawPointer, _ offsets: UnsafePointer<Int32>?, _ count: Int) -> UInt8 {
    let owner = vsbBorrow(raw, VSBSearchSelection.self).value
    if count == 0 {
        owner.state.value = nil
        return 1
    }
    guard let ranges = vsbSelectionRanges(owner.input.value, offsets, count) else { return 0 }
    if count > 1 { owner.state.value = TextSelection(ranges: RangeSet(ranges)) }
    else if ranges[0].isEmpty { owner.state.value = TextSelection(insertionPoint: ranges[0].lowerBound) }
    else { owner.state.value = TextSelection(range: ranges[0]) }
    return 1
}

@available(visionOS @vsbsearchselection@, *)
@MainActor public func vsbreadsearchselection(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let owner = vsbBorrow(raw, VSBSearchSelection.self).value
    guard let value = owner.state.value else { return nil }
    let text = owner.input.value
    let ranges: [Range<String.Index>]
    switch value.indices {
    case .selection(let range): ranges = [range]
    case .multiSelection(let set): ranges = Array(set.ranges)
    @unknown default: return nil
    }
    var result = [Int32]()
    for range in ranges {
        guard range.lowerBound >= text.startIndex, range.upperBound <= text.endIndex,
              range.lowerBound.samePosition(in: text) != nil, range.upperBound.samePosition(in: text) != nil else { return nil }
        let offsets = NSRange(range, in: text)
        result.append(Int32(offsets.location))
        result.append(Int32(offsets.location + offsets.length))
    }
    return vsbCopyValues(result, MemoryLayout<Int32>.stride) { $1.storeBytes(of: $0, as: Int32.self) }
}

// wrapper:vsblayoutvalue
@MainActor public func vsblayoutvalue(_ me: UnsafeMutableRawPointer, _ value: Double) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    return vsbRetain(AnyView(view.layoutValue(key: VSBLayoutValueKey.self, value: value)))
}

// wrapper:vsbcontainervalue
@MainActor public func vsbcontainervalue(_ me: UnsafeMutableRawPointer, _ value: Double) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    return vsbRetain(AnyView(view.containerValue(\.vsbNumber, value)))
}

// wrapper:vsbsearchselection
@MainActor public func vsbsearchselection(_ me: UnsafeMutableRawPointer, _ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    let view = vsbBorrow(me, AnyView.self).value
    let owner = vsbBorrow(raw, VSBSearchSelection.self).value
    let content = VSBBoundContent(state: owner.state) { binding in AnyView(view.searchSelection(binding)) }
    return vsbRetain(AnyView(VSBActionLifetime(handler: owner, content: content)))
}
