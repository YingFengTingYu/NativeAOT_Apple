using System.Runtime.InteropServices;
using Foundation;

namespace UIKit;

public abstract class UIApplicationDelegate
{
    public virtual bool FinishedLaunching(UIApplication application) => true;
    public abstract UIWindowSceneDelegate CreateSceneDelegate(UIWindowScene scene);
    public virtual void WillTerminate() { }
}

public abstract class UIWindowSceneDelegate
{
    public virtual void WillConnect(UIWindowScene scene) { }
    public virtual void WillConnect(UIWindowScene scene, UISceneConnectionOptions options) => WillConnect(scene);
    public virtual void OpenURLContexts(UIWindowScene scene, UIOpenURLContext[] contexts) { }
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
    private enum Transition { Launch, Terminate, Connect, Active, Resign, Foreground, Background, Disconnect, OpenURLs }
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

    [UnmanagedCallersOnly]
    private static int Receive(Transition change, nint pointer, nint context)
    {
        try
        {
            if (change == Transition.Launch)
                return application!.FinishedLaunching(new UIApplication(NARetain(pointer))) ? 1 : 0;
            if (change == Transition.Terminate)
            {
                application!.WillTerminate();
                return 1;
            }
            if (change == Transition.Connect)
            {
                var scene = new UIWindowScene(NARetain(pointer));
                var handler = application!.CreateSceneDelegate(scene);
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
                case Transition.Disconnect:
                    Scenes.Remove(pointer);
                    try { callbacks.DidDisconnect(window); }
                    finally
                    {
                        if (Scenes.Count == 0) UIControl.ClearActions();
                        window.Dispose();
                    }
                    break;
            }
            return 1;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine(ex);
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
