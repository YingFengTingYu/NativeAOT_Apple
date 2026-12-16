using Foundation;
using System.Runtime.InteropServices;

namespace Metal;

// The reference platform exposes the same retained protocol results as bgen.
public interface IMTLBuffer : IDisposable
{
    nuint Length { get; }
    /// <summary>Borrowed CPU pointer valid only while the buffer is alive. May be zero for private storage.</summary>
    nint Contents { get; }
}

public interface IMTLTexture : IDisposable
{
    nuint Width { get; }
    nuint Height { get; }
}

public interface IMTLCommandQueue : IDisposable
{
    string? Label { get; }
}

internal sealed class MetalBuffer(nint retained) : NSObject(retained), IMTLBuffer
{
    [DllImport("__Internal")] private static extern nuint NAMetalBufferLength(ObjCHandle buffer);
    [DllImport("__Internal")] private static extern nint NAMetalBufferContents(ObjCHandle buffer);
    public nuint Length => NAMetalBufferLength(NativeHandle);
    public nint Contents => NAMetalBufferContents(NativeHandle);
}

internal sealed class MetalTexture(nint retained) : NSObject(retained), IMTLTexture
{
    [DllImport("__Internal")] private static extern nuint NAMetalTextureWidth(ObjCHandle texture);
    [DllImport("__Internal")] private static extern nuint NAMetalTextureHeight(ObjCHandle texture);
    public nuint Width => NAMetalTextureWidth(NativeHandle);
    public nuint Height => NAMetalTextureHeight(NativeHandle);
}

internal sealed class MetalCommandQueue(nint retained) : NSObject(retained), IMTLCommandQueue
{
    [DllImport("__Internal")] private static extern nint NAMetalQueueLabel(ObjCHandle queue);
    public string? Label => ReadString(NAMetalQueueLabel(NativeHandle));
}
