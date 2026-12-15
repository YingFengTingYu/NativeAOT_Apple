using System;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.Swift;

// Direct Swift symbols from src/tests/Interop/Swift, linked into the app by NativeReference.
internal static unsafe class Program
{
    [DllImport("__Internal", EntryPoint = "$s16SwiftSelfContext0B7LibraryC11getInstanceSvyFZ")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern void* Instance();

    [DllImport("__Internal", EntryPoint = "$s16SwiftSelfContext0B7LibraryC14getMagicNumberSiyFTj")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern nint Number(SwiftSelf self);

    [StructLayout(LayoutKind.Sequential)]
    private struct Pair { public long A, B; }

    [DllImport("__Internal", EntryPoint = "$s16SwiftSelfContext24FrozenEnregisteredStructV3sums5Int64VyF")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern long Sum(SwiftSelf<Pair> self);

    // Only the fixture's layout is known here. Arbitrary resilient Swift types require metadata.
    [StructLayout(LayoutKind.Sequential)]
    private struct Triple { public int A, B, C; }

    [DllImport("__Internal", EntryPoint = "$s19SwiftIndirectResult21ReturnNonFrozenStruct1a1b1cAA0efG0Vs5Int32V_A2ItF")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern void Make(SwiftIndirectResult result, int a, int b, int c);

    [DllImport("__Internal", EntryPoint = "$s19SwiftIndirectResult26SumReturnedNonFrozenStruct1fs5Int32VAA0fgH0VyXE_tF")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern int Callback(delegate* unmanaged[Swift]<SwiftIndirectResult, SwiftSelf, void> body, void* context);

    [UnmanagedCallersOnly(CallConvs = [typeof(CallConvSwift)])]
    private static void Fill(SwiftIndirectResult result, SwiftSelf self)
    {
        *(Triple*)result.Value = new Triple { A = 7, B = 8, C = 9 };
    }

    [DllImport("__Internal", EntryPoint = "$s18SwiftErrorHandling018conditionallyThrowB004willE0s5Int32VAE_tKF")]
    [UnmanagedCallConv(CallConvs = [typeof(CallConvSwift)])]
    private static extern int CanThrow(int flag, ref SwiftError error);

    [DllImport("__Internal", EntryPoint = "swift_errorRelease")]
    private static extern void Release(void* error);

    private static void Check(bool ok, string label)
    {
        if (!ok) throw new InvalidOperationException(label);
        Console.WriteLine(label + " PASS");
    }

    public static void Main()
    {
        Console.WriteLine(RuntimeInformation.RuntimeIdentifier);
        Check(Number(new SwiftSelf(Instance())) == 42, "SwiftSelf");
        Check(Sum(new SwiftSelf<Pair>(new Pair { A = 10, B = 20 })) == 30, "SwiftSelf<T>");
        Triple result = default;
        Make(new SwiftIndirectResult(&result), 11, 22, 33);
        Check(result.A == 11 && result.B == 22 && result.C == 33, "SwiftIndirectResult");
        Check(Callback(&Fill, null) == 24, "Swift to C# callback");
        SwiftError error = default;
        Check(CanThrow(0, ref error) == 42 && error.Value == null, "Swift throws normal return");
        CanThrow(1, ref error);
        Check(error.Value != null, "SwiftError");
        Release(error.Value);
        Console.WriteLine("Swift ABI PASS");
    }
}
