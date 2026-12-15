using CoreGraphics;
using Foundation;
using System.Runtime.InteropServices;
using UIKit;
using VisionOS;

return UIApplication.Main(new App(args.Contains("--check")));

sealed class App(bool verify) : UIApplicationDelegate
{
    public override UIWindowSceneDelegate CreateSceneDelegate(UIWindowScene scene) => new Window(verify);
}

sealed class Window(bool verify) : UIWindowSceneDelegate
{
    private readonly UILabel title = Label(49, bold: true);
    private readonly UILabel amount = Label(72, bold: true);
    private readonly UISlider slider = new() { MinimumValue = 0, MaximumValue = 100, Value = 65 };
    private readonly UIButton reset = new();
    private UIWindow? window;
    private bool checkedEvents;

    public override void WillConnect(UIWindowScene scene)
    {
        var controller = new UIViewController { PreferredContentSize = new CGSize(800, 560) };
        window = new UIWindow(scene) { RootViewController = controller };
        var root = controller.View!;
        root.BackgroundColor = UIColor.ColorWithRed(0.035, 0.073, 0.13, 0.90);
        var content = new UIView
        {
            Frame = new CGRect((root.Bounds.Width - 560) / 2, (root.Bounds.Height - 408) / 2, 560, 408),
            AutoresizingMask = UIViewAutoresizing.FlexibleLeftMargin | UIViewAutoresizing.FlexibleRightMargin |
                               UIViewAutoresizing.FlexibleTopMargin | UIViewAutoresizing.FlexibleBottomMargin
        };
        root.AddSubview(content);
        var caption = Label(20);
        caption.Text = $"{RuntimeInformation.FrameworkDescription}   •   UIKit   •   {Platform.OSVersion}";
        caption.TextColor = UIColor.SecondaryLabelColor;
        caption.Frame = new CGRect(0, 0, 560, 40);
        content.AddSubview(caption);
        var file = NSBundle.MainBundle!.PathForResource("Welcome", "txt")!;
        title.Text = File.ReadAllText(file).Trim();
        title.Frame = new CGRect(0, 42, 560, 68);
        content.AddSubview(title);
        amount.Frame = new CGRect(0, 138, 560, 94);
        amount.TextColor = UIColor.SystemTealColor;
        content.AddSubview(amount);
        slider.Frame = new CGRect(54, 255, 452, 48);
        slider.MinimumTrackTintColor = UIColor.SystemTealColor;
        slider.AddAction(UIControlEvents.ValueChanged, Refresh);
        content.AddSubview(slider);
        reset.Frame = new CGRect(200, 344, 160, 54);
        reset.SetTitle("Reset", UIControlState.Normal);
        reset.AddAction(UIControlEvents.PrimaryActionTriggered, () => { slider.Value = 65; Refresh(); });
        content.AddSubview(reset);
        Refresh();
        window.MakeKeyAndVisible();
        using var preferences = new UIWindowSceneGeometryPreferencesVision
        {
            MinimumSize = new CGSize(600, 460),
            ResizingRestrictions = UIWindowSceneResizingRestrictions.Freeform
        };
        if (verify && (preferences.MinimumSize.Width != 600 ||
                       preferences.ResizingRestrictions != UIWindowSceneResizingRestrictions.Freeform))
            throw new Exception("Invalid geometry preferences");
        scene.RequestGeometryUpdate(preferences);
    }

    public override void DidBecomeActive(UIWindowScene scene)
    {
        if (!verify || checkedEvents) return;
        checkedEvents = true;
        _ = Task.Run(async () =>
        {
            try
            {
                await MainThread.InvokeAsync(() =>
                {
                    if (scene.EffectiveGeometry == null || !MainThread.IsMainThread || title.Text != "Hello, visionOS" ||
                        title.Frame.Width != 560 || !Platform.IsVisionOS || window?.RootViewController == null)
                        throw new Exception("Invalid window state");
                    if (UIApplication.SharedApplication?.ConnectedScenes is not { Length: > 0 } ||
                        scene.Windows?.Any(w => w.RootViewController?.View?.Subviews?.Length > 0) != true ||
                        NSLocale.PreferredLanguages is not { Length: > 0 })
                        throw new Exception("Failed to enumerate scenes, windows or languages");
                    int count = 0;
                    using (slider.AddAction(UIControlEvents.ValueChanged, () => count++))
                    {
                        slider.Value = 23;
                        slider.SendActions(UIControlEvents.ValueChanged);
                    }
                    slider.SendActions(UIControlEvents.ValueChanged);
                    if (count != 1 || amount.Text != "23%") throw new Exception("Slider callback failed");
                    reset.SendActions(UIControlEvents.PrimaryActionTriggered);
                    if (amount.Text != "65%") throw new Exception("Button callback failed");
                    Console.WriteLine($"UIKit host PASS {NSBundle.MainBundle!.BundleIdentifier} {window.Bounds.Size}");
                });
            }
            catch (Exception ex) { Console.Error.WriteLine(ex); }
        });
    }

    private void Refresh() => amount.Text = $"{(int)slider.Value}%";

    private static UILabel Label(double size, bool bold = false) => new()
    {
        Font = bold ? UIFont.BoldSystemFontOfSize(size) : UIFont.SystemFontOfSize(size),
        TextAlignment = NSTextAlignment.Center
    };
}
