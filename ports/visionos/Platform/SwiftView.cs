using UIKit;

namespace SwiftBindings.SwiftUI;

/// <summary>A concrete SwiftUI view whose value and storage are owned by Swift.</summary>
public abstract class View : IDisposable
{
    /// <summary>Copies this view into a SwiftUI.AnyView that can be styled independently.</summary>
    public AnyView AsAnyView()
    {
        MainThread.VerifyAccess();
        return AnyView.FromExport(ExportView());
    }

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

public sealed partial class UIHostingController
{
    // This platform's UIViewController constructor consumes the Swift +1.
    private UIHostingController(nint retained) : base(retained) { }
    private static UIViewController? AdoptChild(nint retained) => retained == 0 ? null : new UIViewController(retained);
    private global::Foundation.ObjCHandle HostHandle => NativeHandle;
}
