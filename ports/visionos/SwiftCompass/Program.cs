using CoreGraphics;
using SwiftBindings.AppSwift;
using SwiftBindings.Spatial;
using SwiftBindings.SwiftUI;
using UIKit;

return UIApplication.Main(new App());

sealed class App : UIApplicationDelegate
{
    public override UIWindowSceneDelegate CreateSceneDelegate(UIWindowScene scene) => new CompassWindow();
}

sealed class CompassWindow : UIWindowSceneDelegate
{
    private UIWindow? window;

    public override void WillConnect(UIWindowScene scene)
    {
        // Convert a sample direction in the XZ plane to a clockwise heading in degrees.
        using var direction = Vector3D.CreateXYZ(1, 0, -1);
        using var angle = Angle.CreateRadians(Math.Atan2(direction.X, -direction.Z));
        using var compass = CompassView.CreateHeading(angle.Degrees);
        using var host = compass.CreateHostingController();
        host.PreferredContentSize = new CGSize(640, 580);
        window = new UIWindow(scene) { RootViewController = host };
        window.MakeKeyAndVisible();
    }

    public override void DidDisconnect(UIWindowScene scene)
    {
        window?.Dispose();
        window = null;
    }
}
