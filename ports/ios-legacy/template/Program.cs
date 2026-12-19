using UIKit;

return UIApplication.Run(state =>
{
    var bounds = UIApplication.Bounds;
    UIApplication.SetText($"HelloLegacy\n.NET 11 NativeAOT · ARM{System.IntPtr.Size * 8}\n{state}\n{bounds.Width} × {bounds.Height}");
});
