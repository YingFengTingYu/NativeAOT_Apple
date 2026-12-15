using Foundation;
using System.Runtime.InteropServices;

namespace UIKit;

[Flags]
public enum UIControlEvents : ulong
{
    TouchDown = 1, TouchUpInside = 1 << 6, TouchCancel = 1 << 8,
    ValueChanged = 1 << 12, PrimaryActionTriggered = 1 << 13,
    EditingDidBegin = 1 << 16, EditingChanged = 1 << 17,
    EditingDidEnd = 1 << 18, EditingDidEndOnExit = 1 << 19
}

public partial class UIControl
{
    private sealed class Registration(UIControl control, UIControlEvents events, long token, Action action) : IDisposable
    {
        internal UIControl Control => control;
        internal void Invoke() => action();
        public void Dispose()
        {
            MainThread.VerifyAccess();
            if (Actions.Remove(token)) NAControlRemove(control.NativeHandle, events, token);
        }
    }

    private static readonly Dictionary<long, Registration> Actions = new();
    private static long nextToken;

    /// <summary>Dispose the registration on the main thread to stop receiving control events.</summary>
    public unsafe IDisposable AddAction(UIControlEvents events, Action action)
    {
        MainThread.VerifyAccess();
        ArgumentNullException.ThrowIfNull(action);
        long token = ++nextToken;
        var registration = new Registration(this, events, token, action);
        NAControlAdd(NativeHandle, events, token, &Invoke);
        Actions.Add(token, registration);
        return registration;
    }

    public void SendActions(UIControlEvents events)
    {
        MainThread.VerifyAccess();
        NAControlSend(NativeHandle, events);
    }

    public override void Dispose()
    {
        MainThread.VerifyAccess();
        foreach (var item in Actions.Values.Where(x => x.Control == this).ToArray()) item.Dispose();
        base.Dispose();
    }

    internal static void ClearActions()
    {
        foreach (var item in Actions.Values.ToArray()) item.Dispose();
    }

    [UnmanagedCallersOnly]
    private static void Invoke(long token)
    {
        try { if (Actions.TryGetValue(token, out var item)) item.Invoke(); }
        catch (Exception ex) { Console.Error.WriteLine(ex); }
    }

    [DllImport("__Internal")] private static extern unsafe void NAControlAdd(ObjCHandle control, UIControlEvents events, long token, delegate* unmanaged<long, void> callback);
    [DllImport("__Internal")] private static extern void NAControlRemove(ObjCHandle control, UIControlEvents events, long token);
    [DllImport("__Internal")] private static extern void NAControlSend(ObjCHandle control, UIControlEvents events);
}
