using System.Numerics;
using SwiftBindings.RealityKit;
using UIKit;
using SwiftBindings.AppSwift;
using SwiftBindings.SwiftUI;

bool check = args.Contains("--check") && VisionOS.Platform.IsSimulator;
bool windowOnly = args.Contains("--window-only");
using var window = ControlPanel.CreateSpaceId("gallery");
RealityViewContent? borrowed = null;
using var space = windowOnly ? null : new RealityView(content =>
{
    using var mesh = MeshResource.GenerateSphere(0.12f);
    using var tint = UIColor.SystemMintColor!;
    using var material = SimpleMaterial.Create(tint, 0.3f);
    using var model = ModelEntity.Create(mesh, material);
    using var sphere = model.AsEntity();
    sphere.Position = new Vector3(-0.5f, 1.4f, -1.4f);
    sphere.Name = "mint";
    content.Add(sphere);
    content.Remove(sphere);
    content.Add(sphere);
    var items = content.GetEntities();
    try
    {
        if (!items.Any(x => x.Id == sphere.Id && x.Name == "mint"))
            throw new Exception("RealityView entity lookup failed");
    }
    finally { foreach (var item in items) item.Dispose(); }
    borrowed = content;
    Console.WriteLine("RealityView content PASS");
}, content =>
{
    if (borrowed == null) return;
    try
    {
        _ = borrowed.GetEntities();
        throw new Exception("A borrowed content handle escaped its callback");
    }
    catch (ObjectDisposedException) { Console.WriteLine("RealityView update PASS"); }
    borrowed = null;
});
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
