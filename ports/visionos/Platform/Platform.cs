using System.Runtime.InteropServices;

namespace VisionOS;

/// <summary>Runtime information for a native Apple Vision Pro application.</summary>
public static class Platform
{
    [DllImport("__Internal")] private static extern int NAIsAtLeast(int major, int minor, int patch);

    public static bool IsAtLeast(int major, int minor = 0, int patch = 0) => NAIsAtLeast(major, minor, patch) != 0;

    internal static void Require(int major, int minor, int patch)
    {
        if (!IsAtLeast(major, minor, patch))
            throw new PlatformNotSupportedException($"Requires visionOS {major}.{minor}.{patch} or newer.");
    }

    public static bool IsVisionOS => OperatingSystem.IsOSPlatform("visionos");
    public static bool IsSimulator => RuntimeInformation.RuntimeIdentifier == "visionossimulator-arm64";
    public static Version OSVersion => Environment.OSVersion.Version;
}
