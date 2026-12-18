"""Retain Swift Any without coercing heterogeneous values to strings."""
SWIFT = """private typealias SwiftAny = Any

public func vsbanyobject(_ object: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer {
    vsbRetain(Unmanaged<AnyObject>.fromOpaque(object).takeUnretainedValue() as Any)
}

public func vsbanybridge(_ storage: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    let value = vsbBorrow(storage, Any.self).value
    guard let object = value as? Foundation.NSObject else { return nil }
    return Unmanaged.passRetained(object).toOpaque()
}

public func vsbanystring(_ bytes: UnsafeRawPointer?, _ count: Int) -> UnsafeMutableRawPointer {
    vsbRetain(vsbString(bytes, count) as Any)
}

public func vsbanytext(_ storage: UnsafeMutableRawPointer) -> UnsafeMutableRawPointer? {
    (vsbBorrow(storage, Any.self).value as? String).map(vsbCopy)
}

public func vsbanyinteger(_ value: Int64) -> UnsafeMutableRawPointer {
    vsbRetain(value as Any)
}

public func vsbanynumber(_ storage: UnsafeMutableRawPointer, _ number: UnsafeMutablePointer<Int64>) -> UInt8 {
    guard let value = vsbBorrow(storage, Any.self).value as? Int64 else { return 0 }
    number.pointee = value
    return 1
}"""

MANAGED = """namespace SwiftBindings {
    public sealed class SwiftAny : IDisposable {
        internal SwiftHandle Handle { get; }
        internal SwiftAny(nint retained) { Handle = new SwiftHandle(retained); }
        public void Dispose() => Handle.Dispose();

        [DllImport("__Internal", EntryPoint = "@vsbanyobject@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern nint Wrap(global::Foundation.ObjCHandle value);
        [DllImport("__Internal", EntryPoint = "@vsbanybridge@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern nint Bridge(SwiftHandle value);
        [DllImport("__Internal", EntryPoint = "@vsbanystring@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern nint Text([In] byte[] bytes, nint count);
        [DllImport("__Internal", EntryPoint = "@vsbanytext@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern nint ReadText(SwiftHandle value);
        [DllImport("__Internal", EntryPoint = "@vsbanyinteger@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern nint Integer(long value);
        [DllImport("__Internal", EntryPoint = "@vsbanynumber@")]
        [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
        private static extern byte Number(SwiftHandle value, out long result);

        public static SwiftAny FromObject(global::Foundation.NSObject value) {
            ArgumentNullException.ThrowIfNull(value);
            return new SwiftAny(Wrap(global::Foundation.SwiftFoundation.Borrow(value)));
        }
        public global::Foundation.NSObject? AsObject() {
            var retained = Bridge(Handle);
            return retained == 0 ? null : global::Foundation.SwiftFoundation.AdoptObject(retained);
        }
        public static SwiftAny FromString(string value) {
            var bytes = Encoding.UTF8.GetBytes(value);
            return new SwiftAny(Text(bytes, bytes.Length));
        }
        public string? AsString() {
            var bytes = ReadText(Handle);
            return bytes == 0 ? null : SwiftHandle.Read(bytes);
        }
        public static SwiftAny FromInt64(long value) => new SwiftAny(Integer(value));
        public long? AsInt64() => Number(Handle, out var result) == 0 ? null : result;
    }
}"""
