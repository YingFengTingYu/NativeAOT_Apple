using System.Runtime.InteropServices;

namespace VisionOS;

/// <summary>Runtime information for a native Apple Vision Pro application.</summary>
public static class Platform
{
    public static bool IsVisionOS => OperatingSystem.IsOSPlatform("visionos");
    public static bool IsSimulator => RuntimeInformation.RuntimeIdentifier == "visionossimulator-arm64";
    public static Version OSVersion => Environment.OSVersion.Version;
}
