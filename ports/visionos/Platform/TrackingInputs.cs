using Foundation;
using System.Runtime.InteropServices;

namespace Foundation
{
    // These CF objects are not NSObject peers. SafeHandle protects each
    // synchronous borrow and balances the Create retain via NARelease.
    internal static class TrackingImage
    {
        [DllImport("__Internal")]
        private static extern unsafe nint NACopyTrackingImage(int width, int height, byte* bytes, int pixelBuffer);

        internal static unsafe ObjCHandle Copy(int width, int height, ReadOnlySpan<byte> bytes, bool pixelBuffer)
        {
            ArgumentOutOfRangeException.ThrowIfNegativeOrZero(width);
            ArgumentOutOfRangeException.ThrowIfNegativeOrZero(height);
            if (bytes.Length != checked(width * height * 4))
                throw new ArgumentException("Expected tightly packed BGRA8 pixels.", nameof(bytes));
            fixed (byte* p = bytes)
            {
                var image = NACopyTrackingImage(width, height, p, pixelBuffer ? 1 : 0);
                if (image == 0) throw new InvalidOperationException("Unable to allocate a tracking image.");
                return new ObjCHandle(image);
            }
        }
    }
}

namespace CoreGraphics
{
    public sealed class CGImage : IDisposable
    {
        internal ObjCHandle NativeHandle { get; }
        private CGImage(ObjCHandle handle) => NativeHandle = handle;
        /// <summary>Copies tightly packed, premultiplied BGRA8 rows into independent storage.</summary>
        public static CGImage CreateBgra(int width, int height, ReadOnlySpan<byte> pixels) =>
            new(TrackingImage.Copy(width, height, pixels, pixelBuffer: false));
        public void Dispose() => NativeHandle.Dispose();
    }
}

namespace CoreVideo
{
    public sealed class CVPixelBuffer : IDisposable
    {
        internal ObjCHandle NativeHandle { get; }
        private CVPixelBuffer(ObjCHandle handle) => NativeHandle = handle;
        /// <summary>Copies tightly packed, premultiplied BGRA8 rows into independent storage.</summary>
        public static CVPixelBuffer CreateBgra(int width, int height, ReadOnlySpan<byte> pixels) =>
            new(TrackingImage.Copy(width, height, pixels, pixelBuffer: true));
        public void Dispose() => NativeHandle.Dispose();
    }
}

namespace GameController
{
    public interface IGCDevice : IDisposable { }

    public sealed class GCController : NSObject, IGCDevice
    {
        [DllImport("__Internal")] private static extern nint NAExtendedController();
        private GCController(nint retained) : base(retained) { }
        public static GCController GetExtendedGamepadController() => new(NAExtendedController());
    }
}
