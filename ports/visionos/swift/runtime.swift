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

// Native arrays are copied while the arguments are pinned. The header counts
// elements, not bytes. Release the resulting allocation with vsbfree.
private func vsbCopyValues<T>(_ values: [T], _ stride: Int,
                              _ write: (T, UnsafeMutableRawPointer) -> Void) -> UnsafeMutableRawPointer {
    let header = MemoryLayout<Int>.stride
    let data = UnsafeMutableRawPointer.allocate(byteCount: header + values.count * stride,
                                               alignment: MemoryLayout<Double>.alignment)
    data.storeBytes(of: values.count, as: Int.self)
    for (index, value) in values.enumerated() {
        write(value, data + header + index * stride)
    }
    return data
}

private func vsbIdentifiers(_ bytes: UnsafeRawPointer?, _ count: Int) -> [Foundation.UUID] {
    (0..<count).map { i in
        Foundation.UUID(uuid: bytes!.loadUnaligned(fromByteOffset: i * 16, as: uuid_t.self))
    }
}

private func vsbCopyIdentifiers(_ values: [Foundation.UUID]) -> UnsafeMutableRawPointer {
    vsbCopyValues(values, 16) { value, output in output.storeBytes(of: value.uuid, as: uuid_t.self) }
}

// Take a snapshot of a dictionary. String key equality must be checked in
// Swift because distinct C# keys may be canonically equivalent here.
private struct VSBMap {
    var keys = Set<String>()
    var pairs: [(String, AnyObject)] = []
}

private func vsbPackMap<V>(_ values: [String: V]) -> UnsafeMutableRawPointer {
    vsbRetain(VSBMap(pairs: values.map { ($0.key, VSBStorage($0.value) as AnyObject) }))
}

private func vsbUnpackMap<V>(_ raw: UnsafeMutableRawPointer, _: V.Type) -> [String: V] {
    Dictionary(uniqueKeysWithValues: vsbBorrow(raw, VSBMap.self).value.pairs.map {
        ($0.0, ($0.1 as! VSBStorage<V>).value)
    })
}

public func vsbnewmap() -> UnsafeMutableRawPointer { vsbRetain(VSBMap()) }

public func vsbmapstring(_ bytes: UnsafeRawPointer?, _ count: Int) -> UnsafeMutableRawPointer {
    vsbRetain(vsbString(bytes, count))
}

public func vsbmapadd(_ raw: UnsafeMutableRawPointer, _ bytes: UnsafeRawPointer?, _ count: Int,
                      _ value: UnsafeMutableRawPointer) -> UInt8 {
    let box = vsbBorrow(raw, VSBMap.self)
    let key = vsbString(bytes, count)
    guard box.value.keys.insert(key).inserted else { return 0 }
    box.value.pairs.append((key, Unmanaged<AnyObject>.fromOpaque(value).takeUnretainedValue()))
    return 1
}

public func vsbmapcount(_ raw: UnsafeMutableRawPointer) -> Int {
    vsbBorrow(raw, VSBMap.self).value.pairs.count
}

public func vsbmapkey(_ raw: UnsafeMutableRawPointer, _ index: Int) -> UnsafeMutableRawPointer {
    vsbCopy(vsbBorrow(raw, VSBMap.self).value.pairs[index].0)
}

public func vsbmapvalue(_ raw: UnsafeMutableRawPointer, _ index: Int) -> UnsafeMutableRawPointer {
    Unmanaged.passRetained(vsbBorrow(raw, VSBMap.self).value.pairs[index].1).toOpaque()
}

public func vsbmaptext(_ raw: UnsafeMutableRawPointer, _ index: Int) -> UnsafeMutableRawPointer {
    vsbCopy((vsbBorrow(raw, VSBMap.self).value.pairs[index].1 as! VSBStorage<String>).value)
}
