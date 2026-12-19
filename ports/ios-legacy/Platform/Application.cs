using System;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;

namespace UIKit;

[StructLayout(LayoutKind.Sequential)]
public readonly struct CGRect
{
    public readonly NFloat X, Y, Width, Height;
    public CGRect(double x, double y, double width, double height)
    {
        X = (NFloat)x;
        Y = (NFloat)y;
        Width = (NFloat)width;
        Height = (NFloat)height;
    }
}

public enum ApplicationEvent { FinishedLaunching, Activated, ResignedActive, EnteredBackground, EnteringForeground, Terminating }

public static unsafe class UIApplication
{
    private static Action<ApplicationEvent>? handler;
    private static int thread;

    [DllImport("__Internal")]
    private static extern int LegacyMain(delegate* unmanaged[Cdecl]<int, int> callback);
    [DllImport("__Internal")]
    private static extern CGRect LegacyBounds();
    [DllImport("__Internal")]
    private static extern void LegacyText([MarshalAs(UnmanagedType.LPUTF8Str)] string text);

    private static void RequireMain()
    {
        if (thread != Environment.CurrentManagedThreadId)
            throw new InvalidOperationException("Access the window from the application main thread.");
    }

    public static CGRect Bounds
    {
        get { RequireMain(); return LegacyBounds(); }
    }

    public static void SetText(string text)
    {
        RequireMain();
        LegacyText(text);
    }

    [UnmanagedCallersOnly(CallConvs = [typeof(CallConvCdecl)])]
    private static int Dispatch(int kind)
    {
        try
        {
            handler!((ApplicationEvent)kind);
            return 1;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error);
            LegacyText(error.ToString());
            return 0;
        }
    }

    public static int Run(Action<ApplicationEvent> lifecycle)
    {
        ArgumentNullException.ThrowIfNull(lifecycle);
        if (handler != null) throw new InvalidOperationException("UIApplication is already running.");
        handler = lifecycle;
        thread = Environment.CurrentManagedThreadId;
        try { return LegacyMain(&Dispatch); }
        finally { handler = null; thread = 0; }
    }
}
