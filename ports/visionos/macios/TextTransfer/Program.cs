using CoreGraphics;
using SwiftBindings.SwiftUI;
using UIKit;

using var demo = new TransferWindow();
return UIApplication.Main(demo.Connect, demo.Activate);

sealed class TransferWindow : IDisposable
{
    const string Message = "星港 07  ·  Ocean Terminal";
    readonly bool verify = Environment.GetCommandLineArgs().Contains("--verify");
    const string Key = "terminal-07";
    readonly TextDragSource source = new(() => new TextDragItem(Key, Message));
    readonly List<UIHostingController> hosts = [];
    readonly List<NSLayoutConstraint> constraints = [];
    UIWindow? window;
    UIViewController? root;
    StringBinding? destination;
    UIButton? button;
    bool activated;
    bool loading;

    public void Connect(UIWindowScene scene)
    {
        DisposeWindow();
        activated = false;
        root = new UIViewController();
        root.View!.BackgroundColor = UIColor.SystemBackground;

        using var heading = Text.CreateVerbatim("拖动卡片，或点按下方按钮");
        using var headingFont = Font.Title2;
        using var title = heading.Font(headingFont);
        Place(title, -158, 60);

        using var label = Text.CreateVerbatim(Message);
        using var labelFont = Font.Title;
        using var styled = label.Font(labelFont);
        using var body = styled.AsAnyView();
        using var padded = body.Padding(22);
        using var display = GlassBackgroundDisplayMode.Always;
        using var panel = padded.GlassBackgroundEffect(display);
        if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 27))
        {
            using var container = new TextDragContainer(ids =>
                ids.Where(id => id == Key).Select(id => new TextDragItem(id, Message)).ToArray());
            using var sourceView = panel.Draggable(Key, null);
            using var card = sourceView.DragTextContainer(container, null);
            Place(card, -66, 100);
        }
        else
        {
            using var preview = label.AsAnyView();
            using var card = panel.DraggableText(Message, preview);
            Place(card, -66, 100);
        }

        destination = new StringBinding("", value => UpdateButton(value));
        using var field = TextField.Create("把卡片拖到这里", destination);
        using var border = RoundedBorderTextFieldStyle.Create();
        using var rounded = field.TextFieldStyle(border);
        using var center = TextAlignment.Center;
        using var aligned = rounded.MultilineTextAlignment(center);
        using var input = aligned.Font(headingFont);
        using var target = input.DropTextDestination(Receive, targeted =>
            UpdateButton(targeted ? null : destination?.Value ?? ""));
        Place(target, 44, 80);

        button = UIButton.FromType(UIButtonType.System);
        button.BackgroundColor = UIColor.SystemBlue;
        button.Layer.CornerRadius = 28;
        button.ClipsToBounds = true;
        button.SetTitle("读取卡片文本", UIControlState.Normal);
        button.SetTitleColor(UIColor.White, UIControlState.Normal);
        button.PrimaryActionTriggered += Read;
        root.View.AddSubview(button);
        Position(button, 148, 56, 240);

        NSLayoutConstraint.ActivateConstraints(constraints.ToArray());
        window = new UIWindow(scene) { RootViewController = root };
        window.MakeKeyAndVisible();
        Console.WriteLine("Text transfer window ready");
    }

    void Place(SwiftBindings.SwiftUI.View content, int y, int height)
    {
        var host = new UIHostingController(content);
        hosts.Add(host);
        root!.AddChildViewController(host);
        var view = host.View!;
        view.BackgroundColor = UIColor.Clear;
        root.View!.AddSubview(view);
        Position(view, y, height, null);
        host.DidMoveToParentViewController(root);
    }

    void Position(UIView view, int y, int height, int? width)
    {
        var parent = root!.View!;
        view.TranslatesAutoresizingMaskIntoConstraints = false;
        constraints.Add(view.CenterXAnchor.ConstraintEqualTo(parent.CenterXAnchor));
        constraints.Add(view.CenterYAnchor.ConstraintEqualTo(parent.CenterYAnchor, y));
        constraints.Add(view.HeightAnchor.ConstraintEqualTo(height));
        constraints.Add(width.HasValue ? view.WidthAnchor.ConstraintEqualTo(width.Value)
            : view.WidthAnchor.ConstraintEqualTo(parent.WidthAnchor, 0.75f));
    }

    public void Activate(UIWindowScene scene)
    {
        if (activated) return;
        activated = true;
        using var preferences = new UIWindowSceneGeometryPreferencesVision(new CGSize(680, 470)) {
            MinimumSize = new CGSize(500, 410),
            MaximumSize = new CGSize(1080, 720)
        };
        scene.RequestGeometryUpdate(preferences, error => Console.Error.WriteLine(error.LocalizedDescription));
        if (verify) button?.SendActionForControlEvents(UIControlEvent.PrimaryActionTriggered);
    }

    void UpdateButton(string? value) =>
        button?.SetTitle(value == null ? "松开以填入" : value == Message ? "清空输入框" : "读取卡片文本",
            UIControlState.Normal);

    bool Receive(string[] texts, CGPoint location)
    {
        if (destination == null || texts.Length == 0) return false;
        destination.Value = string.Join(" · ", texts);
        UpdateButton(destination.Value);
        return true;
    }

    async void Read(object? sender, EventArgs args)
    {
        var current = button;
        if (loading || current == null || destination == null) return;
        if (destination.Value == Message)
        {
            destination.Value = "";
            UpdateButton(destination.Value);
            return;
        }
        loading = true;
        current.Enabled = false;
        try
        {
            var accepted = await source.TryDropAsync(default,
                (texts, point) => current == button && Receive(texts, point)).WaitAsync(TimeSpan.FromSeconds(6));
            await MainThread.InvokeAsync(() =>
            {
                if (current != button || destination == null) return;
                if (!accepted || destination.Value != Message)
                    throw new InvalidOperationException("Text did not round-trip");
                Console.WriteLine("Core Transferable text destination accepted PASS");
                Console.WriteLine("Native button to Swift text binding PASS");
            });
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error);
            await MainThread.InvokeAsync(() =>
            {
                if (current == button) current.SetTitle("重试", UIControlState.Normal);
            });
        }
        finally
        {
            await MainThread.InvokeAsync(() =>
            {
                loading = false;
                if (current == button) current.Enabled = true;
            });
        }
    }

    void DisposeWindow()
    {
        if (button != null) button.PrimaryActionTriggered -= Read;
        button?.Dispose();
        button = null;
        button = null;
        foreach (var constraint in constraints) constraint.Dispose();
        constraints.Clear();
        foreach (var host in hosts) host.Dispose();
        hosts.Clear();
        destination?.Dispose();
        destination = null;
        window?.Dispose();
        root?.Dispose();
    }

    public void Dispose()
    {
        DisposeWindow();
        source.Dispose();
    }
}
