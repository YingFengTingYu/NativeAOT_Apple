using System.Numerics;
using SwiftBindings.RealityKit;
using SwiftBindings.Spatial;
using SwiftBindings.SwiftUI;
using UIKit;

using var flat = Label("unlit", "Unlit");
using var matte = Label("simple", "Simple");
using var metal = Label("pbr", "Physically based");
using var scene = RealityView.CreateWithAttachments(Build, [flat, matte, metal]);
using var options = new SceneConfiguration();
using var style = VolumetricWindowStyle.Volumetric;
using var volume = options.WindowStyle(style);
using var cm = UnitLength.Centimeters;
using var sized = volume.DefaultSize(112, 56, 56, cm);
return VisionApplication.Main(sized, scene);

static Attachment Label(string key, string title)
{
    using var text = Text.CreateVerbatim(title);
    using var font = Font.Title2;
    using var heading = text.Font(font);
    using var view = heading.AsAnyView();
    using var padded = view.Padding(16);
    using var glass = GlassBackgroundDisplayMode.Always;
    using var panel = padded.GlassBackgroundEffect(glass);
    return Attachment.Create(key, panel);
}

static void Build(RealityViewContent scene, RealityViewAttachments labels)
{
    using var root = Entity.Create();
    scene.Add(root);

    // All three objects share the same mesh and sRGB tint.
    using var sphere = MeshResource.GenerateSphere(0.123f);
    using var tint = UIColor.FromRGBA(1, 0.46f, 0.17f, 1);
    using var unlit = UnlitMaterial.CreateColorApplyPostProcessToneMap(tint, false);
    using var simple = SimpleMaterial.Create(tint, 0.68f);
    using var physical = PhysicallyBasedMaterial.Create();
    using var color = PhysicallyBasedMaterialBaseColor.CreateTintTexture(tint, null);
    using var roughness = PhysicallyBasedMaterialRoughness.CreateScaleTexture(0.2f, null);
    using var metallic = PhysicallyBasedMaterialMetallic.CreateScaleTexture(0.92f, null);
    physical.BaseColor = color;
    physical.Roughness = roughness;
    physical.Metallic = metallic;

    using var plate = MeshResource.GenerateBox(new Vector3(0.28f, 0.018f, 0.28f), 0.008f);
    using var slate = UIColor.FromRGBA(0.17f, 0.22f, 0.29f, 1);
    using var stone = SimpleMaterial.Create(slate, 0.6f);
    Show("unlit", -0.34f, unlit);
    Show("simple", 0, simple);
    Show("pbr", 0.34f, physical);
    Console.WriteLine("Material gallery ready");

    void Show(string key, float x, IMaterial material)
    {
        using var model = ModelEntity.Create(sphere, material);
        using var ball = model.AsEntity();
        ball.Position = new Vector3(x, 0.045f, 0);
        root.AddChild(ball, false);

        using var baseModel = ModelEntity.Create(plate, stone);
        using var stand = baseModel.AsEntity();
        stand.Position = new Vector3(x, -0.087f, 0);
        root.AddChild(stand, false);

        using var label = labels.Entity(key) ?? throw new InvalidOperationException(key);
        using var caption = label.AsEntity();
        caption.Position = new Vector3(x, -0.16f, 0.11f);
        root.AddChild(caption, false);
    }
}
