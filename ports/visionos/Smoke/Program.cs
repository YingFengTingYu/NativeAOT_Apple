using System.Globalization;
using System.IO.Compression;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Security.Cryptography;

string rid = RuntimeInformation.RuntimeIdentifier;
Console.WriteLine($"{RuntimeInformation.FrameworkDescription} {RuntimeInformation.OSDescription} {rid}");
if (RuntimeInformation.ProcessArchitecture != Architecture.Arm64 || Environment.Version.Major != 11 ||
    RuntimeFeature.IsDynamicCodeSupported || !OperatingSystem.IsOSPlatform("visionOS") ||
    OperatingSystem.IsIOS() || OperatingSystem.IsOSPlatform("ios") ||
    !RuntimeInformation.IsOSPlatform(OSPlatform.Create("VISIONOS")) || !RuntimeInformation.OSDescription.StartsWith("visionOS ") ||
    rid is not ("visionos-arm64" or "visionossimulator-arm64"))
    throw new Exception("Incorrect NativeAOT platform");

string path = Path.GetTempFileName();
try
{
    byte[] bytes = RandomNumberGenerator.GetBytes(16384);
    using (var stream = new BrotliStream(File.Create(path), CompressionMode.Compress))
        stream.Write(bytes);
    byte[] result = Task.Run(() =>
    {
        GC.Collect();
        using var stream = new BrotliStream(File.OpenRead(path), CompressionMode.Decompress);
        return SHA256.HashData(stream);
    }).GetAwaiter().GetResult();
    if (!result.SequenceEqual(SHA256.HashData(bytes)))
        throw new Exception("Round trip failed");
    using var aes = Aes.Create();
    byte[] encrypted = aes.EncryptCbc(bytes, aes.IV);
    if (!aes.DecryptCbc(encrypted, aes.IV).SequenceEqual(bytes))
        throw new Exception("AES round trip failed");

    try
    {
        ThrowAcrossFrames();
        throw new Exception("Expected an exception");
    }
    catch (InvalidOperationException e) when (e.Message == "unwind") { }
    Console.WriteLine($"NativeAOT visionOS PASS {CultureInfo.GetCultureInfo("zh-CN").Name}");
}
finally
{
    File.Delete(path);
}


[MethodImpl(MethodImplOptions.NoInlining)]
static void ThrowAcrossFrames() => throw new InvalidOperationException("unwind");
