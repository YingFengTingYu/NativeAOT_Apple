using Legacy;
using System;
using System.Runtime.InteropServices;
using UIKit;

static unsafe class BindingProbe
{
    [UnmanagedCallersOnly]
    static CGRect Bounds(nint self, nint cmd) => new(4, 8, 32, 64);
    [UnmanagedCallersOnly]
    static NSRange Selection(nint self, nint cmd) => new(12, 37);
    [UnmanagedCallersOnly]
    static Acceleration Gravity(nint self, nint cmd) => new(1.5, 2.5, 3.5);
    static nint value;
    static int stages;
    [DllImport("__Internal")] static extern int ProbeCallbacks(nint receiver, nint permission, nint completion);
    [UnmanagedCallersOnly]
    static void Draw(nint self, nint cmd, nint view, CGRect rect)
    {
        if (self == view && rect.X == 1.25 && rect.Y == -4 && rect.Width == 17.5 && rect.Height == 32)
            stages = 1;
    }
    [UnmanagedCallersOnly]
    static byte Edit(nint self, nint cmd, nint view, NSRange range, nint text)
    {
        try
        {
            if (stages == 1 && self == view && range.Location == 78 && range.Length == 11 && ObjC.Text(text) == "漢")
            {
                stages = 2;
                return 1;
            }
        }
        catch (Exception) { }
        return 0;
    }
    [UnmanagedCallersOnly(CallConvs = [typeof(System.Runtime.CompilerServices.CallConvCdecl)])]
    static void Granted(nint arg, byte yes)
    {
        if (stages == 2 && yes == 1 && arg == value) stages = 3;
    }
    [UnmanagedCallersOnly(CallConvs = [typeof(System.Runtime.CompilerServices.CallConvCdecl)])]
    static void Done(nint arg)
    {
        if (stages == 3 && arg == value) stages = 4;
    }

    [UnmanagedCallersOnly(CallConvs = [typeof(System.Runtime.CompilerServices.CallConvCdecl)])]
    static void Block(nint arg) => value = arg;

    public static void Run()
    {
        using var pool = new AutoreleasePool();
        ObjC.Register("LegacyBindingProbe", "NSObject", [],
            ("glkView:drawInRect:", (nint)(delegate* unmanaged<nint,nint,nint,CGRect,void>)&Draw,
                IntPtr.Size == 8 ? "v@:@{CGRect={CGPoint=dd}{CGSize=dd}}" : "v@:@{CGRect={CGPoint=ff}{CGSize=ff}}"),
            ("textView:shouldChangeTextInRange:replacementText:", (nint)(delegate* unmanaged<nint,nint,nint,NSRange,nint,byte>)&Edit,
                IntPtr.Size == 8 ? "B@:@{_NSRange=QQ}@" : "c@:@{_NSRange=II}@"),
            ("bounds", (nint)(delegate* unmanaged<nint,nint,CGRect>)&Bounds, IntPtr.Size == 8 ? "{CGRect={CGPoint=dd}{CGSize=dd}}@:" : "{CGRect={CGPoint=ff}{CGSize=ff}}@:"),
            ("selectedRange", (nint)(delegate* unmanaged<nint,nint,NSRange>)&Selection, IntPtr.Size == 8 ? "{_NSRange=QQ}@:" : "{_NSRange=II}@:"),
            ("gravity", (nint)(delegate* unmanaged<nint,nint,Acceleration>)&Gravity, "{CMAcceleration=ddd}@:"));
        nint obj = NSObject.Autorelease(ObjC.New("LegacyBindingProbe"));
        nint key = ObjC.String("name");
        nint text = ObjC.String("ARM · 中文");
        nint dict = NSDictionary.DictionaryWithObject(text, key);
        if (ObjC.Text(NSDictionary.ObjectForKey(dict,key)) != "ARM · 中文" ||
            UIView.Bounds(obj).Width != 32 || UITextView.SelectedRange(obj).Length != 37 ||
            CMDeviceMotion.Gravity(obj).Z != 3.5 || !ObjC.Responds(obj, "gravity"))
            throw new Exception("Objective-C ABI mismatch");
        nint block = ObjC.LegacyObjectBlock(&Block);
        nint permission = ObjC.LegacyPermissionBlock(obj, &Granted);
        nint completion = ObjC.LegacyCompletionBlock(obj, &Done);
        var point = UITouch.LocationInView(NSObject.Autorelease(ObjC.New("LegacyProbeTouch")), obj);
        if (point.X != -1.5 || point.Y != 3.25) throw new Exception("CGPoint ABI mismatch");
        GC.Collect();
        ObjC.LegacyInvokeObject(block, obj);
        if (value != obj) throw new Exception("Lost block context");
        if (ProbeCallbacks(obj, permission, completion) != 1 || stages != 4)
            throw new Exception("Delegate or block ABI mismatch at " + stages);
        try { NSArray.ObjectAtIndex(NSArray.ArrayWithObject(text), 2); }
        catch (InvalidOperationException) { return; }
        throw new Exception("Missing NSException translation");
    }

    static void Main()
    {
        Run();
        Console.WriteLine("PASS bgen messaging, native exceptions, blocks, registrar, delegate calls, CGPoint, CGRect, NSRange and CMAcceleration");
    }
}
