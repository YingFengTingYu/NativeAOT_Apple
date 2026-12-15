using SwiftBindings.AppSwift;
using SwiftBindings.SwiftUI;

bool check = args.Contains("--check") && VisionOS.Platform.IsSimulator;
bool windowOnly = args.Contains("--window-only");
using var window = ControlPanel.CreateSpaceId("gallery");
using var space = windowOnly ? null : Gallery.Create();
VisionApplication.ScenePhaseChanged += phase =>
{
    Console.WriteLine($"SwiftUI scene {phase}");
    if (check && phase == ScenePhase.Active)
    {
        check = false;
        if (windowOnly) Console.WriteLine("SwiftUI window PASS");
        else _ = ProbeSpace();
    }
};
return VisionApplication.Main(window, space, immersiveSpaceId: "gallery");

static async Task ProbeSpace()
{
    try
    {
        var result = await VisionApplication.OpenImmersiveSpaceAsync();
        Console.WriteLine($"SwiftUI space {result}");
        if (result != OpenImmersiveSpaceResult.Opened) return;
        await Task.Delay(1200);
        await VisionApplication.DismissImmersiveSpaceAsync();
        Console.WriteLine("SwiftUI immersion PASS");
    }
    catch (Exception error) { Console.Error.WriteLine(error); }
}
