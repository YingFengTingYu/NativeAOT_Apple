private func vsbMirror(_ raw: UnsafeMutableRawPointer) -> Swift.Mirror {
    vsbBorrow(raw, Swift.Mirror.self).value
}

public func vsbmirrortype(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbCopy(String(reflecting: vsbMirror(raw).subjectType))
}

public func vsbmirrorstyle(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbMirror(raw).displayStyle.map { vsbCopy(String(describing: $0)) }
}

public func vsbmirrorsuper(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbMirror(raw).superclassMirror.map { vsbRetain($0) }
}

public func vsbmirrorcount(_ raw: UnsafeMutableRawPointer) -> Int {
    vsbMirror(raw).children.count
}

public func vsbmirrorchild(_ raw: UnsafeMutableRawPointer, _ index: Int) -> UnsafeMutableRawPointer? {
    let children = vsbMirror(raw).children
    guard index >= 0,
          let position = children.index(children.startIndex, offsetBy: index, limitedBy: children.endIndex),
          position != children.endIndex else { return nil }
    return vsbRetain(children[position])
}

private func vsbChild(_ raw: UnsafeMutableRawPointer) -> Swift.Mirror.Child {
    vsbBorrow(raw, Swift.Mirror.Child.self).value
}

public func vsbchildlabel(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    vsbChild(raw).label.map(vsbCopy)
}

public func vsbchildtype(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbCopy(String(reflecting: type(of: vsbChild(raw).value)))
}

public func vsbchilddescription(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbCopy(String(describing: vsbChild(raw).value))
}

public func vsbchildmirror(_ raw: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(Swift.Mirror(reflecting: vsbChild(raw).value))
}

public func vsbchildnumber(_ raw: UnsafeMutableRawPointer, _ output: UnsafeMutablePointer<Double>) -> UInt8 {
    switch vsbChild(raw).value {
    case let d as Double: output.pointee = d
    case let f as Float: output.pointee = Double(f)
    case let c as CGFloat: output.pointee = Double(c)
    default: return 0
    }
    return 1
}
