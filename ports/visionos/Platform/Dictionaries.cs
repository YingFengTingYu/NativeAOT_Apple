using System.Runtime.InteropServices;
using System.Text;

namespace Foundation;

public partial class NSData
{
    [DllImport("__Internal")] private static extern nint NADataCopy(byte[] bytes, nuint length);
    [DllImport("__Internal")] private static extern int NADataRead(ObjCHandle data, [Out] byte[] bytes, nuint length);

    public static NSData FromBytes(byte[] bytes)
    {
        ArgumentNullException.ThrowIfNull(bytes);
        return new NSData(NADataCopy(bytes, (nuint)bytes.Length));
    }

    public byte[] ToArray()
    {
        var copy = new byte[checked((int)Length)];
        if (NADataRead(NativeHandle, copy, (nuint)copy.Length) == 0)
            throw new InvalidOperationException("The data length changed during the copy.");
        return copy;
    }
}

/// <summary>Keyed access to the heterogeneous dictionaries passed by UIKit.</summary>
public partial class NSDictionary
{
    [DllImport("__Internal")] private static extern nint NADictionaryGet(
        ObjCHandle dictionary, [MarshalAs(UnmanagedType.LPUTF8Str)] string key, byte kind);

    private T? Read<T>(string key, byte kind, Func<nint, T> create) where T : NSObject
    {
        ArgumentNullException.ThrowIfNull(key);
        if (key.Contains('\0')) throw new ArgumentException("Keys must not contain NUL.", nameof(key));
        var retained = NADictionaryGet(NativeHandle, key, kind);
        return retained == 0 ? null : create(retained);
    }

    public NSData? GetData(string key) => Read(key, 0, static value => new NSData(value));
    public NSNumber? GetNumber(string key) => Read(key, 1, static value => new NSNumber(value));
    public NSDictionary? GetDictionary(string key) => Read(key, 2, static value => new NSDictionary(value));
    public NSURL? GetUrl(string key) => Read(key, 3, static value => new NSURL(value));
    public string? GetString(string key)
    {
        using var bytes = Read(key, 4, static value => new NSData(value));
        return bytes == null ? null : Encoding.UTF8.GetString(bytes.ToArray());
    }
}

public partial class NSMutableDictionary
{
    [DllImport("__Internal")] private static extern void NADictionarySet(ObjCHandle dictionary,
        [MarshalAs(UnmanagedType.LPUTF8Str)] string key, ObjCHandle value, int stringValue);

    public void Set(string key, NSObject? value) => Store(key, value, false);

    public void SetString(string key, string? value)
    {
        using var data = value == null ? null : NSData.FromBytes(Encoding.UTF8.GetBytes(value));
        Store(key, data, true);
    }

    private void Store(string key, NSObject? value, bool text)
    {
        ArgumentNullException.ThrowIfNull(key);
        if (key.Contains('\0')) throw new ArgumentException("Keys must not contain NUL.", nameof(key));
        NADictionarySet(NativeHandle, key, HandleOf(value), text ? 1 : 0);
    }
}
