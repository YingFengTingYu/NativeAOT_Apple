using System.Numerics;
using SwiftBindings.AppSwift;
using SwiftBindings.RealityKit;
using SwiftBindings.SwiftUI;
using UIKit;

const string spaceId = "gallery";
using var window = ControlPanel.CreateSpaceId(spaceId);
using var gallery = new RealityView(content =>
{
    using var mesh = MeshResource.GenerateSphere(0.12f);
    using var tint = UIColor.SystemMintColor!;
    using var material = SimpleMaterial.Create(tint, 0.3f);
    using var model = ModelEntity.Create(mesh, material);
    using var sphere = model.AsEntity();
    sphere.Position = new Vector3(-0.5f, 1.4f, -1.4f);
    content.Add(sphere);
});
VisionApplication.ScenePhaseChanged += phase => Console.WriteLine($"Scene phase {phase}");
return VisionApplication.Main(window, gallery, immersiveSpaceId: spaceId);
