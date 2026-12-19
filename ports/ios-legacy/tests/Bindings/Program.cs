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
    [UnmanagedCallersOnly(CallConvs = [typeof(System.Runtime.CompilerServices.CallConvCdecl)])]
    static void Block(nint arg) => value = arg;

    public static void Run()
    {
        using var pool = new AutoreleasePool();
        ObjC.Register("LegacyBindingProbe", "NSObject", [],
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
        GC.Collect();
        ObjC.LegacyInvokeObject(block, obj);
        if (value != obj) throw new Exception("Lost block context");
        try { NSArray.ObjectAtIndex(NSArray.ArrayWithObject(text), 2); }
        catch (InvalidOperationException) { return; }
        throw new Exception("Missing NSException translation");
    }

    static void Main()
    {
        Run();
        Console.WriteLine("PASS bgen messaging, native exceptions, block, registrar, CGRect, NSRange and CMAcceleration");
    }
}
