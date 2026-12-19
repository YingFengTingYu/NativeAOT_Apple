using System;
using System.Collections.Concurrent;
using System.Runtime.InteropServices;

namespace Legacy;

[StructLayout(LayoutKind.Sequential)]
public readonly struct CGPoint
{
    public readonly NFloat X, Y;
}

[StructLayout(LayoutKind.Sequential)]
public readonly struct NSRange(nuint location, nuint length)
{
    public readonly nuint Location = location, Length = length;
}

[StructLayout(LayoutKind.Sequential)]
public readonly struct Acceleration(double x, double y, double z)
{
    public readonly double X = x, Y = y, Z = z;
}

public readonly ref struct AutoreleasePool
{
    readonly nint token;
    [DllImport("__Internal")] static extern nint objc_autoreleasePoolPush();
    [DllImport("__Internal")] static extern void objc_autoreleasePoolPop(nint token);
    public AutoreleasePool() => token = objc_autoreleasePoolPush();
    public void Dispose() => objc_autoreleasePoolPop(token);
}

// Object results follow Cocoa ownership. Hold a +1 reference for objects that
// outlive a pool. Delegates and callbacks use statically rooted AOT entry points.
public static unsafe class ObjC
{
    static readonly ConcurrentDictionary<string, nint> selectors = new(), classes = new(), symbols = new();
    [DllImport("__Internal")] static extern nint sel_registerName(string name);
    [DllImport("__Internal")] static extern nint objc_getClass(string name);
    [DllImport("__Internal")] static extern nint objc_getProtocol(string name);
    [DllImport("__Internal")] static extern nint objc_allocateClassPair(nint parent, string name, nuint extra);
    [DllImport("__Internal")] static extern void objc_registerClassPair(nint cls);
    [DllImport("__Internal")] static extern void objc_disposeClassPair(nint cls);
    [DllImport("__Internal")] static extern byte class_addProtocol(nint cls, nint protocol);
    [DllImport("__Internal")] static extern byte class_addMethod(nint cls, nint sel, nint imp, string types);
    [DllImport("__Internal")] static extern nint dlsym(nint scope, string name);
    [DllImport("__Internal")] static extern void free(nint p);
    [DllImport("__Internal")] static extern void dispatch_async_f(nint queue, nint context, delegate* unmanaged[Cdecl]<nint, void> call);
    [DllImport("__Internal")] public static extern nint LegacyPermissionBlock(nint context, delegate* unmanaged[Cdecl]<nint, byte, void> callback);
    [DllImport("__Internal")] public static extern nint LegacyObjectBlock(delegate* unmanaged[Cdecl]<nint, void> callback);
    [DllImport("__Internal")] public static extern nint LegacyCompletionBlock(nint context, delegate* unmanaged[Cdecl]<nint, void> callback);
    [DllImport("__Internal")] public static extern void LegacyInvokeObject(nint block, nint arg);
    [DllImport("__Internal")] public static extern void LegacyInvokeDisposition(nint block, nint disposition);
    [DllImport("__Internal")] public static extern void LegacyInvokeChallenge(nint block, nint disposition, nint credential);

    public static nint Selector(string name) => selectors.GetOrAdd(name, static x => sel_registerName(x));
    public static nint Class(string name) => classes.GetOrAdd(name, static x => objc_getClass(x));
    public static nint Symbol(string name) => symbols.GetOrAdd(name, static x =>
        dlsym(-2, x) is var ptr && ptr != 0 ? ptr : throw new EntryPointNotFoundException(x));
    public static nint Field(string name) => *(nint*)Symbol(name);
    public static void Post(nint context, delegate* unmanaged[Cdecl]<nint, void> call) =>
        dispatch_async_f(Symbol("_dispatch_main_q"), context, call);
    public static bool Responds(nint obj, string sel) => NSObject.RespondsToSelector(obj, Selector(sel)) != 0;
    public static nint Alloc(string name) => Messaging.IntPtr_objc_msgSend(Class(name), Selector("alloc"));
    public static nint New(string name) => NSObject.Init(Alloc(name));
    public static nint String(string? text)
    {
        if (text == null) return 0;
        nint p = Marshal.StringToCoTaskMemUTF8(text);
        try { return NSString.StringWithUTF8String(p); }
        finally { Marshal.FreeCoTaskMem(p); }
    }
    public static string? Text(nint obj) => obj == 0 ? null : Marshal.PtrToStringUTF8(NSString.UTF8String(obj));
    internal static void ThrowIfError(nint error)
    {
        if (error == 0) return;
        try { throw new InvalidOperationException(Marshal.PtrToStringUTF8(error)); }
        finally { free(error); }
    }

    public static nint Register(string name, string parent, string[] protocols,
        params (string Selector, nint Implementation, string Encoding)[] methods)
    {
        nint cls = objc_allocateClassPair(Class(parent), name, 0);
        if (cls == 0) throw new TypeLoadException(name);
        try
        {
            foreach (string protocol in protocols)
            {
                nint p = objc_getProtocol(protocol);
                if (p != 0) class_addProtocol(cls, p);
            }
            foreach (var entry in methods)
                if (class_addMethod(cls, Selector(entry.Selector), entry.Implementation, entry.Encoding) == 0)
                    throw new MissingMethodException(name, entry.Selector);
            objc_registerClassPair(cls);
            classes[name] = cls;
            return cls;
        }
        catch { objc_disposeClassPair(cls); throw; }
    }
}
