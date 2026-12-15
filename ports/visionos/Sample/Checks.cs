using CoreGraphics;
using Foundation;
using UIKit;
using VisionOS;

// Added only to the simulator probe. The user template ships Program.cs alone.
sealed partial class Window
{
    private bool checkedEvents;

    public override void DidBecomeActive(UIWindowScene scene)
    {
        if (!Environment.GetCommandLineArgs().Contains("--check") || checkedEvents) return;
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
                    using var preferences = new UIWindowSceneGeometryPreferencesVision
                    {
                        MinimumSize = new CGSize(600, 460),
                        ResizingRestrictions = UIWindowSceneResizingRestrictions.Freeform
                    };
                    if (preferences.MinimumSize.Width != 600 ||
                        preferences.ResizingRestrictions != UIWindowSceneResizingRestrictions.Freeform)
                        throw new Exception("Invalid geometry preferences");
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
}
