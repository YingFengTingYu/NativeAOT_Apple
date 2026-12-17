global using SwiftFoundationUrl = Foundation.NSURL;

namespace Foundation;

// Only the reference platform uses raw retained handles. The macios
// platform adopts the same +1 handoff via its registered NSObject peers.
internal static class SwiftFoundation
{
    internal static ObjCHandle Borrow(NSObject? value) => NSObject.HandleOf(value);
    internal static ObjCHandle BorrowImage(global::CoreGraphics.CGImage value) => value.NativeHandle;
    internal static ObjCHandle BorrowPixels(global::CoreVideo.CVPixelBuffer value) => value.NativeHandle;
    internal static ObjCHandle BorrowDevice(global::GameController.IGCDevice value) =>
        value is global::GameController.GCController controller ? controller.NativeHandle :
        throw new ArgumentException("Expected a native GCDevice.", nameof(value));
    internal static NSItemProvider AdoptItemProvider(nint retained) => new(retained);
    internal static NSCharacterSet AdoptCharacterSet(nint retained) => new(retained);
    internal static NSLocale AdoptLocale(nint retained) => new(retained);
    internal static NSCalendar AdoptCalendar(nint retained) => new(retained);
    internal static NSTimeZone AdoptTimeZone(nint retained) => new(retained);
    internal static NSUndoManager AdoptUndoManager(nint retained) => new(retained);
    internal static NSUserActivity AdoptUserActivity(nint retained) => new(retained);
    internal static NSURL AdoptUrl(nint retained) => new(retained);
    internal static NSBundle AdoptBundle(nint retained) => new(retained);
    internal static NSError AdoptError(nint retained) => new(retained);
    internal static global::UIKit.UIColor AdoptColor(nint retained) => new(retained);
    internal static global::Metal.IMTLDevice AdoptMetalDevice(nint retained) => new global::Metal.MetalDevice(retained);
    internal static global::Metal.IMTLBuffer AdoptMetalBuffer(nint retained) => new global::Metal.MetalBuffer(retained);
    internal static global::Metal.IMTLTexture AdoptMetalTexture(nint retained) => new global::Metal.MetalTexture(retained);
    internal static global::Metal.IMTLCommandQueue AdoptMetalCommandQueue(nint retained) => new global::Metal.MetalCommandQueue(retained);
    internal static NSData AdoptData(nint retained) => new(retained);
}
