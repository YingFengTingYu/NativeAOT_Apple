global using SwiftFoundationUrl = Foundation.NSURL;

namespace Foundation;

// Only the reference platform uses raw retained handles. The macios
// platform adopts the same +1 handoff via its registered NSObject peers.
internal static class SwiftFoundation
{
    internal static ObjCHandle Borrow(NSObject? value) => NSObject.HandleOf(value);
    internal static NSURL AdoptUrl(nint retained) => new(retained);
    internal static NSBundle AdoptBundle(nint retained) => new(retained);
    internal static NSError AdoptError(nint retained) => new(retained);
    internal static global::UIKit.UIColor AdoptColor(nint retained) => new(retained);
    internal static NSData AdoptData(nint retained) => new(retained);
}
