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

public abstract class NSObject : IDisposable
{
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
    [DllImport("__Internal")] private static extern nint NAArrayCopyString(ObjCHandle array, nuint index);

    internal static string ReadArrayString(ObjCHandle array, nuint index) =>
        ReadString(NAArrayCopyString(array, index)) ?? throw new InvalidOperationException("Invalid string in array.");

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
