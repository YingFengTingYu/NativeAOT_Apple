using System.Runtime.InteropServices;

namespace Foundation;

/// <summary>One Objective-C retain. P/Invoke takes a SafeHandle reference for every call.</summary>
internal sealed class ObjCHandle : SafeHandle
{
    internal static readonly ObjCHandle Nil = new(0);
    internal ObjCHandle(nint value) : base(0, true) => SetHandle(value);
    public override bool IsInvalid => handle == 0;

    [DllImport("__Internal")] private static extern void NARelease(nint obj);

    protected override bool ReleaseHandle()
    {
        NARelease(handle);
        return true;
    }
}

public partial class NSObject : IDisposable
{
    [DllImport("__Internal")] private static extern nint NACast(
        ObjCHandle obj, [MarshalAs(UnmanagedType.LPUTF8Str)] string className);

    private readonly ObjCHandle handle;
    internal NSObject(nint retained)
    {
        if (retained == 0) throw new InvalidOperationException("The Objective-C initializer returned nil.");
        handle = new ObjCHandle(retained);
    }

    internal ObjCHandle NativeHandle
    {
        get
        {
            ObjectDisposedException.ThrowIf(handle.IsClosed, this);
            return handle;
        }
    }

    internal static ObjCHandle HandleOf(NSObject? value) => value?.NativeHandle ?? ObjCHandle.Nil;

    internal static unsafe string? ReadString(nint copy)
    {
        if (copy == 0) return null;
        try { return Marshal.PtrToStringUTF8(copy); }
        finally { NativeMemory.Free((void*)copy); }
    }

    [DllImport("__Internal")] private static extern nuint NAArrayCount(ObjCHandle array);
    [DllImport("__Internal")] internal static extern nint NAArrayRetain(ObjCHandle array, nuint index);
    [DllImport("__Internal")] private static extern nint NAArrayStringData(ObjCHandle array, nuint index);
    [DllImport("__Internal")] private static extern nint NAArrayCreate(nuint count);
    [DllImport("__Internal")] private static extern void NAArrayAppend(ObjCHandle array, ObjCHandle item, int text);
    [DllImport("__Internal")] private static extern nint NAArraySnapshot(ObjCHandle array, int asSet);

    internal static string ReadArrayString(ObjCHandle array, nuint index)
    {
        using var data = new NSData(NAArrayStringData(array, index));
        return System.Text.Encoding.UTF8.GetString(data.ToArray());
    }

    internal static ObjCHandle? WriteArray<T>(T[]? values, bool asSet) where T : class
    {
        if (values == null) return null;
        using var builder = new ObjCHandle(NAArrayCreate((nuint)values.Length));
        foreach (var value in values)
        {
            if (value is NSObject obj)
                NAArrayAppend(builder, obj.NativeHandle, 0);
            else if (value is string text)
            {
                using var data = NSData.FromBytes(System.Text.Encoding.UTF8.GetBytes(text));
                NAArrayAppend(builder, data.NativeHandle, 1);
            }
            else throw new ArgumentException("A collection requires non-null objects or strings.", nameof(values));
        }
        return new ObjCHandle(NAArraySnapshot(builder, asSet ? 1 : 0));
    }

    internal static T[]? ReadArray<T>(nint retained, Func<ObjCHandle, nuint, T> read)
    {
        if (retained == 0) return null;
        using var array = new ObjCHandle(retained);
        var result = new T[checked((int)NAArrayCount(array))];
        for (int index = 0; index < result.Length; ++index)
            result[index] = read(array, (nuint)index);
        return result;
    }

    public virtual void Dispose()
    {
        handle.Dispose();
        GC.SuppressFinalize(this);
    }
}

/// <summary>An Objective-C class reference, including app-defined scene and delegate classes.</summary>
public sealed class ObjCClass : NSObject
{
    internal ObjCClass(nint retained) : base(retained) { }

    [DllImport("__Internal")] private static extern nint NAClassNamed([MarshalAs(UnmanagedType.LPUTF8Str)] string name);
    [DllImport("__Internal")] private static extern nint NAClassName(ObjCHandle type);

    public string Name => ReadString(NAClassName(NativeHandle))!;

    public static ObjCClass? FromName(string name)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(name);
        var type = NAClassNamed(name);
        return type == 0 ? null : new ObjCClass(type);
    }
}

/// <summary>A string object for APIs that take or return an untyped Objective-C object.</summary>
public sealed class NSString : NSObject
{
    internal NSString(nint retained) : base(retained) { }

    [DllImport("__Internal")] private static extern nint NAStringCreate(byte[] bytes, nuint length);
    [DllImport("__Internal")] private static extern nint NAStringBytes(ObjCHandle text);

    public static NSString FromString(string text)
    {
        ArgumentNullException.ThrowIfNull(text);
        var bytes = System.Text.Encoding.UTF8.GetBytes(text);
        return new NSString(NAStringCreate(bytes, (nuint)bytes.Length));
    }

    public override string ToString()
    {
        using var data = new NSData(NAStringBytes(NativeHandle));
        return System.Text.Encoding.UTF8.GetString(data.ToArray());
    }
}

/// <summary>A process-wide Objective-C selector, including all argument labels and colons.</summary>
public sealed class ObjCSelector
{
    [DllImport("__Internal")] private static extern nint NASelector([MarshalAs(UnmanagedType.LPUTF8Str)] string name);
    [DllImport("__Internal")] private static extern nint NASelectorName(nint selector);

    internal ObjCSelector(nint address) => Address = address;
    internal nint Address { get; }
    public string Name => Marshal.PtrToStringUTF8(NASelectorName(Address))!;

    public ObjCSelector(string name)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(name);
        if (name.Contains('\0')) throw new ArgumentException("Selector names must not contain NUL.", nameof(name));
        Address = NASelector(name);
    }
}

public partial class NSAttributedString
{
    [DllImport("__Internal")] private static extern int NAIsLiteralFormat(ObjCHandle format);

    private static void RequireLiteralFormat(NSAttributedString? format)
    {
        ArgumentNullException.ThrowIfNull(format);
        if (NAIsLiteralFormat(format.NativeHandle) == 0)
            throw new NotSupportedException("This overload accepts literal attributed text and escaped %% only.");
    }
}
