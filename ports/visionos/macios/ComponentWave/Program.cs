using System.Numerics;
using SwiftBindings.RealityKit;
using SwiftBindings.Spatial;
using SwiftBindings.SwiftUI;
using UIKit;

using var wave = new Wave();
using var title = Text.CreateVerbatim("Wave   ·   Tap to pause or resume");
using var font = Font.Title2;
using var heading = title.Font(font);
using var view = heading.AsAnyView();
using var padded = view.Padding(18);
using var glass = GlassBackgroundDisplayMode.Always;
using var panel = padded.GlassBackgroundEffect(glass);
using var control = panel.OnTapGesture(1, wave.Toggle);
using var caption = Attachment.Create("control", control);
using var scene = RealityView.CreateWithAttachments(wave.Build, [caption]);
using var configuration = new SceneConfiguration();
using var style = VolumetricWindowStyle.Volumetric;
using var volume = configuration.WindowStyle(style);
using var cm = UnitLength.Centimeters;
using var sized = volume.DefaultSize(110, 64, 52, cm);
return VisionApplication.Main(sized, scene);

sealed class Wave : IDisposable
{
    const int Count = 25;
    readonly List<(Entity Entity, EntityComponentSet Set, Transform Pose)> bars = [];
    EventSubscription? frames;
    bool paused;
    float phase;
    int updates;

    public void Toggle() => paused = !paused;

    public void Build(RealityViewContent content, RealityViewAttachments labels)
    {
        Dispose();
        (phase, updates, paused) = (0, 0, false);
        using var root = Entity.Create();
        content.Add(root);

        using var label = labels.Entity("control") ?? throw new InvalidOperationException("Missing control");
        using var control = label.AsEntity();
        control.Position = new Vector3(0, -0.25f, 0.105f);
        root.AddChild(control, false);
        using var ease = AnimationTimingFunction.EaseOut;
        using var entrance = control.Move(Matrix4x4.CreateTranslation(0, -0.19f, 0.105f), root, 0.35, ease);

        using var rail = MeshResource.GenerateBox(new Vector3(0.94f, 0.028f, 0.16f), 0.012f);
        using var slate = UIColor.FromRGBA(0.09f, 0.13f, 0.2f, 1);
        using var finish = SimpleMaterial.Create(slate, 0.32f);
        using var baseModel = ModelEntity.Create(rail, finish);
        using var stand = baseModel.AsEntity();
        stand.Position = new Vector3(0, -0.128f, 0);
        root.AddChild(stand, false);

        using var mesh = MeshResource.GenerateBox(new Vector3(0.026f, 0.2f, 0.052f), 0.012f);
        for (int i = 0; i < Count; i++)
        {
            float t = (float)i / (Count - 1);
            var rgb = t < 0.5f
                ? Vector3.Lerp(new(0.08f, 0.9f, 0.82f), new(0.33f, 0.38f, 1), 2 * t)
                : Vector3.Lerp(new(0.33f, 0.38f, 1), new(1, 0.36f, 0.23f), 2 * t - 1);
            using var tint = UIColor.FromRGBA(rgb.X, rgb.Y, rgb.Z, 1);
            using var paint = SimpleMaterial.Create(tint, 0.26f);
            using var model = ModelComponent.CreateMeshMaterials(mesh, [paint]);
            var bar = Entity.Create();
            var set = bar.Components;
            var pose = Transform.Identity;
            bars.Add((bar, set, pose));
            Place(i, pose);
            set.Set(model, pose);
            root.AddChild(bar, false);
        }
        frames = content.Subscribe(SceneEvents.Update, e => Step((float)e.DeltaTime));
    }

    void Place(int i, Transform pose)
    {
        float x = i - (Count - 1) / 2f;
        float height = 0.19f + 0.095f * MathF.Sin(0.37f * x - phase)
            + 0.045f * MathF.Sin(0.63f * x + phase * 2);
        pose.Scale = new Vector3(1, height / 0.2f, 1);
        pose.Translation = new Vector3(x * 0.036f, -0.114f + height / 2, 0.026f * MathF.Cos(0.25f * x));
    }

    void Step(float seconds)
    {
        if (paused) return;
        phase = (phase + seconds * 2) % MathF.Tau;
        for (int i = 0; i < bars.Count; i++)
        {
            var (_, set, pose) = bars[i];
            Place(i, pose);
            set.Set(pose);
        }
        if (updates < 30 && ++updates == 30)
        {
            var (entity, _, expected) = bars[Count / 2];
            using var current = entity.Components;
            using var model = current.Get<ModelComponent>();
            using var actual = current.Get<Transform>();
            if (model == null || actual == null ||
                Vector3.Distance(actual.Translation, expected.Translation) > 0.0001f ||
                Vector3.Distance(actual.Scale, expected.Scale) > 0.0001f)
                throw new InvalidOperationException("Component writeback failed");
            VerifyModels(entity);
            Console.WriteLine("Component wave verified after 30 updates");
        }
    }

    void VerifyModels(Entity member)
    {
        using var scene = member.Scene ?? throw new InvalidOperationException("Missing scene");
        using var model = ComponentType.ModelComponent;
        using var filter = EntityQueryPredicate.Has(model);
        using var query = EntityQuery.CreateWhere(filter);
        using var result = scene.PerformQuery(query);
        using var iterator = result.MakeIterator();
        var missing = bars.Select(bar => bar.Entity.Id).ToHashSet();
        while (missing.Count > 0)
        {
            using var entity = iterator.Next();
            if (entity == null) throw new InvalidOperationException($"Missing {missing.Count} models");
            missing.Remove(entity.Id);
        }
        Console.WriteLine($"Scene query matched all {Count} bars");
    }

    public void Dispose()
    {
        frames?.Dispose();
        frames = null;
        foreach (var (bar, set, pose) in bars)
        {
            pose.Dispose();
            set.Dispose();
            bar.Dispose();
        }
        bars.Clear();
    }
}
