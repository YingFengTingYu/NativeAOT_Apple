using UIKit;

namespace SwiftBindings.SwiftUI;

/// <summary>A concrete SwiftUI view whose value and storage are owned by Swift.</summary>
public abstract class View : IDisposable
{
    /// <summary>Creates a UIKit controller containing a snapshot of this view's current value.</summary>
    public UIViewController CreateHostingController()
    {
        MainThread.VerifyAccess();
        return new UIViewController(CreateRetainedController());
    }

    /// <summary>Returns one retained UIHostingController, transferred to UIKit's managed wrapper.</summary>
    protected abstract nint CreateRetainedController();

    public abstract void Dispose();
}
