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

    /// <summary>Transfers an initialized SwiftUI.AnyView to the platform application host.</summary>
    protected virtual nint ExportView() => throw new NotSupportedException("Regenerate the SwiftUI binding with this SDK.");
    internal nint Export() => ExportView();

    public abstract void Dispose();
}
