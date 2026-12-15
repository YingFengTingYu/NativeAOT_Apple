using System.Runtime.InteropServices;
using Foundation;

namespace UIKit;

public abstract class UIApplicationDelegate
{
    [DllImport("__Internal")] private static extern nint NAAppDelegateWindow();
    [DllImport("__Internal")] private static extern void NASetAppDelegateWindow(ObjCHandle window);

    public UIWindow? Window
    {
        get
        {
            MainThread.VerifyAccess();
            var ptr = NAAppDelegateWindow();
            return ptr == 0 ? null : new UIWindow(ptr);
        }
        set
        {
            MainThread.VerifyAccess();
            NASetAppDelegateWindow(NSObject.HandleOf(value));
        }
    }

    public virtual bool WillFinishLaunching(UIApplication application) => true;
    public virtual bool WillFinishLaunching(UIApplication application, NSDictionary? options) => WillFinishLaunching(application);
    public virtual bool FinishedLaunching(UIApplication application, NSDictionary? options) => FinishedLaunching(application);
    public virtual void DidFinishLaunching(UIApplication application) { }
    public virtual UISceneConfiguration? ConfigurationForConnecting(UIApplication application,
        UISceneSession session, UISceneConnectionOptions options) => null;
    public virtual bool ShouldAllowExtensionPoint(UIApplication application, string identifier) => true;
    public virtual bool ShouldAutomaticallyLocalizeKeyCommands(UIApplication application) => true;
    public virtual void ShouldRequestHealthAuthorization(UIApplication application) { }
    public virtual bool ShouldSaveSecureApplicationState(UIApplication application, NSCoder coder) => false;
    public virtual bool ShouldRestoreSecureApplicationState(UIApplication application, NSCoder coder) => false;
    public virtual void WillEncodeRestorableState(UIApplication application, NSCoder coder) { }
    public virtual void DidDecodeRestorableState(UIApplication application, NSCoder coder) { }
    public virtual UIViewController? ViewControllerForRestoration(UIApplication application,
        string[] identifierPath, NSCoder coder) => null;
    public virtual void DidRegisterForRemoteNotifications(UIApplication application, NSData deviceToken) { }
    public virtual void DidFailToRegisterForRemoteNotifications(UIApplication application, NSError error) { }
    public virtual Task<UIBackgroundFetchResult> DidReceiveRemoteNotificationAsync(UIApplication application,
        NSDictionary userInfo) => Task.FromResult(UIBackgroundFetchResult.NoData);
    public virtual Task HandleEventsForBackgroundURLSessionAsync(UIApplication application,
        string identifier) => Task.CompletedTask;
    public virtual Task<NSDictionary?> HandleWatchKitExtensionRequestAsync(UIApplication application,
        NSDictionary? userInfo) => Task.FromResult<NSDictionary?>(null);
    public virtual NSObject? HandlerForIntent(UIApplication application, Intents.INIntent intent) => null;
    public virtual void DidReceiveMemoryWarning(UIApplication application) { }
    public virtual void ProtectedDataDidBecomeAvailable(UIApplication application) { }
    public virtual void ProtectedDataWillBecomeUnavailable(UIApplication application) { }
    public virtual void SignificantTimeChange(UIApplication application) { }
    public virtual void DidDiscardSceneSessions(UIApplication application, UISceneSession[] sessions) { }
    public virtual bool FinishedLaunching(UIApplication application) => true;
    public abstract UIWindowSceneDelegate CreateSceneDelegate(UIWindowScene scene);
    public virtual void WillTerminate(UIApplication application) => WillTerminate();
    public virtual void WillTerminate() { }
}

public abstract class UIWindowSceneDelegate
{
    internal UIWindowScene? ConnectedScene { get; set; }

    [DllImport("__Internal")] private static extern nint NADelegateWindow(ObjCHandle scene);
    [DllImport("__Internal")] private static extern void NASetDelegateWindow(ObjCHandle scene, ObjCHandle window);

    public UIWindow? Window
    {
        get
        {
            MainThread.VerifyAccess();
            if (ConnectedScene == null) return null;
            var pointer = NADelegateWindow(ConnectedScene.NativeHandle);
            return pointer == 0 ? null : new UIWindow(pointer);
        }
        set
        {
            MainThread.VerifyAccess();
            if (ConnectedScene == null) throw new InvalidOperationException("The scene is not connected.");
            NASetDelegateWindow(ConnectedScene.NativeHandle, NSObject.HandleOf(value));
        }
    }

    public virtual void DidUpdateEffectiveGeometry(UIWindowScene scene, UIWindowSceneGeometry? previous) { }
    public virtual UIInterfaceOrientationMask SupportedInterfaceOrientations(UIWindowScene scene) => UIInterfaceOrientationMask.All;
    public virtual UISceneWindowingControlStyle? PreferredWindowingControlStyle(UIWindowScene scene) =>
        UISceneWindowingControlStyle.AutomaticStyle;
    public virtual void DidAcceptCloudKitShare(UIWindowScene scene, CloudKit.CKShareMetadata metadata) { }
    public virtual Task<bool> PerformShortcutAsync(UIWindowScene scene, UIApplicationShortcutItem item) => Task.FromResult(false);
    public virtual void WillConnect(UIWindowScene scene) { }
    public virtual void WillConnect(UIWindowScene scene, UISceneConnectionOptions options) => WillConnect(scene);
    public virtual void OpenURLContexts(UIWindowScene scene, UIOpenURLContext[] contexts) { }
    public virtual void WillContinueUserActivity(UIWindowScene scene, string activityType) { }
    public virtual void ContinueUserActivity(UIWindowScene scene, NSUserActivity activity) { }
    public virtual void DidFailToContinueUserActivity(UIWindowScene scene, string activityType, NSError error) { }
    public virtual void DidUpdateUserActivity(UIWindowScene scene, NSUserActivity activity) { }
    public virtual NSUserActivity? StateRestorationActivity(UIWindowScene scene) => null;
    public virtual void RestoreInteractionState(UIWindowScene scene, NSUserActivity? activity) { }
    public virtual void DidBecomeActive(UIWindowScene scene) { }
    public virtual void WillResignActive(UIWindowScene scene) { }
    public virtual void WillEnterForeground(UIWindowScene scene) { }
    public virtual void DidEnterBackground(UIWindowScene scene) { }
    public virtual void DidDisconnect(UIWindowScene scene) { }
}

public partial class UIWindowScene
{
    /// <summary>Requests a geometry change. The system can adjust or decline the requested size.</summary>
    public void RequestGeometryUpdate(UIWindowSceneGeometryPreferences preferences)
    {
        MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(preferences);
        NARequestGeometryUpdate(NativeHandle, preferences.NativeHandle);
    }

    [DllImport("__Internal")] private static extern void NARequestGeometryUpdate(ObjCHandle scene, ObjCHandle preferences);
}

public partial class UIWindow
{
    public UIWindow(UIWindowScene scene) : this(NAWindow(scene.NativeHandle)) { }
    [DllImport("__Internal")] private static extern nint NAWindow(ObjCHandle scene);
}

public partial class UIApplication
{
    // Shared with the VisionTransition constants in the UIKit host.
    private enum Transition
    {
        Launch, Terminate, Connect, Active, Resign, Foreground, Background, Disconnect, OpenURLs,
        WillContinue, Continue, FailedContinue, UpdatedActivity, SaveState, RestoreState,
        WillLaunch, MemoryWarning, ProtectedAvailable, ProtectedUnavailable, TimeChange, DiscardSessions,
        LegacyLaunch, ConfigureScene, AllowExtension, LocalizeCommands, RequestHealth,
        ShouldSave, ShouldRestore, EncodeState, DecodeState, RestoreController,
        Registered, RegistrationFailed, RemoteNotification, BackgroundURLSession, WatchRequest, Intent,
        Geometry, Orientations, ControlStyle, AcceptShare, Shortcut
    }
    private static readonly Dictionary<nint, (UIWindowScene Scene, UIWindowSceneDelegate Delegate)> Scenes = new();
    private static UIApplicationDelegate? application;

    /// <summary>Requests the system to open a URL using the default options.</summary>
    public unsafe Task<bool> OpenURLAsync(NSURL url)
    {
        MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(url);
        var result = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        var handle = GCHandle.Alloc(result);
        try { NAOpenURL(NativeHandle, url.NativeHandle, GCHandle.ToIntPtr(handle), &Opened); }
        catch { handle.Free(); throw; }
        return result.Task;
    }

    [DllImport("__Internal")] private static extern unsafe void NAOpenURL(
        ObjCHandle app, ObjCHandle url, nint context, delegate* unmanaged<nint, int, void> reply);

    [UnmanagedCallersOnly]
    private static void Opened(nint context, int success)
    {
        var handle = GCHandle.FromIntPtr(context);
        try { ((TaskCompletionSource<bool>)handle.Target!).TrySetResult(success != 0); }
        finally { handle.Free(); }
    }

    /// <summary>Starts UIKit on the main thread. Scene delegates remain alive until disconnection.</summary>
    public static unsafe int Main(UIApplicationDelegate app)
    {
        ArgumentNullException.ThrowIfNull(app);
        MainThread.VerifyAccess();
        if (application != null) throw new InvalidOperationException("UIApplication is already running.");
        application = app;
        try { return NAApplicationMain(&Receive); }
        finally
        {
            Scenes.Clear();
            UIControl.ClearActions();
            application = null;
        }
    }

    [DllImport("__Internal")] private static extern unsafe int NAApplicationMain(delegate* unmanaged<Transition, nint, nint, int> deliver);
    [DllImport("__Internal")] private static extern nint NARetain(nint obj);
    [DllImport("__Internal", EntryPoint = "NARetain")] private static extern nint RetainHandle(ObjCHandle obj);

    [DllImport("__Internal")] private static extern void NACompleteShortcut(ObjCHandle reply, int handled);

    private static async Task DispatchShortcut(UIWindowSceneDelegate callbacks, UIWindowScene scene,
                                               UIApplicationShortcutItem item, ObjCHandle reply)
    {
        bool handled = false;
        try { handled = await callbacks.PerformShortcutAsync(scene, item).ConfigureAwait(false); }
        catch (Exception error) { Console.Error.WriteLine(error); }
        finally
        {
            using (reply) NACompleteShortcut(reply, handled ? 1 : 0);
        }
    }

    [UnmanagedCallersOnly]
    private static unsafe int Receive(Transition change, nint pointer, nint context)
    {
        try
        {
            if (change is Transition.Launch or >= Transition.WillLaunch and < Transition.Geometry)
            {
                var app = new UIApplication(NARetain(pointer));
                switch (change)
                {
                    case Transition.WillLaunch:
                    case Transition.Launch:
                        var options = context == 0 ? null : new NSDictionary(NARetain(context));
                        bool launched = change == Transition.WillLaunch
                            ? application!.WillFinishLaunching(app, options) : application!.FinishedLaunching(app, options);
                        return launched ? 1 : 0;
                    case Transition.LegacyLaunch: application!.DidFinishLaunching(app); break;
                    case Transition.ConfigureScene:
                    {
                        var args = (nint*)context;
                        var config = application!.ConfigurationForConnecting(app,
                            new UISceneSession(NARetain(args[0])), new UISceneConnectionOptions(NARetain(args[1])));
                        if (config != null) args[2] = RetainHandle(config.NativeHandle);
                        break;
                    }
                    case Transition.AllowExtension:
                        return application!.ShouldAllowExtensionPoint(app, Marshal.PtrToStringUTF8(context)!) ? 1 : 0;
                    case Transition.LocalizeCommands:
                        return application!.ShouldAutomaticallyLocalizeKeyCommands(app) ? 1 : 0;
                    case Transition.RequestHealth: application!.ShouldRequestHealthAuthorization(app); break;
                    case Transition.ShouldSave:
                        return application!.ShouldSaveSecureApplicationState(app, new NSCoder(NARetain(context))) ? 1 : 0;
                    case Transition.ShouldRestore:
                        return application!.ShouldRestoreSecureApplicationState(app, new NSCoder(NARetain(context))) ? 1 : 0;
                    case Transition.EncodeState:
                        application!.WillEncodeRestorableState(app, new NSCoder(NARetain(context)));
                        break;
                    case Transition.DecodeState:
                        application!.DidDecodeRestorableState(app, new NSCoder(NARetain(context)));
                        break;
                    case Transition.RestoreController:
                    {
                        var args = (nint*)context;
                        var path = ReadArray(NARetain(args[0]), ReadArrayString);
                        var controller = application!.ViewControllerForRestoration(app, path ?? [], new NSCoder(NARetain(args[1])));
                        if (controller != null) args[2] = RetainHandle(controller.NativeHandle);
                        break;
                    }
                    case Transition.Registered:
                        application!.DidRegisterForRemoteNotifications(app, new NSData(NARetain(context)));
                        break;
                    case Transition.RegistrationFailed:
                        application!.DidFailToRegisterForRemoteNotifications(app, new NSError(NARetain(context)));
                        break;
                    case Transition.RemoteNotification:
                    case Transition.BackgroundURLSession:
                    case Transition.WatchRequest:
                    {
                        // The two slots only live until this callback returns. Copy all inputs before awaiting.
                        var args = (nint*)context;
                        var reply = new ObjCHandle(NARetain(args[1]));
                        if (change == Transition.BackgroundURLSession)
                            _ = DispatchSession(app, Marshal.PtrToStringUTF8(args[0])!, reply);
                        else if (change == Transition.WatchRequest)
                            _ = DispatchWatch(app, args[0] == 0 ? null : new NSDictionary(NARetain(args[0])), reply);
                        else
                            _ = DispatchNotification(app, new NSDictionary(NARetain(args[0])), reply);
                        break;
                    }
                    case Transition.Intent:
                    {
                        var args = (nint*)context;
                        var handler = application!.HandlerForIntent(app, new Intents.INIntent(NARetain(args[0])));
                        if (handler != null) args[1] = RetainHandle(handler.NativeHandle);
                        break;
                    }
                    case Transition.MemoryWarning: application!.DidReceiveMemoryWarning(app); break;
                    case Transition.ProtectedAvailable: application!.ProtectedDataDidBecomeAvailable(app); break;
                    case Transition.ProtectedUnavailable: application!.ProtectedDataWillBecomeUnavailable(app); break;
                    case Transition.TimeChange: application!.SignificantTimeChange(app); break;
                    case Transition.DiscardSessions:
                        var sessions = ReadArray(NARetain(context), static (a, i) => new UISceneSession(NAArrayRetain(a, i)));
                        application!.DidDiscardSceneSessions(app, sessions ?? []);
                        break;
                }
                return 1;
            }
            if (change == Transition.Terminate)
            {
                application!.WillTerminate(new UIApplication(NARetain(pointer)));
                return 1;
            }
            if (change == Transition.Connect)
            {
                var scene = new UIWindowScene(NARetain(pointer));
                var handler = application!.CreateSceneDelegate(scene);
                handler.ConnectedScene = scene;
                Scenes.Add(pointer, (scene, handler));
                handler.WillConnect(scene, new UISceneConnectionOptions(NARetain(context)));
                return 1;
            }
            if (!Scenes.TryGetValue(pointer, out var item)) return 0;
            var (window, callbacks) = item;
            switch (change)
            {
                case Transition.Active: callbacks.DidBecomeActive(window); break;
                case Transition.Resign: callbacks.WillResignActive(window); break;
                case Transition.Foreground: callbacks.WillEnterForeground(window); break;
                case Transition.Background: callbacks.DidEnterBackground(window); break;
                case Transition.OpenURLs:
                    var urls = ReadArray(NARetain(context), static (a, i) => new UIOpenURLContext(NAArrayRetain(a, i)));
                    callbacks.OpenURLContexts(window, urls ?? []);
                    break;
                case Transition.WillContinue:
                    callbacks.WillContinueUserActivity(window, Marshal.PtrToStringUTF8(context)!);
                    break;
                case Transition.Continue:
                    callbacks.ContinueUserActivity(window, new NSUserActivity(NARetain(context)));
                    break;
                case Transition.FailedContinue:
                    using (var pair = new ObjCHandle(NARetain(context)))
                        callbacks.DidFailToContinueUserActivity(window, ReadArrayString(pair, 0), new NSError(NAArrayRetain(pair, 1)));
                    break;
                case Transition.UpdatedActivity:
                    callbacks.DidUpdateUserActivity(window, new NSUserActivity(NARetain(context)));
                    break;
                case Transition.SaveState:
                    var activity = callbacks.StateRestorationActivity(window);
                    if (activity != null) Marshal.WriteIntPtr(context, RetainHandle(activity.NativeHandle));
                    break;
                case Transition.RestoreState:
                    // UIKit on a fresh simulator may deliver this callback with no saved activity.
                    callbacks.RestoreInteractionState(window, context == 0 ? null : new NSUserActivity(NARetain(context)));
                    break;
                case Transition.Geometry:
                    callbacks.DidUpdateEffectiveGeometry(window, context == 0 ? null : new UIWindowSceneGeometry(NARetain(context)));
                    break;
                case Transition.Orientations:
                    Marshal.WriteIntPtr(context, (nint)callbacks.SupportedInterfaceOrientations(window));
                    break;
                case Transition.ControlStyle:
                    var style = callbacks.PreferredWindowingControlStyle(window);
                    if (style != null) Marshal.WriteIntPtr(context, RetainHandle(style.NativeHandle));
                    break;
                case Transition.AcceptShare:
                    callbacks.DidAcceptCloudKitShare(window, new CloudKit.CKShareMetadata(NARetain(context)));
                    break;
                case Transition.Shortcut:
                    using (var pair = new ObjCHandle(NARetain(context)))
                        _ = DispatchShortcut(callbacks, window, new UIApplicationShortcutItem(NAArrayRetain(pair, 0)),
                            new ObjCHandle(NAArrayRetain(pair, 1)));
                    break;
                case Transition.Disconnect:
                    Scenes.Remove(pointer);
                    try { callbacks.DidDisconnect(window); }
                    finally
                    {
                        callbacks.ConnectedScene = null;
                        if (Scenes.Count == 0) UIControl.ClearActions();
                        window.Dispose();
                    }
                    break;
            }
            return 1;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"UIKit {change} (has sender {pointer != 0}, has context {context != 0}): {ex}");
            return 0;
        }
    }
}

public static class MainThread
{
    public static bool IsMainThread => NAIsMainThread() != 0;

    internal static void VerifyAccess()
    {
        if (!IsMainThread) throw new InvalidOperationException("UIKit requires the main thread.");
    }

    public static unsafe Task InvokeAsync(Action action)
    {
        ArgumentNullException.ThrowIfNull(action);
        var result = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        Action work = () =>
        {
            try { action(); result.SetResult(); }
            catch (Exception ex) { result.SetException(ex); }
        };
        var handle = GCHandle.Alloc(work);
        try { NAEnqueue(GCHandle.ToIntPtr(handle), &Run); }
        catch { handle.Free(); throw; }
        return result.Task;
    }

    [UnmanagedCallersOnly]
    private static void Run(nint pointer)
    {
        var handle = GCHandle.FromIntPtr(pointer);
        try { ((Action)handle.Target!)(); }
        finally { handle.Free(); }
    }

    [DllImport("__Internal")] private static extern int NAIsMainThread();
    [DllImport("__Internal")] private static extern unsafe void NAEnqueue(nint state, delegate* unmanaged<nint, void> invoke);
}
