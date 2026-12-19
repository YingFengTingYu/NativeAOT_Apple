using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using UIKit;

internal static class Device
{
    [DllImport("__Internal")]
    private static extern void Report([MarshalAs(UnmanagedType.LPUTF8Str)] string text);

    private sealed class ScreenLog : TextWriter
    {
        public override Encoding Encoding => Encoding.UTF8;
        public override void WriteLine(string? value)
        {
            if (value != null && !value.StartsWith("  interop:"))
                Report(value);
        }
    }

    private static int Main()
    {
        bool started = false;
        return UIApplication.Run(state =>
        {
            if (state == ApplicationEvent.FinishedLaunching)
            {
                BindingProbe.Run();
                CGRect rect = UIApplication.Bounds;
                if (Marshal.SizeOf<CGRect>() != 4 * IntPtr.Size || rect.Width <= 0 || rect.Height <= 0)
                    throw new InvalidOperationException("CGRect ABI check failed");
                UIApplication.SetText($".NET {Environment.Version} · ARM{IntPtr.Size * 8}\nBindings PASS\nWindow {rect.Width} × {rect.Height}");
            }
            Report(state.ToString());
            if (state == ApplicationEvent.Activated && !started)
            {
                started = true;
                Console.SetOut(new ScreenLog());
                Console.SetError(Console.Out);
                _ = Task.Run(() => Program.Main(Array.Empty<string>()));
            }
        });
    }
}
