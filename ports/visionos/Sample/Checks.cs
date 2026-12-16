using SwiftBindings.ARKit;
using SwiftBindings.Spatial;
using SwiftBindings.Simd;
using System.Numerics;
using CoreGraphics;
using Foundation;
using QuartzCore;
using UIKit;
using VisionOS;
using WebKit;

// Added only to the simulator probe. The user template ships Program.cs alone.
sealed partial class App
{
    internal static int Events;
    internal static int ApplicationEvents;
    internal static int BackgroundEvents;

    public override void DidRegisterForRemoteNotifications(UIApplication app, NSData token)
    {
        if (token.ToArray().SequenceEqual(new byte[] { 0, 255, 23 })) BackgroundEvents |= 1;
    }

    public override void DidFailToRegisterForRemoteNotifications(UIApplication app, NSError error)
    {
        if (error.Domain == "org.nativeaot.probe" && error.Code == 42) BackgroundEvents |= 2;
    }

    public override async Task<UIBackgroundFetchResult> DidReceiveRemoteNotificationAsync(UIApplication app, NSDictionary info)
    {
        await Task.Yield();
        return info.GetString("payload") == "新数据" ? UIBackgroundFetchResult.NewData : UIBackgroundFetchResult.Failed;
    }

    public override async Task HandleEventsForBackgroundURLSessionAsync(UIApplication app, string identifier)
    {
        await Task.Yield();
        if (identifier == "org.nativeaot.session") Interlocked.Or(ref BackgroundEvents, 4);
    }

    public override async Task<NSDictionary?> HandleWatchKitExtensionRequestAsync(UIApplication app, NSDictionary? info)
    {
        await Task.Yield();
        if (info == null) return null;
        var response = new NSMutableDictionary();
        if (info.GetString("message") == "测试") response.SetString("reply", "收到");
        return response;
    }

    public override NSObject? HandlerForIntent(UIApplication app, Intents.INIntent intent) =>
        intent.SuggestedInvocationPhrase == "本地探针" ? intent : null;

    internal static bool Probing;
    internal static UIWindow? TestWindow;

    public override UISceneConfiguration? ConfigurationForConnecting(UIApplication app, UISceneSession session,
        UISceneConnectionOptions options)
    {
        var configuration = session.Configuration;
        if (configuration?.Role == session.Role && options != null) ApplicationEvents |= 1;
        return configuration;
    }

    public override bool WillFinishLaunching(UIApplication app, NSDictionary? options)
    {
        if (options?.GetString("probe") == "开始") ApplicationEvents |= 64;
        return base.WillFinishLaunching(app, options);
    }

    public override bool FinishedLaunching(UIApplication app, NSDictionary? options)
    {
        if (options?.GetString("probe") == "结束") ApplicationEvents |= 128;
        return base.FinishedLaunching(app, options);
    }

    public override void DidFinishLaunching(UIApplication app)
    {
        using var prior = Window;
        try
        {
            Window = TestWindow;
            using var current = Window;
            if (current?.RootViewController != null) ApplicationEvents |= 2;
        }
        finally { Window = prior; }
    }

    public override void ShouldRequestHealthAuthorization(UIApplication app) => ApplicationEvents |= 4;
    public override bool ShouldAllowExtensionPoint(UIApplication app, string identifier) => identifier != "blocked";
    public override bool ShouldAutomaticallyLocalizeKeyCommands(UIApplication app) => !Probing;
    public override bool ShouldSaveSecureApplicationState(UIApplication app, NSCoder coder) => Probing;
    public override bool ShouldRestoreSecureApplicationState(UIApplication app, NSCoder coder) => Probing;
    public override void WillEncodeRestorableState(UIApplication app, NSCoder coder)
    {
        coder.EncodeIntegerForKey(314, "sample");
        ApplicationEvents |= 8;
    }

    public override void DidDecodeRestorableState(UIApplication app, NSCoder coder)
    {
        if (coder.DecodeIntegerForKey("sample") == 314) ApplicationEvents |= 16;
    }

    public override UIViewController? ViewControllerForRestoration(UIApplication app, string[] path, NSCoder coder)
    {
        if (path is not ["root", "页面"] || coder.DecodeIntegerForKey("sample") != 314) return null;
        ApplicationEvents |= 32;
        return new UIViewController { Title = "controller" };
    }

    public override bool WillFinishLaunching(UIApplication app) { Events |= 1; return true; }
    public override void DidReceiveMemoryWarning(UIApplication app) => Events |= 2;
    public override void SignificantTimeChange(UIApplication app) => Events |= 4;
    public override void ProtectedDataWillBecomeUnavailable(UIApplication app) => Events |= 8;
    public override void ProtectedDataDidBecomeAvailable(UIApplication app) => Events |= 16;
    public override void DidDiscardSceneSessions(UIApplication app, UISceneSession[] sessions)
    {
        if (sessions.Length == 1 && sessions[0].PersistentIdentifier != null) Events |= 32;
    }
}

sealed partial class Window
{
    private const string ActivityType = "org.nativeaot.test";
    private int activities;
    private bool checkedEvents;

    [System.Runtime.InteropServices.DllImport("__Internal")]
    private static extern int TestActivityCallbacks();

    [System.Runtime.InteropServices.DllImport("__Internal")]
    private static extern int TestShortcutResult();

    [System.Runtime.InteropServices.DllImport("__Internal")]
    private static extern int TestBackgroundResult();

    public override UIInterfaceOrientationMask SupportedInterfaceOrientations(UIWindowScene scene) =>
        UIInterfaceOrientationMask.Landscape;

    public override async Task<bool> PerformShortcutAsync(UIWindowScene scene, UIApplicationShortcutItem item)
    {
        await Task.Yield();
        return item.Type == "probe" && item.LocalizedTitle == "快捷操作";
    }


    public override NSUserActivity StateRestorationActivity(UIWindowScene scene) =>
        new NSUserActivity(ActivityType) { Title = "恢复 ✓" };

    public override void WillContinueUserActivity(UIWindowScene scene, string type)
    {
        if (type == ActivityType) activities |= 1;
    }

    public override void ContinueUserActivity(UIWindowScene scene, NSUserActivity activity)
    {
        if (activity.ActivityType == ActivityType) activities |= 2;
    }

    public override void DidUpdateUserActivity(UIWindowScene scene, NSUserActivity activity)
    {
        if (activity.Title == "恢复 ✓") activities |= 4;
    }

    public override void RestoreInteractionState(UIWindowScene scene, NSUserActivity? activity)
    {
        if (activity == null) activities |= 32;
        else if (activity.Title == "恢复 ✓") activities |= 8;
    }

    public override void DidFailToContinueUserActivity(UIWindowScene scene, string type, NSError error)
    {
        if (type == ActivityType && error.Code == 42) activities |= 16;
    }

    private bool connected;

    public override void WillConnect(UIWindowScene scene, UISceneConnectionOptions options)
    {
        connected = options.URLContexts is not { Length: > 0 } && scene.Session != null;
        WillConnect(scene);
    }

    public override void OpenURLContexts(UIWindowScene scene, UIOpenURLContext[] contexts)
    {
        if (checkedEvents && MainThread.IsMainThread && contexts is [{ URL: { } url, Options: not null }])
            Console.WriteLine($"UIKit URL PASS {url.Scheme} {url.Host} {url.Path}");
    }

    private void CheckSwift()
    {
        using var entity = SwiftBindings.RealityKit.Entity.Create();
        entity.Name = "实体 🌈";
        CheckHierarchy(entity);
        CheckSpatial();
        using var match = entity.FindEntity(entity.Name);
        using var text = SwiftBindings.SwiftUI.Text.CreateVerbatim(entity.Name);
        using var bold = text.Bold();
        using var custom = SwiftBindings.AppSwift.ProbeView.CreateName(entity.Name);
        if (custom.Name != entity.Name) throw new Exception("SwiftUI view data failed");
        using var erased = custom.AsAnyView();
        using var font = SwiftBindings.SwiftUI.Font.Title2;
        using var title = erased.Font(font);
        using var padded = title.Padding(4);
        using var color = SwiftBindings.SwiftUI.Color.Blue;
        using var shadow = padded.Shadow(color, 3, 1, 2);
        using var styled = shadow.Tint(null);
        using var label = bold.AsAnyView();
        using var unlimited = label.LineLimit(null);
        using var shifted = unlimited.Offset(2, 3);
        using var root = window!.RootViewController!;
        foreach (var value in new SwiftBindings.SwiftUI.View[] { bold, custom, styled, shifted })
        {
            using var host = value.CreateHostingController();
            using var content = host.View!;
            root.AddChildViewController(host);
            content.Frame = new CGRect(10, 10, 300, 60);
            root.View!.AddSubview(content);
            host.DidMoveToParentViewController(root);
            using var attached = content.Window;
            if (attached == null) throw new Exception("SwiftUI view did not attach to the UIKit window");
            host.WillMoveToParentViewController(null);
            content.RemoveFromSuperview();
            host.RemoveFromParentViewController();
        }
        using var angle = SwiftBindings.SwiftUI.Angle.CreateDegrees(90);
        using var v = SwiftBindings.Spatial.Vector3D.CreateXYZ(3, 4, 12);
        using var unit = v.Normalized;
        using var sphere = SwiftBindings.RealityKit.MeshResource.GenerateSphere(0.2f);
        using var world = SwiftBindings.ARKit.WorldTrackingProvider.Create();
        using var state = world.State;
        var pose = Matrix4x4.CreateTranslation(0.25f, -0.5f, -1);
        using var anchor = SwiftBindings.ARKit.WorldAnchor.CreateOriginFromAnchorTransform(pose);
        if (anchor.Id == Guid.Empty || anchor.OriginFromAnchorTransform != pose)
            throw new Exception("ARKit WorldAnchor UUID or transform failed");
        if (string.IsNullOrEmpty(state.Description) || sphere.ExpectedMaterialCount < 1 ||
            Math.Abs(unit.Dot(unit) - 1) > 1e-10)
            throw new Exception("Swift provider state, mesh or vector operation failed");
        if (entity.Name != "实体 🌈" || match?.Id != entity.Id || entity.FindEntity("missing") != null ||
            v.Length != 13 || Math.Abs(angle.Radians - Math.PI / 2) > 1e-10)
            throw new Exception("Swift framework bindings failed");
        Console.WriteLine($"Swift frameworks PASS worldTracking={SwiftBindings.ARKit.WorldTrackingProvider.IsSupported}");
    }

    private static void CheckSpatial()
    {
        using var point = Point3D.CreateXYZ(1, 2, 3);
        using var offset = Vector3D.CreateXYZ(6, 3, -5);
        using var transform = AffineTransform3D.CreateTranslation(offset);
        using var moved = point.Applying(transform);
        using var back = moved.Unapplying(transform);
        using var rigid = Pose3D.CreateTransform(transform);
        using var invalid = Pose3D.Create(new Matrix4x4());
        if (moved.X != 7 || moved.Y != 5 || moved.Z != -2 || back.Distance(point) > 1e-9 ||
            rigid == null || invalid != null)
            throw new Exception("Spatial translation or failable pose failed");

        using var size = Size3D.CreateWidthHeightDepth(2, 2, 2);
        using var box = Rect3D.CreateOriginSize(point, size);
        var corners = box.CornerPoints;
        try
        {
            using var rebuilt = Rect3D.CreatePoints(corners);
            if (corners.Length != 8 || !Rect3D.AreEqual(rebuilt, box) || !box.Contains(corners))
                throw new Exception("Swift geometry array failed");
        }
        finally { foreach (var corner in corners) corner.Dispose(); }
        using var ray = Ray3D.CreateOriginDirection(new Vector3(0, 3, 4), Vector3.UnitX);
        using var axis = RotationAxis3D.UnitZ;
        using var angle = Angle2D.CreateDegrees(90);
        using var rotation = Rotation3D.CreateAngleAxis(angle, axis);
        using var right = Vector3D.Right;
        using var up = right.Rotated(rotation);
        if (!ray.Intersects(box) || Math.Abs(up.Y - 1) > 1e-9)
            throw new Exception("Spatial ray or axis-angle rotation failed");
        using var twice = Vector3D.Multiply(2, offset);
        using var negative = Vector3D.Negate(offset);
        using var zero = Vector3D.Add(offset, negative);
        Vector3D.AddAssign(offset, offset);
        if (!zero.IsZero || !Vector3D.AreEqual(twice, offset))
            throw new Exception("Spatial operators or aliased operands failed");
        var translation = new Double3(1 + 1e-12, -99.125, 2.5);
        var matrix = new Double4x3(new(1, 0, 0), new(0, 2, 0), new(0, 0, 3), translation);
        using var affine = AffineTransform3D.CreateMatrix(matrix);
        using var projection = ProjectiveTransform3D.CreateMatrix(affine.Matrix4x4);
        using var identity = Rotation3D.Create(new QuaternionD(0, 0, 0, 1));
        using var precise = Point3D.Create(translation);
        if (affine.Matrix != matrix || affine.Matrix3x3.C2.Z != 3 ||
            projection.Matrix.C3 != new Double4(translation.X, translation.Y, translation.Z, 1) ||
            !identity.IsIdentity || identity.Quaternion.W != 1 || precise.Vector != translation)
            throw new Exception("Spatial SIMD lanes or double precision failed");
        Console.WriteLine("Spatial geometry PASS");
    }

    private static void CheckHierarchy(SwiftBindings.RealityKit.Entity parent)
    {
        using var child = SwiftBindings.RealityKit.Entity.Create();
        child.Name = "child";
        parent.AddChild(child, false);
        using var owner = child.Parent;
        using var found = parent.FindEntity(child.Name);
        using var listed = parent.GetChildren().Single();
        if (listed.Id != child.Id) throw new Exception("RealityKit child enumeration failed");
        if (owner?.Id != parent.Id || found?.Id != child.Id)
            throw new Exception("RealityKit parent/child identity failed");
        var p = new Vector3(3, 4, 5);
        var q = Quaternion.CreateFromAxisAngle(Vector3.UnitY, MathF.PI / 2);
        var scale = new Vector3(2, 3, 4);
        child.Position = p;
        child.Orientation = q;
        child.Scale = scale;
        var matrix = Matrix4x4.CreateScale(scale) * Matrix4x4.CreateFromQuaternion(q) * Matrix4x4.CreateTranslation(p);
        var expected = Vector3.Transform(Vector3.One, matrix);
        var actual = child.TransformMatrix(parent);
        if (child.PositionRelativeTo(parent) != p || child.Scale != scale ||
            MathF.Abs(Quaternion.Dot(q, child.Orientation)) < 0.9999f ||
            Vector3.Distance(Vector3.Transform(Vector3.One, actual), expected) > 0.0001f ||
            Vector3.Distance(child.ConvertPositionTo(Vector3.One, parent), expected) > 0.0001f)
            throw new Exception("RealityKit SIMD conversion failed");
        using var clone = parent.Clone(true);
        using var copy = clone.FindEntity(child.Name);
        if (copy == null || copy.Id == child.Id) throw new Exception("RealityKit clone failed");
        child.SetTransformMatrix(Matrix4x4.CreateTranslation(-p), parent);
        if (child.Position != -p) throw new Exception("RealityKit matrix input failed");
        child.RemoveFromParent(true);
        if (child.Parent != null || parent.FindEntity(child.Name) != null)
            throw new Exception("RealityKit detach failed");
        Console.WriteLine("RealityKit hierarchy and System.Numerics PASS");
    }

    private static void CheckTrackingImages()
    {
        var bytes = new byte[63 * 48 * 4];
        for (int i = 0; i < bytes.Length; i += 4)
        {
            bytes[i] = (byte)(i / 4);
            bytes[i + 3] = 255;
        }
        try
        {
            using var invalid = CGImage.CreateBgra(64, 48, bytes);
            throw new Exception("Accepted a truncated pixel array");
        }
        catch (ArgumentException) { }
        using var cg = CGImage.CreateBgra(63, 48, bytes);
        using var cv = CoreVideo.CVPixelBuffer.CreateBgra(63, 48, bytes);
        Array.Clear(bytes);
        var size = new CGSize(0.315, 0.24);
        using var first = ReferenceImage.Create(cg, size);
        using var second = ReferenceImage.Create(cv, size, ImageIO.CGImagePropertyOrientation.Down);
        cg.Dispose();
        cv.Dispose();
        first.Name = "CG";
        second.Name = "CV";
        foreach (var image in new[] { first, second })
            if (Math.Abs(image.PhysicalSize.Width - size.Width) > 1e-5 ||
                Math.Abs(image.PhysicalSize.Height - size.Height) > 1e-5)
                throw new Exception("Lost physical reference size");
        if (first.Name != "CG" || second.Name != "CV") throw new Exception("Reference images alias");
        if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26))
        {
            using var controller = GameController.GCController.GetExtendedGamepadController();
            using var source = AccessorySource.Device(controller);
            controller.Dispose();
            if (string.IsNullOrEmpty(source.Description)) throw new Exception("Lost controller source");
        }
        Console.WriteLine("ARKit tracking inputs PASS");
    }

    private static async Task CheckARKit()
    {
        CheckTrackingImages();
        using var session = ARKitSession.Create();
        using var world = WorldTrackingProvider.Create();
        using var state = world.State;
        if (state.Kind != ProviderState.Initialized) throw new Exception("Unexpected initial ARKit state");
        using var neutral = HandSkeleton.NeutralPose;
        if (string.IsNullOrEmpty(neutral.Description) ||
            !HandTrackingProvider.RequiredAuthorizations.Contains(ARKitSession.AuthorizationType.HandTracking) ||
            !PlaneDetectionProvider.RequiredAuthorizations.Contains(ARKitSession.AuthorizationType.WorldSensing))
            throw new Exception("ARKit provider metadata failed");
        if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 26))
        {
            using var floor = SurfaceClassification.Floor;
            using var decoded = SurfaceClassification.CreateRawValue(floor.RawValue);
            if (decoded?.RawValue != floor.RawValue) throw new Exception("Lost surface classification");
        }
        if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 27))
        {
            using var fit = DeviceFitStatus.Valid;
            if (string.IsNullOrEmpty(fit.Description)) throw new Exception("Missing device fit description");
        }
        using var room = OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2) ? RoomTrackingProvider.Create() : null;
        using var stereo = OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2, 4) ? StereoPropertiesProvider.Create() : null;
        if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2) && room != null)
        {
            using var roomState = room.State;
            if (!DataProviderState.AreEqual(state, roomState)) throw new Exception("Unexpected room provider state");
        }
        bool rooms = OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2) && RoomTrackingProvider.IsSupported;
        bool stereoscopic = OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2, 4) && StereoPropertiesProvider.IsSupported;
        Console.WriteLine($"ARKit providers PASS rooms={rooms}, stereo={stereoscopic}");
        using var planes = PlaneDetectionProvider.Create();
        using var reconstruction = SceneReconstructionProvider.Create(true);
        try
        {
            var providers = new List<IDataProvider> { world, planes, reconstruction };
            if (room != null) providers.Add(room);
            if (stereo != null) providers.Add(stereo);
            providers.Add(world);
            await session.RunAsync(providers.ToArray());
            throw new Exception("Duplicate providers accepted");
        }
        catch (ArgumentException) { }

        var access = await session.QueryAuthorizationAsync(ARKitSession.AuthorizationType.WorldSensing,
            ARKitSession.AuthorizationType.HandTracking).WaitAsync(TimeSpan.FromSeconds(12));
        if (access.Count != 2 || !access.ContainsKey(ARKitSession.AuthorizationType.WorldSensing))
            throw new Exception($"Missing ARKit authorization status ({access.Count})");
        Console.WriteLine($"ARKit authorization query PASS ({access.Count})");
        if (WorldTrackingProvider.IsSupported)
        {
            try
            {
                using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(12));
                await using var events = session.Events.GetAsyncEnumerator(timeout.Token);
                var next = events.MoveNextAsync().AsTask();
                await session.RunAsync(world).WaitAsync(TimeSpan.FromSeconds(12));
                while (true)
                {
                    if (!await next) throw new Exception("Missing ARKit running event");
                    using var item = events.Current;
                    Console.WriteLine($"ARKit event {item.Kind} {item.NewState}");
                    if (item.NewState == ProviderState.Running)
                    {
                        using var provider = item.DataProviders.Single();
                        using var error = item.Error;
                        if (provider is not WorldTrackingProvider || error != null ||
                            string.IsNullOrEmpty(item.Description) || item.Permission != null)
                            throw new Exception("ARKit provider event payload failed");
                        break;
                    }
                    next = events.MoveNextAsync().AsTask();
                }
                next = events.MoveNextAsync().AsTask();
                timeout.Cancel();
                try
                {
                    if (await next.WaitAsync(TimeSpan.FromSeconds(5))) events.Current.Dispose();
                    throw new Exception("ARKit event cancellation ignored");
                }
                catch (OperationCanceledException) when (timeout.IsCancellationRequested) { }
                Console.WriteLine("ARKit event stream PASS");
                using var running = world.State;
                if (OperatingSystem.IsOSPlatformVersionAtLeast("visionos", 2))
                {
                    var anchors = await world.GetAllAnchorsAsync().WaitAsync(TimeSpan.FromSeconds(6));
                    if (anchors != null) foreach (var anchor in anchors) anchor.Dispose();
                }
                using var snapshot = session.DataProviders.Single();
                using var observed = snapshot.State;
                if (snapshot is not WorldTrackingProvider || observed.Kind != ProviderState.Running ||
                    !DataProviderState.AreEqual(observed, running))
                    throw new Exception("ARKit session provider snapshot failed");
                Console.WriteLine($"ARKit world session started ({running.Kind})");
            }
            finally { session.Stop(); }
        }
    }

    private async Task CheckWebKit()
    {
        WKWebView? browser = null;
        try
        {
            await MainThread.InvokeAsync(() =>
            {
                using var store = WKWebsiteDataStore.NonPersistentDataStore();
                using var config = new WKWebViewConfiguration { WebsiteDataStore = store };
                browser = new WKWebView(new CGRect(0, 0, 320, 180), config) { Hidden = true };
                window!.RootViewController!.View!.AddSubview(browser);
                using var navigation = browser.LoadHTMLStringBaseURL("<title>本地 HTML ✓</title>", null);
                if (navigation == null) throw new Exception("WebKit did not start local navigation");
            });
            for (int i = 0; i < 150; i++)
            {
                bool loaded = false;
                await MainThread.InvokeAsync(() => loaded = !browser!.Loading && browser.Title == "本地 HTML ✓");
                if (loaded)
                {
                    Console.WriteLine("WebKit local HTML PASS");
                    return;
                }
                await Task.Delay(100);
            }
            throw new TimeoutException("WebKit did not load the document");
        }
        finally
        {
            await MainThread.InvokeAsync(() =>
            {
                browser?.RemoveFromSuperview();
                browser?.Dispose();
            });
        }
    }

    [System.Runtime.InteropServices.DllImport("__Internal")]
    private static extern int NativeShortcutCount();

    private static void CheckObjects()
    {
        using var bundle = NSBundle.MainBundle!;
        using var identifier = bundle.ObjectForInfoDictionaryKey("CFBundleIdentifier")!;
        using var text = identifier.As<NSString>()!;
        if (identifier.As<NSNumber>() != null || text.ToString() != bundle.BundleIdentifier)
            throw new Exception("Objective-C type check failed");
        using var message = NSString.FromString("文本\0🌏");
        using var notice = new NSNotification("org.nativeaot.notice", message, null);
        using var sender = notice.Object!;
        using var received = sender.As<NSString>()!;
        sender.Dispose();
        if (received.ToString() != message.ToString() || notice.UserInfo != null)
            throw new Exception("Notification object was not retained independently");

        using var defaults = NSUserDefaults.StandardUserDefaults!;
        string key = Guid.NewGuid().ToString();
        try
        {
            defaults.SetObjectForKey(message, key);
            using var value = defaults.ObjectForKey(key)!;
            using var stored = value.As<NSString>()!;
            if (stored.ToString() != message.ToString()) throw new Exception("Object defaults failed");
        }
        finally { defaults.RemoveObjectForKey(key); }

        using var parent = new UIView();
        using var child = new UILabel { Text = "child" };
        using var app = UIApplication.SharedApplication!;
        var selector = new ObjCSelector("addSubview:");
        using var command = UIKeyCommand.KeyCommandWithInputModifierFlagsAction("x", 0, selector)!;
        if (command.Action?.Name != selector.Name || !app.SendActionToFromForEvent(selector, parent, child, null) ||
            parent.Subviews is not [var nested]) throw new Exception("Selector delivery failed");
        using var label = nested.As<UILabel>();
        if (label?.Text != "child") throw new Exception("Typed UIKit object projection failed");

        using var number = NSNumber.NumberWithInt(7)!;
        using var filter = NSPredicate.PredicateWithFormat("SELF == %@", number)!;
        using var always = NSPredicate.PredicateWithFormat("TRUEPREDICATE")!;
        if (!filter.EvaluateWithObject(number) || filter.EvaluateWithObject(message) || !always.EvaluateWithObject(message))
            throw new Exception("Predicate argument array failed");

        using var format = new NSAttributedString("100%%");
        using var context = new NSDictionary();
        using var a = NSAttributedString.LocalizedAttributedStringWithFormat(format);
        using var b = NSAttributedString.LocalizedAttributedStringWithFormatContext(format, context);
        using var c = NSAttributedString.LocalizedAttributedStringWithFormatOptions(format, 0);
        using var d = NSAttributedString.LocalizedAttributedStringWithFormatOptionsContext(format, 0, context);
        if (a?.String != "100%" || b?.String != "100%" || c?.String != "100%" || d?.String != "100%")
            throw new Exception("Literal attributed text failed");
        using var missing = new NSAttributedString("value=%@");
        try
        {
            NSAttributedString.LocalizedAttributedStringWithFormat(missing);
            throw new Exception("Accepted a missing format argument");
        }
        catch (NotSupportedException) { }
        Console.WriteLine("Objective-C object and selector PASS");
    }

    private static void CheckCollections()
    {
        using var activity = new NSUserActivity(ActivityType)
        {
            Keywords = ["vision", "场景", "vision"],
            RequiredUserInfoKeys = ["", "a\0b", "a\0b"]
        };
        if (activity.Keywords is not { Length: 2 } words || !words.Contains("场景") ||
            activity.RequiredUserInfoKeys is not { Length: 2 } keys || !keys.Contains("a\0b"))
            throw new Exception("NSSet did not preserve distinct strings");
        activity.RequiredUserInfoKeys = [];
        if (activity.RequiredUserInfoKeys is not []) throw new Exception("Empty NSSet mismatch");
        activity.RequiredUserInfoKeys = null;
        if (activity.RequiredUserInfoKeys != null) throw new Exception("Nil NSSet mismatch");
        try
        {
            activity.Keywords = ["valid", null!];
            throw new Exception("Null item accepted");
        }
        catch (ArgumentException) { }

        using var url = NSURL.FileURLWithPathComponents(["/", "tmp", "样例"]);
        using var bundle = NSBundle.MainBundle!;
        var texts = bundle.URLsForResourcesWithExtensionSubdirectory("txt", null);
        var preferred = NSBundle.PreferredLocalizationsFromArrayForPreferences(["en", "fr"], ["fr"]);
        if (url?.PathComponents is not ["/", "tmp", "样例"] || preferred?.FirstOrDefault() != "fr" ||
            texts?.Any(x => x.LastPathComponent == "Welcome.txt") != true)
            throw new Exception("Array arguments or results failed");
        foreach (var text in texts) text.Dispose();

        using var nav = new UINavigationController();
        using var first = new UIViewController { Title = "1" };
        using var second = new UIViewController { Title = "2" };
        nav.SetViewControllersAnimated([first, second], false);
        using var app = UIApplication.SharedApplication!;
        var prior = app.ShortcutItems;
        try
        {
            using (var item = new UIApplicationShortcutItem("probe", "快捷操作")) app.ShortcutItems = [item];
            var stored = app.ShortcutItems;
            var stack = nav.ViewControllers;
            if (stack is not [{ Title: "1" }, { Title: "2" }])
                throw new Exception("UIKit navigation stack failed");
            nav.ViewControllers = [second];
            if (nav.ViewControllers is not [{ Title: "2" }]) throw new Exception("UIKit array setter failed");
            // Some simulators return no dynamic Home Screen actions even on a direct native write.
            int nativeCount = NativeShortcutCount();
            Console.WriteLine($"Shortcut items managed={stored?.Length}, native={nativeCount}");
            if ((stored?.Length ?? -1) != nativeCount ||
                (nativeCount > 0 && stored is not [{ Type: "probe", LocalizedTitle: "快捷操作" }]))
                throw new Exception("UIKit shortcut items differ from native UIKit");
        }
        finally { app.ShortcutItems = prior; }
        Console.WriteLine("Foundation collections PASS");
    }

    private static void CheckDictionaries(UISceneSession session)
    {
        using var prior = session.UserInfo;
        using var child = new NSMutableDictionary();
        child.SetString("label", "场景\0🌏");
        child.SetString("empty", "");
        using var options = new NSMutableDictionary();
        using var number = NSNumber.NumberWithInt(7);
        using var url = NSURL.URLWithString("https://example.invalid/test")!;
        options.Set("n", number);
        options.Set("url", url);
        options.Set("child", child);
        using (var token = NSData.FromBytes([0, 255, 17])) options.Set("token", token);
        try
        {
            session.UserInfo = options;
            options.Set("child", null);
            using var copy = session.UserInfo!;
            using var nested = copy.GetDictionary("child")!;
            using var value = copy.GetNumber("n");
            using var endpoint = copy.GetUrl("url");
            using var binary = copy.GetData("token")!;
            if (copy.Count != 4 || options.Count != 3 || nested.GetString("empty") != "" ||
                nested.GetString("label") != "场景\0🌏" || copy.GetString("missing") != null ||
                copy.GetString("n") != null || value?.IntValue != 7 || endpoint?.Path != "/test" ||
                !binary.ToArray().SequenceEqual(new byte[] { 0, 255, 17 }))
                throw new Exception("Scene userInfo conversion failed");
            Console.WriteLine("Foundation dictionary PASS");
        }
        finally { session.UserInfo = prior; }
    }

    private static void CheckSceneConfiguration(UIWindowScene scene, UIWindow current)
    {
        using var session = scene.Session!;
        CheckDictionaries(session);
        CheckCollections();
        CheckObjects();
        using var configured = session.Configuration!;
        using var sceneClass = ObjCClass.FromName("UIWindowScene")!;
        using var delegateClass = configured.DelegateClass!;
        using var custom = new UISceneConfiguration(null, session.Role!)
        {
            SceneClass = sceneClass,
            DelegateClass = delegateClass
        };
        using var returnedClass = custom.SceneClass;
        using var returnedDelegate = custom.DelegateClass;
        using var attached = current.WindowScene;
        using var attachedSession = attached?.Session;
        using var request = UISceneSessionActivationRequest.RequestWithSession(session)!;
        using var requestedSession = request.Session;
        using var conditions = scene.ActivationConditions;
        using var named = new UISceneConfiguration(configured.Name);
        using var blank = new UISceneConfiguration();
        if (ObjCClass.FromName("NonexistentVisionProbeClass") != null ||
            returnedClass?.Name != "UIWindowScene" || returnedDelegate?.Name != delegateClass.Name ||
            custom.Role != session.Role || conditions == null ||
            attachedSession?.PersistentIdentifier != session.PersistentIdentifier ||
            requestedSession?.PersistentIdentifier != session.PersistentIdentifier)
            throw new Exception("Scene configuration or activation request failed");
        custom.DelegateClass = null;
        if (custom.DelegateClass != null) throw new Exception("Clearing scene delegate class failed");
        Console.WriteLine("UIKit scene configuration PASS");
    }

    public override void DidBecomeActive(UIWindowScene scene)
    {
        if (!Environment.GetCommandLineArgs().Contains("--check") || checkedEvents) return;
        checkedEvents = true;
        CheckSceneConfiguration(scene, window!);
        App.Probing = true;
        App.TestWindow = window;
        try
        {
            if (TestActivityCallbacks() == 0 || activities != 63 || App.Events != 63 || App.ApplicationEvents != 255)
                throw new Exception($"Failed lifecycle delivery: {activities}, {App.Events}, {App.ApplicationEvents}");
        }
        finally { App.Probing = false; App.TestWindow = null; }
        Console.WriteLine("UIKit secure restoration PASS");
        Console.WriteLine("UIKit activities PASS");
        _ = Task.Run(async () =>
        {
            try
            {
                await MainThread.InvokeAsync(CheckSwift);
                await CheckARKit();
                await CheckWebKit();
                Task<bool>? opened = null;
                await MainThread.InvokeAsync(() =>
                {
                    if (!connected || scene.EffectiveGeometry == null || !MainThread.IsMainThread || title.Text != "Hello, visionOS" ||
                        title.Frame.Width != 560 || !Platform.IsVisionOS || window?.RootViewController == null)
                        throw new Exception("Invalid window state");
                    if (UIApplication.SharedApplication?.ConnectedScenes is not { Length: > 0 } ||
                        scene.Windows?.Any(w => w.RootViewController?.View?.Subviews?.Length > 0) != true ||
                        NSLocale.PreferredLanguages is not { Length: > 0 })
                        throw new Exception("Failed to enumerate scenes, windows or languages");
                    using var ownedWindow = base.Window;
                    if (ownedWindow == null || TestShortcutResult() != 1)
                        throw new Exception("Shortcut completion or native window forwarding failed");
                    Console.WriteLine("UIKit window delegate PASS");
                    if (TestBackgroundResult() != 15 || Volatile.Read(ref App.BackgroundEvents) != 7)
                        throw new Exception($"Background callbacks: {TestBackgroundResult()}, {App.BackgroundEvents}");
                    Console.WriteLine("UIKit background callbacks PASS");
                    using var label = new UILabel { LineBreakMode = NSLineBreakMode.NSLineBreakByTruncatingMiddle };
                    if (label.LineBreakMode != NSLineBreakMode.NSLineBreakByTruncatingMiddle ||
                        (long)WKNavigationType.Other != -1 || (ulong)UIInterfaceOrientationMask.All != 30 ||
                        string.IsNullOrEmpty(scene.Session?.Role))
                        throw new Exception("Objective-C enums or typed strings failed");
                    if (!Platform.IsAtLeast(0) || Platform.IsAtLeast(int.MaxValue))
                        throw new Exception("Operating system version check failed");
                    using var style = UISceneWindowingControlStyle.AutomaticStyle;
                    if (style == null) throw new Exception("Windowing control style unavailable on this simulator");
                    Console.WriteLine("Clang enum and scene role PASS");
                    using var preferences = new UIWindowSceneGeometryPreferencesVision
                    {
                        MinimumSize = new CGSize(600, 460),
                        ResizingRestrictions = UIWindowSceneResizingRestrictions.Freeform
                    };
                    if (preferences.MinimumSize.Width != 600 ||
                        preferences.ResizingRestrictions != UIWindowSceneResizingRestrictions.Freeform)
                        throw new Exception("Invalid geometry preferences");
                    using var unique = NSUUID.UUID();
                    using var urlRoot = NSURL.URLWithString("https://example.invalid/");
                    using var page = urlRoot?.URLByAppendingPathComponent("sample");
                    if (!Guid.TryParse(unique?.UUIDString, out _) || page?.Path != "/sample")
                        throw new Exception("Foundation factory or path method failed");
                    using var parent = new UIView(new CGRect(0, 0, 200, 200));
                    using var child = new UIView { Frame = new CGRect(12, 18, 50, 60) };
                    parent.AddSubview(child);
                    var converted = child.ConvertRectToView(child.Bounds, parent);
                    if (converted != child.Frame || child.ConvertRectFromView(converted, parent) != child.Bounds)
                        throw new Exception("Selector labels or geometry marshaling failed");
                    using var layer = CALayer.Layer()!;
                    CATransaction.Begin();
                    try
                    {
                        CATransaction.SetDisableActions(true);
                        layer.Frame = child.Bounds;
                        layer.CornerRadius = 8;
                        parent.Layer!.AddSublayer(layer);
                        if (layer.Superlayer == null || layer.CornerRadius != 8 || layer.Frame != child.Bounds)
                            throw new Exception("QuartzCore layer state failed");
                        layer.RemoveFromSuperlayer();
                        if (layer.Superlayer != null) throw new Exception("Sublayer removal failed");
                    }
                    finally { CATransaction.Commit(); }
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
                    var scheme = Environment.GetCommandLineArgs().FirstOrDefault(a => a.StartsWith("visionprobe"));
                    if (scheme != null)
                    {
                        using var url = NSURL.URLWithString(scheme + "://test/hello")!;
                        opened = UIApplication.SharedApplication!.OpenURLAsync(url);
                    }
                    Console.WriteLine($"UIKit host PASS {NSBundle.MainBundle!.BundleIdentifier} {window.Bounds.Size}");
                });
                if (opened != null)
                {
                    if (!await opened) throw new Exception("Opening test URL failed");
                    Console.WriteLine("UIKit open PASS");
                }
            }
            catch (Exception ex) { Console.Error.WriteLine(ex); }
        });
    }
}
