private struct VSBRotorItem: Identifiable {
    let id: String
    let label: String
    let prepare: VSBViewAction?
}

private struct VSBRotorItems {
    var items: [VSBRotorItem] = []
    var ids: Set<String> = []
}

public func vsbrotoritems() -> UnsafeMutableRawPointer {
    vsbRetain(VSBRotorItems())
}

public func vsbrotorappend(_ raw: UnsafeMutableRawPointer, _ id: UnsafeRawPointer?, _ idCount: Int,
                            _ label: UnsafeRawPointer?, _ count: Int, _ prepare: UnsafeMutableRawPointer?) -> UInt8 {
    let state = vsbBorrow(raw, VSBRotorItems.self)
    let key = vsbString(id, idCount)
    guard state.value.ids.insert(key).inserted else { return 0 }
    let action = prepare.map { vsbBorrow($0, VSBViewAction.self).value }
    let item = VSBRotorItem(id: key, label: vsbString(label, count), prepare: action)
    state.value.items.append(item)
    return 1
}

private struct VSBRotorRanges {
    let text: String
    var ranges: [Range<String.Index>] = []
}

public func vsbrotorranges(_ bytes: UnsafeRawPointer?, _ count: Int) -> UnsafeMutableRawPointer {
    vsbRetain(VSBRotorRanges(text: vsbString(bytes, count)))
}

public func vsbrotoraddinterval(_ raw: UnsafeMutableRawPointer, _ start: Int, _ length: Int) -> UInt8 {
    let storage = vsbBorrow(raw, VSBRotorRanges.self)
    let text = storage.value.text
    guard let range = Range(NSRange(location: start, length: length), in: text),
          range.lowerBound.samePosition(in: text) != nil,
          range.upperBound.samePosition(in: text) != nil else { return 0 }
    storage.value.ranges.append(range)
    return 1
}
