import Foundation

// Swift owns the layout of values, including resilient structs. Only retained boxes cross the ABI.
private final class VSBStorage<Element> {
    var value: Element
    init(_ value: Element) { self.value = value }
}

private func vsbRetain<T>(_ value: T) -> UnsafeMutableRawPointer {
    Unmanaged.passRetained(VSBStorage(value)).toOpaque()
}

private func vsbBorrow<T>(_ pointer: UnsafeMutableRawPointer, _: T.Type) -> VSBStorage<T> {
    Unmanaged<VSBStorage<T>>.fromOpaque(pointer).takeUnretainedValue()
}

private func vsbString(_ bytes: UnsafeRawPointer?, _ length: Int) -> String {
    String(decoding: UnsafeRawBufferPointer(start: bytes, count: length), as: UTF8.self)
}

private func vsbCopy(_ string: String) -> UnsafeMutableRawPointer {
    let count = string.utf8.count
    let size = MemoryLayout<Int>.size
    let data = UnsafeMutableRawPointer.allocate(byteCount: size + count, alignment: MemoryLayout<Int>.alignment)
    data.storeBytes(of: count, as: Int.self)
    let bytes = UnsafeMutableBufferPointer(start: (data + size).bindMemory(to: UInt8.self, capacity: count), count: count)
    _ = bytes.initialize(from: string.utf8)
    return data
}

public func vsbrelease(_ pointer: UnsafeMutableRawPointer) {
    if Thread.isMainThread {
        Unmanaged<AnyObject>.fromOpaque(pointer).release()
    } else {
        let address = UInt(bitPattern: pointer)
        DispatchQueue.main.async {
            Unmanaged<AnyObject>.fromOpaque(UnsafeMutableRawPointer(bitPattern: address)!).release()
        }
    }
}

public func vsbfree(_ pointer: UnsafeMutableRawPointer) {
    pointer.deallocate()
}

// Retain type-specific storage, not pointers into a temporary Swift array.
private func vsbPackArray<T>(_ values: [T]) -> UnsafeMutableRawPointer {
    vsbRetain(values.map { VSBStorage($0) as AnyObject })
}

private func vsbUnpackArray<T>(_ list: UnsafeMutableRawPointer, _: T.Type) -> [T] {
    vsbBorrow(list, [AnyObject].self).value.map { ($0 as! VSBStorage<T>).value }
}

public func vsbnewarray() -> UnsafeMutableRawPointer { vsbRetain([AnyObject]()) }

public func vsbappendarray(_ list: UnsafeMutableRawPointer, _ item: UnsafeMutableRawPointer) {
    let value = Unmanaged<AnyObject>.fromOpaque(item).takeUnretainedValue()
    vsbBorrow(list, [AnyObject].self).value.append(value)
}

public func vsbarraycount(_ list: UnsafeMutableRawPointer) -> Int {
    vsbBorrow(list, [AnyObject].self).value.count
}

public func vsbarrayat(_ list: UnsafeMutableRawPointer, _ index: Int) -> UnsafeMutableRawPointer {
    Unmanaged.passRetained(vsbBorrow(list, [AnyObject].self).value[index]).toOpaque()
}
