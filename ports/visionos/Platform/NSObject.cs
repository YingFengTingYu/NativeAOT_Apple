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

    public virtual void Dispose()
    {
        handle.Dispose();
        GC.SuppressFinalize(this);
    }
}
