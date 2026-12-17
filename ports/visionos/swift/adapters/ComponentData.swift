// Keep the JSON structure. Passing a JSON string itself to RealityKit
// would encode the entire component as one String field.
private enum VSBComponentData: Codable {
    case null, boolean(Bool), signed(Int64), unsigned(UInt64), number(Double)
    case text(String), list([Self]), object([String: Self])

    init(from decoder: any Decoder) throws {
        let source = try decoder.singleValueContainer()
        if source.decodeNil() { self = .null }
        else if let b = try? source.decode(Bool.self) { self = .boolean(b) }
        else if let n = try? source.decode(Int64.self) { self = .signed(n) }
        else if let n = try? source.decode(UInt64.self) { self = .unsigned(n) }
        else if let f = try? source.decode(Double.self) { self = .number(f) }
        else if let s = try? source.decode(String.self) { self = .text(s) }
        else if let a = try? source.decode([Self].self) { self = .list(a) }
        else { self = .object(try source.decode([String: Self].self)) }
    }

    func encode(to encoder: any Encoder) throws {
        var target = encoder.singleValueContainer()
        switch self {
        case .null: try target.encodeNil()
        case .boolean(let b): try target.encode(b)
        case .signed(let n): try target.encode(n)
        case .unsigned(let n): try target.encode(n)
        case .number(let f): try target.encode(f)
        case .text(let s): try target.encode(s)
        case .list(let a): try target.encode(a)
        case .object(let o): try target.encode(o)
        }
    }
}

// wrapper:vsbsetrepresentation
@MainActor public func vsbsetrepresentation(_ set: UnsafeMutableRawPointer, _ name: UnsafeRawPointer,
                                           _ nameSize: Int, _ json: UnsafeRawPointer,
                                           _ jsonSize: Int) -> UnsafeMutableRawPointer? {
    do {
        let data = Foundation.Data(bytes: json, count: jsonSize)
        let value = try Foundation.JSONDecoder().decode(VSBComponentData.self, from: data)
        try vsbBorrow(set, RealityKit.Entity.ComponentSet.self).value.set(
            qualifiedComponentName: vsbString(name, nameSize), representation: value)
        return nil
    } catch { return vsbCopy(String(describing: error)) }
}
