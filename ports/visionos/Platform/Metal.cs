using Foundation;
using System.Runtime.InteropServices;

namespace Metal;

// The reference platform exposes the same retained protocol results as bgen.
public interface IMTLDevice : IDisposable
{
    string Name { get; }
    ulong RegistryId { get; }
}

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

internal sealed class MetalDevice(nint retained) : NSObject(retained), IMTLDevice
{
    [DllImport("__Internal")] private static extern ulong NAMetalDeviceRegistryId(ObjCHandle device);
    [DllImport("__Internal")] private static extern nint NAMetalDeviceName(ObjCHandle device);
    public ulong RegistryId => NAMetalDeviceRegistryId(NativeHandle);
    public string Name => ReadString(NAMetalDeviceName(NativeHandle))!;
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
